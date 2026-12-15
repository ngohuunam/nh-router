# INV-20261129-001 — Sự Cố Đứt Mạng/DNS Host (`48s`) Bị Gắn Nhãn Nhầm Thành `ssrf_blocked` Trên `XING-5` & `FAN-5` (`RL 1813`)

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261129-001` (`SPEC.md` Ref: `INV-DNS-SSRF-0517`) |
| **Ngày xảy ra / điều tra** | Xảy ra `2026-11-29T07:41:02Z` – `07:41:50.882Z` (`14:41:02–14:41:50 +07:00`) · Điều tra `2026-11-29T14:53+07:00` |
| **Request chính** | `req-a3b53055634946bcb7418b066de119dc` (`request_logs.id = 1813`, `request_attempts.id = 2825, 2826, 2827`, `diagnostic_events.id = 5104, 5105, 5106, 5107`) |
| **Chuỗi liên quan** | `RL 1808` (`req-a49ebe963fde4f0db17f401729f5f0ef`), `RL 1809` (`req-cb4bd9a98d274efc90171c7a9111ea4a`), `RL 1810` (`req-1798cb26d65140bb8ad900b985e388c2`), `RL 1811` (`req-0d06f5c577f343178734c824ee3ef506`), `RL 1812` (`req-5abbac1967944b82992b10ca1b4441e8`), `RL 1813` (`req-a3b53055634946bcb7418b066de119dc`); đối chứng `RL 1796..1807` |
| **Session / Turn** | `session-df0ec249-105a-41b3-bc60-4fda363d7e7d` / `turn_5_319f56aa` (`trace_id = trc-a3b53055634946bcb7418b066de119dc`, `prior_session_turns = 1`) |
| **Client / Template / Leg / Provider** | `cli-dsh` (`dsh`, `TEXT_TOOL`, `53` tools) → `tpl-dsh` (`config_version = 43`, dây `XING-5 → CLI-1 → FAN-5`) · `XING-5` (`prov-example-relay`, `https://api.example-relay.invalid`, `gpt-6.1-sol`, `sk-••••`) · `CLI-1` (`prov-cline`, `gate_blocked`) · `FAN-5` (`prov-example-relay`, `https://api.example-relay.invalid`, `deepseek-flash-economy`, `sk-••••`) |
| **Mã lỗi / Cảnh báo** | `HTTP 502` (`outcome = final_error`) · `final_error_class = ssrf_blocked` · `error_code = dns_resolution_failed` · `NH_WIRE_TRACE` (`ssrf_guard`) |
| **Phiên bản Router lúc xảy ra** | `v0.5.17` (`system_events.id = 387`, khởi động `2026-11-29T07:27:54.217Z`, `routing_version = 43`, `catalog_revision = 241`) |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` kích hoạt bởi `HOST_NETWORK_DNS_OUTAGE` (**`FIXED_IN_V0518`** — đã vá đủ 3 lỗi thiết kế trong `v0.5.18`) |

---

## 1. Tóm tắt kết luận (Đọc 30 giây)

- **Nguyên nhân kích hoạt trực tiếp từ hạ tầng host:** Trong khoảng `48` giây (`07:41:02Z` → `07:41:50Z`, tức `14:41:02` → `14:41:50 +07:00`), card mạng Ethernet trên máy Windows gặp sự cố mất/nhảy link (`e1dexpress` Event ID `27` lúc `14:41:07 +07:00`, nối lại `14:41:11`, kéo theo `Configuration-Change-Monitor` lúc `14:41:18` và `Hyper-V-VmSwitch` reset NIC lúc `14:41:25–14:41:27`). Kết quả là kết nối đang mở ở `RL 1808` đứt bằng `ReadError` sau `16,346.3 ms`, và toàn bộ `6` lượt retry kế tiếp (`RL 1808..1813`) chết tại bước phân giải DNS trên cả `api.example-relay.invalid` (`XING-5`) lẫn `api.example-relay.invalid` (`FAN-5`).
- **Xác minh đối chứng:** Kiểm tra DNS trực tiếp lúc `14:54:58 +07:00` cho thấy cả hai domain phân giải về IP public hợp lệ (`api.example-relay.invalid` → `203.0.113.10`, `203.0.113.11`; `api.example-relay.invalid` → `203.0.113.12`, `203.0.113.13`), không vi phạm chính sách SSRF. `CLI-1` bị `gate_blocked` (`Max output 215000 > 128000`) là đúng cấu hình (`max_output = 128000`).
- **3 lỗi thiết kế thật trong `nh-router` lộ ra từ sự cố này:**
  1. **Gộp nhầm lỗi DNS mạng thành `ssrf_blocked` & phá Cache-Safe Priority #1:** `ssrf_ip_policy` ném `SsrfBlockedError(code="dns_resolution_failed")` khi `getaddrinfo` gặp `OSError`, khiến `upstream_attempt_io` gắn `error_class="ssrf_blocked"` + `force_next_leg=True`, `wire_trace_recorder` báo `"SSRF guard chặn"`, và `error_script_engine` bỏ qua bước `retry(1)` trên `XING-5` — ép nhảy dây sớm ngay sau 1 lần DNS chớp tắt, đe dọa chuỗi Prompt Cache `62.88%–99.45%`.
  2. **Blocking asyncio event loop:** `upstream_http_probe` gọi đồng bộ `prepare_pinned_target()` (`socket.getaddrinfo`) trực tiếp trên event loop, làm treo toàn bộ server tới `1,104.9 ms` mỗi lần DNS timeout (`RL 1810`).
  3. **Mất số liệu `attempt.latency_ms`:** `t0 = time.perf_counter()` đặt **sau** `prepare_pinned_target()`, khiến toàn bộ các attempt lỗi ở bước DNS ghi `latency_ms = 0.0` dù tổng request tốn `88.4–1,104.9 ms`.

---

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
cd .

# 1. Lấy trace & diagnostic_events của request chính
python.exe -m app.cli --json logs trace req-a3b53055634946bcb7418b066de119dc
python.exe -m app.cli --json logs diagnostics --request-id req-a3b53055634946bcb7418b066de119dc

# 2. Đối chiếu chuỗi session và attempts (SQLite Read-Only)
@'
import sqlite3, json
from app.config import get_settings
conn = sqlite3.connect(f"file:{get_settings().db_path}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
rows = conn.execute("""
SELECT id, request_id, datetime(timestamp, 'unixepoch') AS ts_utc, turn_id, leg_id,
       status_code, outcome_category, final_error_class, final_error_message,
       input_tokens, cached_tokens,
       ROUND(CASE WHEN input_tokens>0 THEN 100.0*cached_tokens/input_tokens ELSE 0 END, 2) AS cache_pct,
       ROUND(latency_ms, 1) AS latency_ms, prefix_hash
FROM request_logs
WHERE session_id = ?
ORDER BY id
""", ("session-df0ec249-105a-41b3-bc60-4fda363d7e7d",)).fetchall()
print(json.dumps([dict(r) for r in rows], indent=2, ensure_ascii=False))
'@ | python.exe -

# 3. Thống kê toàn DB mọi lỗi ssrf_blocked / dns_resolution_failed
@'
import sqlite3, json
from app.config import get_settings
conn = sqlite3.connect(f"file:{get_settings().db_path}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
rows = conn.execute("""
SELECT error_class, error_code, error_message, provider_id, leg_id, COUNT(*) AS cnt,
       MIN(datetime(timestamp, 'unixepoch')) AS first_seen,
       MAX(datetime(timestamp, 'unixepoch')) AS last_seen
FROM request_attempts
WHERE error_class = 'ssrf_blocked' OR error_code = 'dns_resolution_failed'
GROUP BY error_class, error_code, error_message, provider_id, leg_id
ORDER BY last_seen DESC
""").fetchall()
print(json.dumps([dict(r) for r in rows], indent=2, ensure_ascii=False))
'@ | python.exe -

# 4. Kiểm tra DNS và sự kiện NIC trên Windows quanh thời điểm sự cố
@'
import socket, json, os, urllib.request
res = {"env_proxies": {k: v for k, v in os.environ.items() if "proxy" in k.lower()}, "sys_proxies": urllib.request.getproxies(), "dns": {}}
for host in ("api.example-relay.invalid", "api.example-relay.invalid", "api.openai.com"):
    infos = socket.getaddrinfo(host, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
    res["dns"][host] = sorted({i[4][0] for i in infos})
print(json.dumps(res, indent=2))
'@ | python.exe -
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date '2026-11-29 14:40:50'); EndTime=(Get-Date '2026-11-29 14:45:00')} | Select-Object TimeCreated, Id, ProviderName, LevelDisplayName, Message
```

---

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Chuỗi `RL 1802..1813` trong `session-df0ec249-105a-41b3-bc60-4fda363d7e7d` (`cli-dsh`, `prefix_hash = fda86c5fa5e31487529e2548882bcb0f`)

*(Toàn bộ session có `18` requests từ `RL 1796` đến `RL 1813`; các lượt `RL 1796..1807` đều đạt `200 OK` trên `XING-5`, key `sk-••••`.)*

| `id` | `ts_utc` | `turn_id` | Leg cuối | Status | `input` | `cached` | Cache % | `latency` (ms) | `path_summary` / Ghi chú |
|---:|---|---|---|---:|---:|---:|---:|---:|---|
| `1802` | `07:39:29` | `turn_3_293d1d55` | `XING-5` | `200` | `70,350` | `44,236` | `62.88%` | `26,576.9` | `XING-5` (`warning=0`) |
| `1803` | `07:39:50` | `turn_4_319f56aa` | `XING-5` | `200` | `82,130` | `56,115` | `68.32%` | `19,712.3` | `XING-5` (`warning=0`) |
| `1804` | `07:40:02` | `turn_4_319f56aa` | `XING-5` | `200` | `83,179` | `65,638` | `78.91%` | `11,591.5` | `XING-5` (`warning=0`) |
| `1805` | `07:40:13` | `turn_4_319f56aa` | `XING-5` | `200` | `83,786` | `66,457` | `79.32%` | `10,712.4` | `XING-5` (`warning=0`) |
| `1806` | `07:40:38` | `turn_4_319f56aa` | `XING-5` | `200` | `65,402` | `65,042` | **`99.45%`** | `24,760.8` | `XING-5` (`warning=0`) |
| `1807` | `07:41:01` | `turn_5_319f56aa` | `XING-5` | `200` | `84,824` | `66,867` | `78.83%` | `22,038.0` | `XING-5` (`warning=0`) |
| **`1808`** | `07:41:21` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `19,074.0` | `XING-5 (5xx ReadError 16,346.3ms → retry) -> XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |
| **`1809`** | `07:41:23` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `175.8` | `XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |
| **`1810`** | `07:41:26` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `1,104.9` | `XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |
| **`1811`** | `07:41:33` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `424.9` | `XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |
| **`1812`** | `07:41:40` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `154.6` | `XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |
| **`1813`** | `07:41:50` | `turn_5_319f56aa` | `FAN-5` | **`502`** | `0` | `0` | `0.00%` | `88.4` | `XING-5 (ssrf_blocked) -> CLI-1 (gate) -> FAN-5 (ssrf_blocked)` |

### 3.2. Chi tiết `attempts` & `diagnostic_events` của `RL 1813` (`req-a3b53055634946bcb7418b066de119dc`)
- **Attempts:**
  1. `id=2825` (`attempt_no=1`, `XING-5`, `prov-example-relay`, `sk-••••`): `502`, `error_class = "ssrf_blocked"`, `error_code = "dns_resolution_failed"`, `error_message = "DNS failed for api.example-relay.invalid"`, `script_action = "next_leg"`, `latency_ms = 0.0`, `warnings_count = 1`.
  2. `id=2826` (`attempt_no=2`, `CLI-1`, `prov-cline`): `attempt_kind = "gate_blocked"`, `gate_reason = "Max output 215000 > 128000"`, `latency_ms = 0.0`.
  3. `id=2827` (`attempt_no=3`, `FAN-5`, `prov-example-relay`, `sk-••••`): `502`, `error_class = "ssrf_blocked"`, `error_code = "dns_resolution_failed"`, `error_message = "DNS failed for api.example-relay.invalid"`, `script_action = "next_leg"`, `latency_ms = 0.0`, `warnings_count = 1`.
- **Diagnostics (`4` bản ghi):**
  - `id=5104` (`07:41:50.803Z`, `DEBUG`): `NH_GATE_BLOCKED_LEG` (`CLI-1`, `"Max output 215000 > 128000"`).
  - `id=5105` (`07:41:50.875Z`, `DEBUG`): `effort_clamped` (`XING-5`, `'none' → 'low'`). Giải thích vì sao `attempt_no=1` có `warnings_count=1` trong khi `request_logs.warning_count=0`.
  - `id=5106` (`07:41:50.875Z`, `DEBUG`): `effort_clamped` (`FAN-5`, `'none' → 'low'`). Giải thích `attempt_no=3` có `warnings_count=1`.
  - `id=5107` (`07:41:50.882Z`, `INFO`): `NH_WIRE_TRACE` (`openai_responses -> openai_responses`, `stream = true`, `tool_count = 53`, `input_item_count = 90`, `error_stage = {"code": "ssrf_guard", "label": "SSRF guard chặn", "source": "ssrf_guard"}`, `upstream_res.stream_started = false`, `client_res.kind = "error_response"`, `ok = true`, `anomalies = []`, `healed_frames = 0`).

### 3.3. Đối chiếu Windows System Event Log, tần suất DB & kiểm tra DNS sau sự cố
- **Thống kê toàn DB `request_attempts`:** Toàn bộ lịch sử DB chỉ có duy nhất cụm `6` requests `RL 1808..1813` (`07:41:02Z` → `07:41:50Z`) dính `ssrf_blocked` / `dns_resolution_failed`: `6` lần trên `XING-5` (`api.example-relay.invalid`) và `6` lần trên `FAN-5` (`api.example-relay.invalid`).
- **Tương quan 1:1 với Windows System Event Log:**
  - `07:41:07Z` (`14:41:07 +07:00`): `e1dexpress` Event ID `27` (`Warning` — Intel Ethernet link down), ngay trong khi `RL 1808` Attempt 1 đang stream từ `07:41:02Z`.
  - `07:41:11Z` (`14:41:11 +07:00`): `e1dexpress` Event ID `32` (`Information` — link up).
  - `07:41:18Z` (`14:41:18 +07:00`): `Microsoft-Windows-Configuration-Change-Monitor` Event ID `1` — trùng giây với `RL 1808` Attempt 1 kết thúc bằng `ReadError` sau `16,346.3 ms`, rồi Attempt 2 (`retry`) & Attempt 4 dính `DNS failed`.
  - `07:41:25Z` – `07:41:27Z` (`14:41:25` – `14:41:27 +07:00`): `Microsoft-Windows-Hyper-V-VmSwitch` ghi nhận disconnect & re-init liên hoàn trên `Default Switch` và `WSL (Hyper-V firewall)`, làm DNS trên host tiếp tục rớt trong suốt `RL 1809..1813`.
- **Kiểm tra DNS & Proxy thực tế tại `14:54:58 +07:00`:** `env_proxies = {}`, `sys_proxies = {}`; `api.example-relay.invalid` → `["203.0.113.10", "203.0.113.11"]`; `api.example-relay.invalid` → `["203.0.113.12", "203.0.113.13"]`; `api.openai.com` → `["162.159.140.245", "172.66.0.243"]`.
- **File log JSONL:** `data/logs/nh-router.jsonl` và `data/logs/nh-router-error.jsonl` có `LastWriteTime = 29/11/2026 00:03:29 +07:00`, nên không chứa các sự kiện lúc `14:41 +07:00`.

---

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. **Nơi phát sinh ngoại lệ DNS nhưng gán lớp `SsrfBlockedError` ([`ssrf_ip_policy/atom.py`](file:///d:/Code/nh-router/app/atoms/L0_foundation/ssrf_ip_policy/atom.py#L159-L175)):**
   - `_resolve_host_ips()` gọi `socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)`. Khi mạng đứt hoặc DNS resolver chưa hồi, `socket.getaddrinfo` ném `OSError` (`socket.gaierror`), nhưng hàm lại bọc vào `SsrfBlockedError(f"DNS failed for {host}", code="dns_resolution_failed", ...)`.
2. **Nơi chặn trên event loop & bỏ sót đo thời gian ([`upstream_http_probe/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L195-L203), [`L236-L239`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L236-L239)):**
   - `send_upstream_attempt()` gọi đồng bộ `prepare_pinned_target(cur_url, resolve_dns=opts.ssrf_resolve_dns)` ở dòng `195` (và `probe_http_get_json` ở dòng `87`) ngay trên luồng asyncio thay vì chạy qua threadpool (`anyio.to_thread.run_sync`).
   - Biến `t0` chỉ được khởi tạo ở dòng `200` (sau khi `prepare_pinned_target` xong). Do đó khi `prepare_pinned_target` ném `SsrfBlockedError`, nhánh `except` ở dòng `237` thấy `t0 is None` nên giữ `ms = 0.0`, làm mất hoàn toàn `attempt.latency_ms` (trong khi `RL 1810` mất `1,104.9 ms` chờ DNS).
3. **Nơi gộp thành `ssrf_blocked` và ép nhảy leg ngay lập tức ([`upstream_attempt_io/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py#L208-L209), [`error_script_engine/atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/error_script_engine/atom.py#L79-L98)):**
   - `classify_and_record_turn_failure()` kiểm tra `if isinstance(net_exc, SsrfBlockedError): return FailureClassification("ssrf_blocked", "ssrf_blocked", 502, force_next_leg=True, reason=clean_err)`, **không phân biệt** `code == "dns_resolution_failed"` (lỗi mạng nhất thời) với `blocked_ip` / `loopback_disabled` / `blocked_scheme` / `blocked_host` (vi phạm SSRF thật).
   - `step_error_script()` bỏ qua custom rules khi `error_class == "ssrf_blocked"` và nhảy thẳng vào nhánh `force_next_leg` (dòng `90–98`), bỏ qua bước `retry(1)` của preset `standard`.
4. **Nơi gắn nhãn hiển thị sai trên UI/Trace ([`wire_trace_recorder/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L72-L73)):**
   - `classify_error_stage()` map `ec == "ssrf_blocked"` → `{"code": "ssrf_guard", "label": "SSRF guard chặn", "source": "ssrf_guard"}`, khiến người vận hành hiểu nhầm sang lỗi bảo mật SSRF.
5. **Kiểm tra cổng `CLI-1` & quy tắc `IR-03` (`tap_mode = False` vs `tap_mode = True`):**
   - `CLI-1` bị chặn ở [`upstream_http_executor/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L71-L87) bởi AND-Gate (`Max output 215000 > 128000` so với `CLI-1.max_output = 128000`). Đây là hành vi đúng thiết kế.
   - Theo `IR-03`: Vì lỗi xảy ra ở DNS pre-check trước khi mở socket TCP (`stream_started = false`, `stage3` là error stub `502`), cả 2 nhánh `BaseStreamTranslator` (`tap_mode = False` và `tap_mode = True`), `PreCommitSseShield` và `StreamWireObserver` đều chưa được kích hoạt; client nhận HTTP `502` JSON error thống nhất.

---

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- **Nhận định SAI 1 (nếu chỉ nhìn `NH_WIRE_TRACE` & path summary):**
  - Thấy `error_class = ssrf_blocked`, `error_stage.label = "SSRF guard chặn"`, dễ kết luận nhầm rằng `api.example-relay.invalid` / `api.example-relay.invalid` đã trỏ DNS về IP nội bộ/loopback (`127.0.0.1` / `10.x` / `192.168.x`) nên bị tường lửa SSRF của `nh-router` chặn để bảo vệ hệ thống.
  - **Sự thật ĐÚNG:** Không có IP nội bộ nào bị trả về. `SsrfBlockedError` dùng chung cho cả lỗi mạng `OSError` từ `socket.getaddrinfo` (`code="dns_resolution_failed"`), kích hoạt đúng vào cửa sổ `48s` (`07:41:02Z–07:41:50Z`) khi `e1dexpress` & `Hyper-V-VmSwitch` trên Windows làm đứt mạng/DNS.
- **Nhận định SAI 2 (nếu thấy do mạng host rồi bỏ qua không kiểm tra code router):**
  - Thấy nguyên nhân gốc là rớt mạng LAN trên host nên kết luận router hoạt động hoàn hảo.
  - **Sự thật ĐÚNG:** Sự cố mạng host đã phơi bày **3 lỗi thiết kế thật trong `nh-router`**: (1) gộp `dns_resolution_failed` vào `ssrf_blocked` làm sai nhãn chẩn đoán và ép `force_next_leg=True` (bỏ qua `retry(1)`, vi phạm Cache-Safe Priority #1); (2) gọi `socket.getaddrinfo` đồng bộ trên asyncio event loop (đóng băng loop tới `1,104.9 ms`); (3) đặt `t0` sau `prepare_pinned_target()` làm mất `attempt.latency_ms = 0.0`.

---

## 6. Phán quyết & Hành động đã thực hiện

- **Phán quyết:** `ROUTER_OR_BRIDGE_BUG` kích hoạt bởi `HOST_NETWORK_DNS_OUTAGE` → **`FIXED_IN_V0518`**.
- **Hành động đã thực hiện (`v0.5.18`):**
  1. **Tách `dns_resolution_failed` khỏi `ssrf_blocked` (giữ fail-closed SSRF & Cache-Safe Priority #1):** Sửa [`upstream_attempt_io/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py#L208-L212) để `SsrfBlockedError(code="dns_resolution_failed")` trả `FailureClassification("5xx", "dns_resolution_failed", 502, force_next_leg=False)` (cho phép `retry(1)` trên cùng leg), thêm `"dns_resolution_failed"` vào `skip_streak` ở [`upstream_stream_outcome/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L201), và map `error_code == "dns_resolution_failed"` sang `{"code": "upstream_dns", "label": "Lỗi phân giải DNS", "source": "upstream_network"}` ở [`wire_trace_recorder/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py#L72-L73).
  2. **Không block event loop & đo đủ `attempt.latency_ms`:** Sửa [`upstream_http_probe/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L86-L90) & [`L195-L203`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L195-L203) để đặt `t0 = time.perf_counter()` **trước** `prepare_pinned_target()` và bọc gọi hàm qua `anyio.to_thread.run_sync(partial(...), abandon_on_cancel=True)`.
  3. **Kiểm chứng & Lưu vết:** Thêm regression tests vào [`test_L3_upstream_http_executor.py`](file:///d:/Code/nh-router/tests/atoms/test_L3_upstream_http_executor.py) và [`test_L3_wire_trace_recorder.py`](file:///d:/Code/nh-router/tests/atoms/test_L3_wire_trace_recorder.py); đồng bộ version `0.5.18`, rebuild `ui/dist/`, lưu hồ sơ `INV-20261129-001` và cập nhật [`INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md), [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) §4 (`INV-DNS-SSRF-0517`), [`CHANGELOG.md`](file:///d:/Code/nh-router/CHANGELOG.md).

---

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

1. Lỗi `ssrf_blocked` (`dns_resolution_failed`) tái xuất hiện hàng loạt khi host có mạng bình thường hoặc xuất hiện trên chỉ **1** provider cụ thể trong thời gian dài (dấu hiệu domain provider đổi thật sang IP nội bộ / hết hạn domain hoặc bị DNS sinkhole).
2. Khi DNS chớp tắt `1–2s`, việc `force_next_leg=False` chưa được vá khiến `XING-5` bị nhảy sang `FAN-5` ngay lập tức ở lần rớt đầu tiên và làm vỡ Prompt Cache (`62%–99%` tụt về `0%`).
3. Hệ thống xuất hiện lag / đứng đồng loạt các request đang mở (UI SSE heartbeat, health check) mỗi khi `getaddrinfo` timeout vì chạy đồng bộ trên event loop.

---

## 8. Chưa làm / Chưa verify

- Đã sửa mã nguồn, kiểm chứng bằng unit/regression tests (`57/57` PASS với mock `socket.getaddrinfo`) và `tests/test_design_spec.py` + `tests/atoms/test_arch_guard.py`, nhưng **chưa restart daemon `nh-router` đang chạy và chưa test live** với một sự cố đứt DNS thật.
- Chưa xác định nguyên nhân phần cứng/driver/switch LAN gây `e1dexpress` Event ID `27` lúc `14:41:07 +07:00` và `Hyper-V-VmSwitch` reset NIC lúc `14:41:25 +07:00`.
- Kênh log Windows `Microsoft-Windows-DNS-Client/Operational` đang tắt trên máy (trả exit code `1`, không có bản ghi) nên chưa đọc được mã lỗi DNS chi tiết cấp OS tại thời điểm `07:41:02Z–07:41:50Z`.
- Chưa điều tra vì sao file runtime `data/logs/nh-router.jsonl` và `nh-router-error.jsonl` có `LastWriteTime = 29/11/2026 00:03:29 +07:00` và không chứa bản ghi phiên chạy `07:27:54Z` (`v0.5.17`).
