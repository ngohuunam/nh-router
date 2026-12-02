# INV-20261202-001 — `XING-5` `502 cyber_policy` / Turn Limit `104/105` Failover Sang `CLI-1` & Cảnh Báo `sse_unknown_delta_keys` (`provider_metadata`, `reasoning_details`)

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261202-001` |
| **Ngày xảy ra / điều tra** | Xảy ra `2026-12-02T01:24:30Z` (`RL 4266`, `08:24:30 +07:00`) & `2026-12-02T02:41:48Z` (`RL 4478`, `09:41:48 +07:00`) · Điều tra `2026-12-02T09:44+07:00` |
| **Request chính** | • `req-2c4180265540419f8a069213ae839520` (`request_logs.id = 4478`, `request_attempts.id = 5966, 5967`, `diagnostic_events.id = 9510..9514`)<br>• `req-8e5cff1efccf4f67b9abddb764b6ec38` (`request_logs.id = 4266`, `request_attempts.id = 5674..5676`, `diagnostic_events.id = 9005..9008`) |
| **Chuỗi liên quan** | `RL 4251, 4253, 4256..4275` (`turn_11..16`, `XING-5` ↔ `CLI-1`) và `RL 4468..4488` (`turn_15..17`, `CLI-1`) |
| **Session / Turn** | `session-044c2c76-306b-4836-903c-b54fba00db4e` / `turn_13_319f56aa` (`RL 4266`) & `turn_16_6a7bbad6` (`RL 4478`) |
| **Client / Template / Leg / Provider** | `cli-dsh` (`dsh`) / `tpl-dsh` (`config_version = 43`) / `XING-5` (`prov-xingchi-api`, `gpt-6.1-sol`, `openai_responses`, `sk-••••••••f104`) → `CLI-1` (`prov-cline`, `cline-pass/deepseek-v4.1-flash-1017`, `openai`, `sk_••••••••3ecf`) |
| **Mã lỗi / Cảnh báo** | • `RL 4478`: `HTTP 200` (`success`) · `WARNING`: `NH_TURN_LIMIT_BLOCKED` (`XING-5` `104/105`), `sse_unknown_delta_keys` (`['reasoning_details']`, `['provider_metadata']`) · `INFO`: `chat_tools_with_reasoning_unsupported`, `NH_WIRE_TRACE` (`ok = true`)<br>• `RL 4266`: `HTTP 200` (`recovered`) · Attempt `1..2` `XING-5` `502 cyber_policy` (`26.5s + 25.0s`) → Attempt `3` `CLI-1` `200 OK` (`~11.19s`) · `WARNING`: `sidecar_issuer_mismatch` (`tool_crypto`), `sse_unknown_delta_keys` (`['provider_metadata']`) · `INFO`: `chat_tools_with_reasoning_unsupported`, `NH_WIRE_TRACE` (`ok = true`) |
| **Phiên bản Router lúc xảy ra** | `v0.5.21` (`app.__version__ = "0.5.21"`, `config_version = 43`) |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (`XING-5` `502 cyber_policy` + Proactive Gate `104/105` — failover & retry đúng chuẩn Cache-Safe Priority #1) + `BENIGN_VENDOR_SPEC_TELEMETRY` (`CLI-1` `provider_metadata` & `reasoning_details` — `KEEP_WARNING`, không sụt KV-Cache; bảo toàn `anomalies = []`) |

---

## 1. Tóm tắt kết luận (Đọc 30 giây)

1. **Cả 2 request đều thành công hoàn toàn cho coding client `cli-dsh` (`HTTP 200`, `NH_WIRE_TRACE ok = true`, `anomalies = []`, `healed_frames = 0`), không có dấu hiệu hỏng dữ liệu hay lộ secret:**
   - **`req-2c4180265540419f8a069213ae839520` (`RL 4478`, `TEXT_TOOL`):** `XING-5` bị Proactive Gate chặn chủ động (`NH_TURN_LIMIT_BLOCKED`: `"Hết lượt phiên Provider (104/105, xoay ở 104)"`), router chuyển ngay sang `CLI-1` trong `3,543.8 ms`, Prompt Cache đạt **`99.52%`** (`113,280 / 113,831`).
   - **`req-8e5cff1efccf4f67b9abddb764b6ec38` (`RL 4266`, `VISION`):** `XING-5` trả `HTTP 502` (`error_type = "invalid_request"`, `error_code = "cyber_policy"`, `"This content was flagged for possible cybersecurity risk..."`) ở Attempt 1 (`26,520.6 ms` → `retry`) và Attempt 2 (`25,019.8 ms` → `next_leg`), sau đó failover sang `CLI-1` (Attempt 3 `~11.19s` theo mốc `diagnostic_events`, tổng request `62,814.0 ms`), Prompt Cache đạt **`93.54%`** (`198,784 / 212,505`).
2. **Vì sao `retry(1)` cho `502 cyber_policy` trên `XING-5` vẫn có ích (không được cắt bỏ mù quáng):**
   - Trong toàn DB có `5` request dính `502 cyber_policy` trên `XING-5` (`RL 4251, 4253, 4261, 4262, 4266`). **`2/5` (`40%`: `RL 4261` cache `100.0%` và `RL 4262`) vượt qua ngay trên Attempt 2 (`retry`) của `XING-5`** mà không phải đổi leg, giữ nguyên bám dính `(XING-5, sk-••••••••f104)`.
3. **Bản chất 3 cảnh báo lặp trên `CLI-1` (`prov-cline` / `cline-pass/deepseek-v4.1-flash-1017`):**
   - `sse_unknown_delta_keys` (`['provider_metadata']` `273` lần toàn DB; `['reasoning_details']` `209` lần): Cline gateway đính kèm telemetry chi phí/routing (`provider_metadata`) và cấu trúc reasoning (`reasoning_details`) vào `choices[0].delta`. `stream_openai.py` vẫn đọc `delta.reasoning` bình thường và `OpenAIResponsesStreamEmitter` (`tap_mode = False`) lọc sạch khi phát về `cli-dsh`. Prompt Cache chuỗi `RL 4468..4488` ổn định **`98.08% – 99.93%`**.
   - `sidecar_issuer_mismatch` (`68` lần trên `CLI-1`): Khi `RL 4266` failover từ `XING-5` (`expected_issuer_fp = 07398ed97d2c`) sang `CLI-1` (`actual_issuer_fp = 6c073b820ee3`), `turn_state.py` chủ động bỏ qua hydrate `tool_crypto` của issuer cũ (cơ chế bảo vệ Zero-Bloat).
   - `chat_tools_with_reasoning_unsupported` (`201` lần mức `INFO`): `prov-cline` có `protocol_capabilities_json = "{}"`, dùng mặc định `supports_chat_tools_with_reasoning = False` của `openai` nên `openai_chat.py` clamp `reasoning_effort = "none"` khi request có `136` tools.

---

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
cd d:\Code\nh-router

# 1. Lấy trace & diagnostics cho 2 request
C:\Python314\python.exe -m app.cli --json logs trace req-2c4180265540419f8a069213ae839520
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-2c4180265540419f8a069213ae839520
C:\Python314\python.exe -m app.cli --json logs trace req-8e5cff1efccf4f67b9abddb764b6ec38
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-8e5cff1efccf4f67b9abddb764b6ec38

# 2. Đối chiếu chuỗi lân cận cùng session (SQLite Read-Only)
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); conn.row_factory = sqlite3.Row; rows = conn.execute('SELECT id, request_id, turn_id, request_type, leg_id, status_code, outcome_category, input_tokens, cached_tokens, ROUND(CASE WHEN input_tokens>0 THEN 100.0*cached_tokens/input_tokens ELSE 0 END, 2) AS cache_pct, reasoning_tokens, output_tokens, ROUND(latency_ms, 1) AS latency_ms, prefix_hash, warning_count, drift_count, path_summary FROM request_logs WHERE session_id = ? AND ((id BETWEEN 4256 AND 4275) OR (id BETWEEN 4468 AND 4488)) ORDER BY id', ('session-044c2c76-306b-4836-903c-b54fba00db4e',)).fetchall(); print(json.dumps([dict(r) for r in rows], indent=2, ensure_ascii=False))"

# 3. Thống kê tần suất toàn DB cho các event_code liên quan và cyber_policy
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); diag = conn.execute('''SELECT event_code, json_extract(wire_shape_json, '$.unknown_keys') AS ukeys, json_extract(wire_shape_json, '$.namespace') AS ns, provider_id, leg_id, COUNT(*) AS cnt, MIN(ts_utc) AS first_seen, MAX(ts_utc) AS last_seen FROM diagnostic_events WHERE event_code IN ('sse_unknown_delta_keys', 'sidecar_issuer_mismatch', 'chat_tools_with_reasoning_unsupported') GROUP BY event_code, ukeys, ns, provider_id, leg_id ORDER BY event_code, cnt DESC''').fetchall(); cyber = conn.execute('''SELECT request_log_id, attempt_no, leg_id, status_code, error_code, script_action, ROUND(latency_ms,1) AS latency_ms FROM request_attempts WHERE error_code = 'cyber_policy' ORDER BY id''').fetchall(); print(json.dumps({'diag': diag, 'cyber_policy': cyber}, indent=2, ensure_ascii=False))"
```

---

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Chuỗi quanh `RL 4266` (`req-8e5cff1efccf4f67b9abddb764b6ec38`) & toàn bộ sự cố `502 cyber_policy`

Toàn bộ `5` request trong DB từng dính `error_code = "cyber_policy"` trên `XING-5`:

| `RL` | Attempt 1 (`XING-5`) | Attempt 2 (`XING-5`) | Attempt 3 (`CLI-1`) | Kết quả cuối | Cache % (`cached / input`) | Tổng `latency_ms` |
|---:|---|---|---|---|---:|---:|
| `4251` | `502 cyber_policy` (`10.7s`, `retry`) | `502 cyber_policy` (`15.6s`, `next_leg`) | `200 OK` | `recovered` (`CLI-1`) | `0.0%` (`0 / 142,839`) | `38,784.6` |
| `4253` | `502 cyber_policy` (`22.5s`, `retry`) | `502 cyber_policy` (`16.3s`, `next_leg`) | `200 OK` | `recovered` (`CLI-1`) | `71.79%` (`142,720 / 198,814`) | `62,113.4` |
| `4261` | `502 cyber_policy` (`26.8s`, `retry`) | **`200 OK`** | — | `recovered` (`XING-5`) | **`100.0%`** (`155,512 / 155,515`) | `63,338.0` |
| `4262` | `502 cyber_policy` (`13.7s`, `retry`) | **`200 OK`** | — | `recovered` (`XING-5`) | `0.0%` (`0 / 158,659`) | `26,683.2` |
| **`4266`** | `502 cyber_policy` (`26.5s`, `retry`) | `502 cyber_policy` (`25.0s`, `next_leg`) | **`200 OK`** | `recovered` (`CLI-1`) | **`93.54%`** (`198,784 / 212,505`) | `62,814.0` |

Diễn biến chuỗi lân cận `RL 4261..4269` trong `session-044c2c76-306b-4836-903c-b54fba00db4e`:
- `RL 4261..4265`: `XING-5` (`sk-••••••••f104`, `prefix_hash = e738a3c80c28dfd1d1ddc7da70ef337c`), đạt `96.58%–100.0%` cache ở `RL 4261, 4264, 4265` (`0` warnings, `0` drift).
- **`RL 4266`**: `XING-5` lỗi `502 cyber_policy` 2 lần (`26,520.6 ms` + `25,019.8 ms`) với cùng thông điệp chính sách của ChatGPT/OpenAI relay (`"To get authorized for security work, join the Trusted Access for Cyber program: https://chatgpt.com/cyber"`). Failover sang `CLI-1` (Attempt 3 `id = 5676`): `diagnostic_events` mở đầu lúc `01:24:18.862Z` (`sidecar_issuer_mismatch`) và hoàn tất lúc `01:24:30.048Z` (`NH_WIRE_TRACE`), tức thời gian chạy riêng của `CLI-1` là `~11.19 s`.
- **Giải thích `request_attempts.warnings_count = 8` vs `request_logs.warning_count = 2` trên `RL 4266`:**
  - `Attempt 3` nhận `8` `DiagnosticWarning` thô từ `protocol-bridge`: `6× sidecar_issuer_mismatch` (`tool_crypto` cho nhiều tool call từ turn trước của `XING-5`, phát sinh `12` dòng ở `nh-router-error.jsonl` do cả logger `protocol_bridge.turn_state` và consumer), `1× sse_unknown_delta_keys` (`['provider_metadata']`), và `1× chat_tools_with_reasoning_unsupported` (mức `INFO`).
  - `log_event_codec` dedupe theo 4-tuple `(code, field, disc, attempt_no)` còn `3` bản ghi `diagnostic_events` (cộng `NH_WIRE_TRACE` thành `4`), trong đó chỉ có **`2`** bản ghi `severity IN ('WARNING', 'ERROR')` (`sidecar_issuer_mismatch` + `sse_unknown_delta_keys`) → `request_logs.warning_count = 2`, `drift_count = 1`.
- **Ghi chú đồng hồ `request_attempts.latency_ms`:** `Attempt 3` ghi `latency_ms = 62,814.0 ms` bằng đúng `request_logs.latency_ms` (đo từ `t0` của request qua cả 2 attempt fail trước đó `26.5s + 25.0s`), thay vì thời gian riêng của `CLI-1` (`~11.19 s`).
- **Kết quả kiểm tra sâu `502 cyber_policy` trên `XING-5` (loại trừ giả thuyết "lỗi do ảnh `VISION`"):**
  - `RL 4251` (`turn_10_c134635b`, `input_tokens = 142,839`) là **`TEXT_TOOL`** (chưa gửi ảnh) đã dính `502 cyber_policy` **2 lần** (`10.7s` + `15.6s`) trước khi ảnh xuất hiện ở `RL 4253` (`VISION`).
  - Toàn DB trên `XING-5` ghi nhận **`78` request `VISION` thành công (`200 OK`, `RL 1792..4268`)**; lỗi `cyber_policy` chỉ xuất hiện ở `8` attempts trên `5` request (`RL 4251, 4253, 4261, 4262, 4266`) — **100% nằm trong cùng 1 phiên duy nhất** (`session-044c2c76-306b-4836-903c-b54fba00db4e`, `prefix_hash = e738a3c80c28dfd1d1ddc7da70ef337c`), `0` session khác bị.
  - Mọi attempt `502 cyber_policy` đều mất **`10,696 ms – 26,838 ms`** trước khi trả `502` (kèm `provider_request_id` 2 phần đặc trưng của relay OpenAI/ChatGPT và link chính chủ `https://chatgpt.com/cyber` — *Trusted Access for Cyber*), chứng tỏ **bộ giám sát an toàn suy luận/đầu ra theo thời gian thực (output/reasoning safety monitor)** của OpenAI phía sau `prov-xingchi-api` nhận diện nhầm (false positive) từ ngữ cảnh code/công cụ (`136` tools, `142k–212k` tokens), chứ không phải bộ lọc từ chối ảnh UI đầu vào.
  - Đã rà toàn bộ `d:\Code\nh-router\ui\src\` và `D:\Code\nh-ui\packages\`: Web UI hiện **chưa có** giao diện cấu hình `protocol_capabilities` hay `supports_chat_tools_with_reasoning` (UI chỉ chỉnh 5 cổng `TEXT / TOOL / VISION / IMAGE / VIDEO` của `catalog_capabilities`), nên `prov-cline` và `CLI-1` đều đang giữ `protocol_capabilities_json = "{}"`.

### 3.2. Chuỗi quanh `RL 4478` (`req-2c4180265540419f8a069213ae839520`) trên `CLI-1`

| `RL` | `turn_id` | Leg | `input_tokens` | `cached_tokens` | `cache_pct` | `reasoning_tokens` | `output_tokens` | `latency_ms` | `warning_count` | `drift_count` |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `4468..4477` | `turn_15..16` | `CLI-1` | `109,067 → 113,158` | `108,672 → 113,024` | **`98.61% – 99.93%`** | `0 – 1,002` | `134 – 1,698` | `3,094.8 – 7,065.8` | `2` hoặc `3` | `1` hoặc `2` |
| **`4478`** | `turn_16_6a7bbad6` | `CLI-1` | `113,831` | `113,280` | **`99.52%`** | `112` | `302` | `3,543.8` | `3` | `2` |
| `4479` | `turn_16_6a7bbad6` | `CLI-1` | `114,058` | `113,792` | `99.77%` | `0` | `219` | `3,650.9` | `2` | `1` |
| `4480` | `turn_17_8c613264` | `CLI-1` | `116,411` | `114,176` | `98.08%` | `0` | `2,251` | `9,459.1` | `2` | `1` |
| `4481` | `turn_16_6a7bbad6` | `CLI-1` | `76,750` | `66,176` | `86.22%` *(rút context)* | `44` | `133` | `3,449.0` | `3` | `2` |
| `4482..4488` | `turn_16_6a7bbad6` | `CLI-1` | `78,521 → 87,572` | `76,672 → 85,504` | **`95.55% – 99.56%`** | `0 – 510` | `151 – 2,574` | `3,074.3 – 11,952.1` | `2` hoặc `3` | `1` hoặc `2` |

- **Quy luật `drift_count` rõ ràng 100% trên `CLI-1`:** Mọi request có `reasoning_tokens > 0` (`RL 4468, 4469, 4471, 4472, 4474, 4475, 4478, 4481, 4482, 4484..4488`) đều có `drift_count = 2` (`reasoning_details` + `provider_metadata`) và `warning_count = 3` (cộng thêm `NH_TURN_LIMIT_BLOCKED` trên `XING-5`). Mọi request có `reasoning_tokens == 0` (`RL 4266, 4470, 4473, 4476, 4477, 4479, 4480, 4483`) chỉ có `provider_metadata` (`drift_count = 1`).
- **Tần suất toàn DB (tới `2026-12-02T02:45Z`):**
  - `sse_unknown_delta_keys` (`['provider_metadata']`, `CLI-1`): `273` lần.
  - `sse_unknown_delta_keys` (`['reasoning_details']`, `CLI-1`): `209` lần.
  - `chat_tools_with_reasoning_unsupported` (`CLI-1`): `201` lần (tất cả mức `INFO`).
  - `sidecar_issuer_mismatch` (`tool_crypto`): `68` lần trên `CLI-1` (tương tự `FAN-1`: `64`, `FAN-5`: `33`, `ANT-1`: `31`, `ANT-2`: `31`, `XING-1`: `13` khi failover liên-provider).

---

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế (`IR-03`)

1. **`sse_unknown_delta_keys` (`provider_metadata`, `reasoning_details`):**
   - Trong [`openai_chat.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py#L57-L59), tập `_KNOWN_CHAT_MSG_KEYS` hiện gồm `{"role", "content", "reasoning_content", "reasoning", "tool_calls", "refusal", "function_call", "audio", "annotations"}` — chưa có `reasoning_details` và `provider_metadata`.
   - Trong [`stream_openai.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_openai.py#L244-L250), `check_unknown_keys(delta, _KNOWN_CHAT_MSG_KEYS, ...)` phát cảnh báo `sse_unknown_delta_keys` khi gặp 2 key trên, nhưng dòng `250` vẫn trích xuất bình thường `delta.get("reasoning")` (`thinking_delta: 40` trên `RL 4478`). Đáng chú ý, [`wire_trace.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L473) đã chủ động nhận diện `"reasoning_details" in delta` là `thinking_delta`.
2. **`chat_tools_with_reasoning_unsupported` (`INFO`):**
   - Trong [`capabilities.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/capabilities.py#L79-L96), mặc định của giao thức `openai` đặt `supports_chat_tools_with_reasoning = False` và `supported_efforts = ("none", "minimal", "low", "medium", "high", "xhigh", "max")`. Cả `prov-cline` và `CLI-1` đều đang để `protocol_capabilities_json = "{}"`.
   - Khi request có `136` tools và `reasoning`, [`openai_chat.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py#L182-L194) ghi `INFO` `chat_tools_with_reasoning_unsupported` (`"dropping reasoning_effort"`), đồng thời vì `"none" in caps.supported_efforts` nên gán `wire["reasoning_effort"] = "none"` (giải thích vì sao `upstream_req.top_keys` vẫn còn `"reasoning_effort"`).
3. **`sidecar_issuer_mismatch` (`tool_crypto`):**
   - [`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L557-L582) kiểm tra `stored_fp != req_fp` (`07398ed97d2c` của `XING-5` ≠ `6c073b820ee3` của `CLI-1`) và từ chối nạp `tool_crypto` từ provider khác, tránh gửi nhầm signature/item_id nội bộ giữa 2 upstream khác nhau.
4. **`502 cyber_policy` trên `XING-5`:**
   - [`error_script_classifier/atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/error_script_classifier/atom.py#L157) phân loại `HTTP 502` (không khớp `turn_limit` hay `relay_pool`) vào nhóm `5xx` → `standard["5xx"] = [retry(1), next_leg]`.
5. **Kiểm tra đa chế độ Wire (`IR-03`):**
   - **`tap_mode = False` (trường hợp thực tế `cli-dsh`: `openai_responses → openai`):** `OpenAIResponsesStreamEmitter` chỉ tái phát các sự kiện chuẩn từ `CanonicalStreamEvent`, lọc bỏ hoàn toàn `provider_metadata` & `reasoning_details` trước khi trả về `cli-dsh` (`RL 4478`: `46 → 58` frames; `RL 4266`: `332 → 337` frames; `anomalies = []`). `PreCommitSseShield` không bị ảnh hưởng vì các delta này đến trong stream `200 OK` hợp lệ sau byte đầu.
   - **`tap_mode = True` (nếu có client `openai → openai` chạy qua `CLI-1`):** `BaseStreamTranslator.feed_sse_line()` sẽ pass-through nguyên dòng SSE chứa `provider_metadata` và `reasoning_details` về thẳng client. Theo OpenAI Chat SDK chuẩn, extra fields trên `choices[0].delta` bị bỏ qua an toàn, nhưng cần theo dõi nếu có client strict-schema.

---

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI (dễ phán đoán vội) | Sự thật ĐÚNG (đã kiểm chứng trên DB & mã nguồn) |
|---|---|
| Thấy `502 cyber_policy` trả về thông điệp chính sách của ChatGPT, dễ nghĩ đây là lỗi chặn tất định `100%` nên `retry(1)` trên `XING-5` (`25s`) là vô ích và cần ép `force_next_leg = True`. | Số liệu thực đo trên `5` request dính `cyber_policy` (`RL 4251, 4253, 4261, 4262, 4266`) chứng minh **`2/5` (`40%`: `RL 4261` đạt `100.0%` cache, `RL 4262`) thành công ngay trên `retry(1)` của `XING-5`**. Cơ chế `[retry(1), next_leg]` bảo vệ tốt Prompt Cache trên `(XING-5, sk-••••••••f104)`. |
| Thấy `chat_tools_with_reasoning_unsupported` báo `"dropping reasoning_effort"` nhưng `NH_WIRE_TRACE` `upstream_req.top_keys` vẫn có `reasoning_effort` → tưởng `protocol-bridge` quên xóa key. | `openai_chat.py:191-192` chủ động clamp `wire["reasoning_effort"] = "none"` khi `"none" in caps.supported_efforts` (chỉ câu log ghi `"dropping"` dễ hiểu nhầm là `pop`). |
| Thấy `sidecar_issuer_mismatch` mức `WARNING` và lặp `12` dòng ở `nh-router-error.jsonl` trên `RL 4266` → tưởng hỏng sidecar hoặc rò rỉ vòng lặp. | Đây là **cơ chế bảo vệ chủ đích** khi failover liên-provider `XING-5 → CLI-1` trong cùng turn (`turn_13_319f56aa`); SQLite đã dedupe `6` lần gọi của các tool call thành `1` dòng `diagnostic_events`. |

---

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

- **Phán quyết:** Hệ thống định tuyến, failover, retry Cache-Safe và dịch SSE 4×4 hoạt động **đúng thiết kế** trên cả `RL 4478` lẫn `RL 4266`. Sau khi người dùng duyệt triển khai **#1, #2, #4**, toàn bộ 3 hạng mục này đã được vá và kiểm chứng trong bản **`v0.5.22` (`2026-12-02`)**:
  - **Đã sửa #1 (`D:\Code\protocol-bridge`):** Bổ sung `"reasoning_details"` và `"provider_metadata"` vào `_KNOWN_CHAT_MSG_KEYS` (`openai_chat.py`) kèm fallback trích `thinking_delta` từ `reasoning_details` (`stream_openai.py`), verify `50/50` pytest PASS cho cả `tap_mode = False` & `tap_mode = True`.
  - **Đã sửa #2 (`d:\Code\nh-router\ui`):** Thêm select `Reasoning kèm Tools (Chat API)` (`protocol_capabilities.supports_chat_tools_with_reasoning`: Mặc định / `true` / `false`) vào form Provider & Leg (`screen-providers-dialogs.ts`, `screen-providers.ts`), verify `16/16` Vitest (`screens.test.ts`) PASS & rebuild `ui/dist/` `0.5.22`.
  - **Đã sửa #4 (`d:\Code\nh-router`):** Sửa `stream_live_sse/atom.py` (`249` dòng) đo `stream_t0` tách `attempt.latency_ms` & `duration_s` của attempt cuối khỏi tổng latency qua các attempt failover trước đó, verify `12/12` (`test_L3_stream_live_sse.py`) PASS.

### Bảng đề xuất hướng xử lý / giải pháp cụ thể

| Nhóm ưu tiên | Phát hiện | Phương án đề xuất | File / Config tác động | Tác động Prompt Cache & `tap_mode` |
|---|---|---|---|---|
| **1. Khuyến nghị làm** | `CLI-1` phát `sse_unknown_delta_keys` (`['provider_metadata']` `273` lần, `['reasoning_details']` `209` lần) gây nhiễu `⚠ Wire` (`drift_count = 1..2`) | **Phương án khuyến nghị:** Khai báo `provider_metadata` (gateway telemetry bỏ qua có kiểm soát hoặc đưa vào telemetry ignore giống `stream_responses.py`) và bổ sung `reasoning_details` vào `_KNOWN_CHAT_MSG_KEYS` / xử lý chuẩn trong parser OpenAI Chat (`wire_trace.py:473` đã nhận diện `reasoning_details`), **bắt buộc kèm test cả `tap_mode = False` & `tap_mode = True`** | • [`D:\Code\protocol-bridge\src\protocol_bridge\openai_chat.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py#L57-L59)<br>• [`D:\Code\protocol-bridge\src\protocol_bridge\stream_openai.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_openai.py#L244-L250) | **Cache-Safe:** Không chạm `upstream_req` nên bảo toàn 100% KV-Cache.<br>**`tap_mode = False`:** Sạch log, giữ `anomalies = []`.<br>**`tap_mode = True`:** Cần kiểm tra passthrough không phá SDK OpenAI |
| **2. Tùy chọn tối ưu** | `CLI-1` ghi `201` lần `INFO` `chat_tools_with_reasoning_unsupported` và clamp `reasoning_effort = "none"` khi có `136` tools; **Web UI chưa có ô cấu hình `protocol_capabilities`** | Kiểm chứng `cline-pass/deepseek-v4.1-flash-1017` trên `prov-cline` có nhận `reasoning_effort` (`low`/`medium`/`high`) cùng `tools` không; nếu có, cấu hình `{"supports_chat_tools_with_reasoning": true}` qua `nhctl` hoặc bổ sung field `protocol_capabilities` (bao gồm toggle `supports_chat_tools_with_reasoning`) vào form Provider/Leg trên Web UI (`@nh/router-ui`) | • `legs.protocol_capabilities_json` (`nhctl` / REST)<br>• (Nếu mở rộng UI) `D:\Code\nh-ui\packages\...` + `d:\Code\nh-router\ui\src\...`<br>• Tham chiếu [`capabilities.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/capabilities.py#L95) & [`openai_chat.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py#L182-L194) | **Cache-Safe:** Chỉ ảnh hưởng `CLI-1`, không đụng `XING-5`.<br>**`tap_mode`:** Không đổi wire emitter |
| **3. Tùy chọn sửa bug nhỏ** | `RL 4266` Attempt 3 (`CLI-1`) ghi `request_attempts.latency_ms = 62,814.0 ms` (trùng tổng request) trong khi `CLI-1` chỉ chạy `~11.19 s` | Rà lại điểm đo `t0` của `AttemptTrace` tại vòng lặp failover (`upstream_http_executor` / `stream_live_sse`) để tách rõ `attempt.latency_ms` riêng từng attempt khỏi tổng `request_logs.latency_ms` | • `d:\Code\nh-router\app\atoms\L3_protocol_bridge\upstream_http_executor\atom.py` (cần đọc kiểm chứng trước khi sửa) | **Cache-Safe:** Chỉ sửa metadata đo thời gian log, không ảnh hưởng định tuyến hay cache |
| **4. Giữ nguyên theo thiết kế** | • `XING-5` `502 cyber_policy` chạy `retry(1)` trước `next_leg`<br>• `CLI-1` cảnh báo `sidecar_issuer_mismatch` khi failover từ `XING-5` | • **Giữ nguyên** `5xx = [retry(1), next_leg]` cho `cyber_policy` vì thực đo cứu được **`2/5` (`40%`)** ngay trên `XING-5` (`RL 4261` giữ **`100.0%`** cache).<br>• **Giữ nguyên** `sidecar_issuer_mismatch` trong [`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L557-L582) vì đây là chốt chặn bảo mật chống trộn chữ ký mã hóa liên-provider | • Không thay đổi [`error_script_classifier/atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/error_script_classifier/atom.py#L157)<br>• Không thay đổi [`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L557-L582) | Bảo vệ tối đa **Cache-Safe Priority #1** và toàn vẹn chữ ký cryptographic sidecar |

---

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

1. Có client `src_proto = "openai"` (`tap_mode = True`) đi qua `CLI-1` gặp lỗi parse/crash khi nhận `provider_metadata` hoặc `reasoning_details` từ SSE passthrough.
2. Tỷ lệ `retry(1)` thành công của `502 cyber_policy` trên `XING-5` giảm về `0%` trên mẫu lớn (`>= 10` requests liên tiếp) gây trễ `~25s` mỗi request mà không cứu được turn nào.
3. Upstream `CLI-1` trả `HTTP 400` từ chối `reasoning_effort: "none"` khi có `tools`.

---

## 8. Chưa làm / Chưa verify

- Chưa test live client `src_proto == "openai"` (`tap_mode = True`) qua `CLI-1` trên server thật (đã kiểm chứng unit/translator `tap_mode = True` & `tap_mode = False` trong `protocol-bridge`).
- Chưa test live request mới qua `prov-cline` với `supports_chat_tools_with_reasoning: true` (người dùng có thể bật trực tiếp trên form UI Provider/Leg ở bản `v0.5.22` sau khi restart daemon).
- Chưa chạy toàn bộ Vitest suite của `ui/` (`43` files) ngoài `src/__tests__/screens.test.ts` (`16/16` PASS) và `npm run build` (`tsc && vite build`).
