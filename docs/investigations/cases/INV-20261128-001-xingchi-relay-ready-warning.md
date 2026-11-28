# INV-20261128-001 — Cảnh Báo `sse_unknown_event_type` (`response.relay_ready`) Trên `XING-5` & Sụt Prompt Cache `97.6% → 42.1%`

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261128-001` (`SPEC.md` Ref: `INV-RELAY-READY-0511`) |
| **Ngày xảy ra / điều tra** | Xảy ra `2026-11-28T10:12:01.363Z` – `10:13:28.223Z` (`17:12:01–17:13:28 +07:00`) · Điều tra `2026-11-28T22:31:30+07:00` |
| **Request chính** | `req-ba4b60ca03434533bc6b72f8708fde03` (`request_logs.id = 836`, `request_attempts.id = 1589`, `diagnostic_events.id = 2684, 2685, 2686`; chuỗi copy dính badge từ UI: `TXTreq-ba4b60ca03434533bc6b72f8708fde03`) |
| **Chuỗi liên quan** | `RL 833` (`req-b1936377a1394c8fa4cd8781e571fb9b`), `RL 834` (`req-23d5b13dc1a74880b73d99d28a56b145`), `RL 835` (`req-9e0de1e87b404a5cbc947167f59fcee6`), `RL 836` (`req-ba4b60ca03434533bc6b72f8708fde03`); đối chứng `RL 830..832` & `RL 837..839` |
| **Session / Turn** | `session-c48688b5-ffa5-44f5-90fa-e3486cdebdb1` / `turn_19_4d7f4020` (`trace_id = trc-ba4b60ca03434533bc6b72f8708fde03`) |
| **Client / Route / Upstream** | `cli-dsh` (`dsh`, `TEXT_TOOL`, `53` tools) → `tpl-dsh` (`config_version = 35`) → `XING-5` (`prov-xingchi-api`, `https://api.xingchiapi.com`, `gpt-6.1-sol`, `openai_responses -> openai_responses`, `key_masked = sk-••••••••f104`, `key_fingerprint = 002c1c5aeb701543`, `ua_mode = "override"` `codex_cli_rs/0.39.0`) |
| **Mã lỗi / Cảnh báo** | `HTTP 200 OK` (`outcome = success`) · `WARNING` · `stream_drift` · `sse_unknown_event_type` (`response.relay_ready`) |
| **Phiên bản Router lúc xảy ra** | `v0.5.11` (ghi nhận tại `2026-11-28`) |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` → **`KEEP_WARNING` (Giữ nguyên cảnh báo `WARNING`, không thêm vào danh sách ignore)** |

---

## 1. Tóm tắt kết luận (Đọc 30 giây)

- **Request `req-ba4b60ca03434533bc6b72f8708fde03` (`RL 836`) thành công trọn vẹn về mặt nội dung và giao thức** (`HTTP 200 OK`, `31,914` input tokens, `13,424` cached tokens = `42.06%`, `29` output tokens, `17,676.2 ms`, `NH_WIRE_TRACE ok = true`, `anomalies = []`, `healed_frames = 0`).
- **Cảnh báo `WARNING` (`sse_unknown_event_type`) không phải lỗi của `nh-router`, nhưng cũng KHÔNG phải telemetry vô hại nên ignore.** Event `response.relay_ready` là frame nội bộ do tầng relay trung gian của `prov-xingchi-api` chèn vào **giữa luồng SSE** khi chuyển sang kênh/worker phụ, trùng khớp **100%** với giai đoạn 4 lượt liên tiếp (`RL 833..836`) bị **sụt tỷ lệ Prompt Cache từ `97.6%–98.0%` xuống còn `42.1%–49.1%`** dù giữ nguyên key `sk-••••••••f104` và `prefix_hash = 76db5e8bf8eaff4463602c179782437d`.
- Với `cli-dsh`, request có reserved tools nên `unalias_tools` được bật → `tap_mode = False`, `ResponsesStreamEmitter` đã lọc sạch `response.relay_ready` (`31` frames vào → `28` frames ra). Tuy nhiên nếu gặp client `openai_responses` không có reserved tools (`tap_mode = True`), frame `response.relay_ready` sẽ đi thẳng về client. **Quyết định: giữ nguyên cảnh báo `WARNING` làm chỉ báo chẩn đoán sụt cache do relay upstream.**

---

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
cd d:\Code\nh-router

# 1. Xem toàn bộ trace + attempts + diagnostics của request chính
C:\Python314\python.exe -m app.cli --json logs trace req-ba4b60ca03434533bc6b72f8708fde03
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-ba4b60ca03434533bc6b72f8708fde03

# 2. Đối chiếu chuỗi request cùng session_id (chỉ đọc SQLite)
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); rows = conn.execute('SELECT id, request_id, turn_id, leg_id, status_code, input_tokens, cached_tokens, ROUND(CASE WHEN input_tokens>0 THEN 100.0*cached_tokens/input_tokens ELSE 0 END, 2) AS cache_pct, output_tokens, ROUND(latency_ms, 1) AS ms, provider_request_id, warning_count, drift_count FROM request_logs WHERE session_id = ? ORDER BY id', ('session-c48688b5-ffa5-44f5-90fa-e3486cdebdb1',)).fetchall(); print(json.dumps(rows, indent=2))"

# 3. Kiểm tra tần suất toàn DB của sse_unknown_event_type theo event_type
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); rows = conn.execute('''SELECT json_extract(wire_shape_json, '$.event_type') AS ev, provider_id, leg_id, COUNT(*) AS cnt, MIN(ts_utc), MAX(ts_utc) FROM diagnostic_events WHERE event_code = 'sse_unknown_event_type' GROUP BY ev, provider_id, leg_id ORDER BY MAX(ts_utc) DESC''').fetchall(); print(json.dumps(rows, indent=2))"
```

---

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Đối chiếu chuỗi `RL 830..839` trong `session-c48688b5-ffa5-44f5-90fa-e3486cdebdb1` (`XING-5`, `sk-••••••••f104`, `prefix_hash = 76db5e8bf8eaff4463602c179782437d`)

| `id` | `turn_id` | Status | `input` (tokens) | `cached` (tokens) | Cache % | `output` | `latency` (ms) | Frames (`in → out`) | SSE lạ / Cảnh báo |
|---:|---|---:|---:|---:|---:|---:|---:|---|---|
| `830` | `turn_12_9135a9d8` | `200` | `29,054` | `28,178` | **`96.98%`** | `90` | `9,241.8` | `41 → 40` | Không (`warning_count=0`) |
| `831` | `turn_13_4cd7ebcf` | `200` | `29,528` | `28,946` | **`98.03%`** | `84` | `13,454.0` | `47 → 46` | Không (`warning_count=0`) |
| `832` | `turn_14_8c91a676` | `200` | `30,054` | `29,330` | **`97.59%`** | `622` | `21,585.5` | `60 → 53` | Không (`warning_count=0`) |
| **`833`** | `turn_16_68779d7c` | `200` | `29,429` | `12,537` | **`42.60%` ↓** | `77` | `21,052.9` | `55 → 52` | `keepalive` + **`response.relay_ready`** (`warn=1`) |
| **`834`** | `turn_17_8e77197f` | `200` | `29,869` | `14,656` | **`49.07%` ↓** | `41` | `15,759.2` | `43 → 41` | **`response.relay_ready`** (`warn=1`) |
| **`835`** | `turn_18_28b80eb3` | `200` | `31,420` | `13,250` | **`42.17%` ↓** | `40` | `19,466.5` | `42 → 39` | `keepalive` + **`response.relay_ready`** (`warn=1`) |
| **`836`** | `turn_19_4d7f4020` | `200` | `31,914` | `13,424` | **`42.06%` ↓** | `29` | `17,676.2` | `31 → 28` | `keepalive` + **`response.relay_ready`** (`warn=1`) |
| `837` | `turn_20_82c07dd5` | `200` | `34,525` | `0` | `0.00%` | `168` | `17,582.8` | `45 → 44` | Không (worker chính nạp lại cache) |
| `838` | `turn_21_1589d07c` | `200` | `35,133` | `34,962` | **`99.51%` ↑** | `29` | `20,307.2` | `29 → 28` | Không (KV-cache phục hồi hoàn toàn) |
| `839` | `turn_22_39770e9e` | `499` | `0` | `0` | `0.00%` | `0` | `12,602.2` | `14 → 14` | Client tự ngắt (`client_disconnected`) |

### 3.2. Timeline SSE chi tiết của `RL 836` (`req-ba4b60ca03434533bc6b72f8708fde03`)
- **Stage 1 (`client_req`) & Stage 2 (`upstream_req`):** `openai_responses`, `stream: true`, `tool_count: 53`, `input_item_count: 58` (`message: 21`, `function_call: 13`, `function_call_output: 13`, `reasoning: 11`), `schema_ok: true`.
- **Stage 3 (`upstream_res`, `31` frames vào):**
  1. `response.created` (`1`) → `response.in_progress` (`1`) → `response.output_item.added` (`1`) → `response.content_part.added` (`1`) → `response.output_text.delta` (`1`) → `response.output_text.done` (`1`) → `response.content_part.done` (`1`) → `response.output_item.done` (`1`) *(xong message preamble)*.
  2. **`keepalive` (`1`) → `response.relay_ready` (`1`)** *(kẹp giữa luồng ngay trước item kế tiếp; `wire_shape = {"protocol": "openai_responses", "event_type": "response.relay_ready", "payload_shape": {"sequence_number": "int", "type": "str(len=20)"}}`)*.
  3. `response.output_item.added` (`1`) → `response.function_call_arguments.delta` (`16`) → `response.function_call_arguments.done` (`1`) → `response.output_item.done` (`1`).
  4. `response.metadata` (`1`) → `response.completed` (`1`, `has_usage: true`).
- **Stage 4 (`client_res`, `28` frames ra):** Khớp hoàn toàn về nội dung và thứ tự, chỉ bỏ `keepalive`, `response.relay_ready` và `response.metadata` (`31 - 3 = 28` frames).
- **Tổng hợp `diagnostic_events` của `RL 836`:**
  - `id=2684` (`2026-11-28T10:13:27.324Z`): `WARNING` · `stream_drift` · `sse_unknown_event_type` (`response.relay_ready`).
  - `id=2685` (`2026-11-28T10:13:28.217Z`): `DEBUG` · `request_coercion` · `effort_clamped` (`'none'` → `'low'`).
  - `id=2686` (`2026-11-28T10:13:28.223Z`): `INFO` · `wire_trace` · `NH_WIRE_TRACE` (`ok = true`).
  - **Giải thích `attempts[0].warnings_count = 2` vs `request.warning_count = 1`:** Do `attempts[0].warnings_count` cộng cả `DEBUG effort_clamped` (`#2685`) và `WARNING sse_unknown_event_type` (`#2684`), còn `request_logs.warning_count` chỉ đếm bản ghi `WARNING`/`ERROR`.

### 3.3. Thống kê toàn DB đối với `sse_unknown_event_type` (đo lúc `2026-11-28T22:32+07:00`, tổng `64` bản ghi)

| `wire_shape.event_type` | Provider / Leg | Số lần | Khoảng thời gian (UTC) | Ghi chú |
|---|---|---:|---|---|
| **`response.relay_ready`** | `prov-xingchi-api` / `XING-5` | **`4`** | `2026-11-28T10:12:01Z` → `10:13:27Z` | Đúng 4 lượt `RL 833..836` bị sụt cache |
| `codex.rate_limits` | `prov-xingchi-api` / `XING-1` | `18` | `2026-11-27T02:07:31Z` → `14:35:58Z` | Trước khi vá `v0.5.8` (telemetry Codex) |
| `keepalive` | `prov-xingchi-api` / `XING-1` | `1` | `2026-11-27T05:11:55Z` | Trước khi vá `v0.5.4` |
| `response.metadata` | `prov-xingchi-api` / `XING-1`, `XING-2` | `41` | `2026-11-26T12:02:41Z` → `2026-11-27T02:19:51Z` | Trước khi vá `stream_responses.py` |

---

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. **Phát cảnh báo ở `protocol-bridge` ([`stream_responses.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py#L204-L216)):**
   - `ResponsesStreamParser._process_event` chỉ bỏ qua im lặng 6 frame telemetry đã xác minh vô hại (`response.metadata`, `keepalive`, `heartbeat`, `codex.rate_limits`, `codex.response.metadata`, `responsesapi.websocket_timing`).
   - Mọi event khác không thuộc `RESPONSES_SSE_EVENT_TYPES` (`59` events chuẩn OpenAI) đều gọi `self._warn("sse_unknown_event_type", ...)` và trả `[]`.
2. **Sự khác biệt sống còn giữa `tap_mode = False` và `tap_mode = True` ([`__init__.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/__init__.py#L371), [`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L430-L445)):**
   - Ở `create_stream_translator`: `tap_mode = (src_proto == dst_proto) and not unalias_tools`.
   - Ca `RL 836` (`cli-dsh`) có reserved tools nên `unalias_tools` khác rỗng → `tap_mode = False` → `ResponsesStreamEmitter` chỉ tái phát các `CanonicalStreamEvent` hợp lệ, vô tình lọc bỏ `response.relay_ready` (`31 → 28` frames).
   - **Nếu một client `openai_responses` khác không có tool trùng tên reserved (`tap_mode = True`)**, `BaseStreamTranslator.feed_sse_line` trả thẳng `return [clean + "\n"]`, tức là **bơm nguyên xi frame `response.relay_ready` của proxy Xingchi xuống SDK phía client**.
3. **Can thiệp vào `sequence_number` ([`wire_trace.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L384-L388)):**
   - `response.relay_ready` mang trường `"sequence_number": int` tham gia chuỗi đếm thứ tự SSE của OpenAI (`StreamWireObserver` kiểm tra tính tăng nghiêm ngặt `seq <= self._last_seq`), chứng tỏ tầng proxy của Xingchi đã viết lại/chèn frame vào luồng SSE.
4. **Lá chắn tiền-byte ([`stream_precommit_shield/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L31-L37)):**
   - `response.relay_ready` chưa nằm trong `_LIFECYCLE_EVENTS`. Trong 4 ca `RL 833..836`, nó xuất hiện **sau** `output_text.delta` (lúc `shield.committed` đã là `True`), nên không làm thay đổi hành vi shield.

---

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- **Nhận định SAI (vòng đầu khi chỉ nhìn đơn lẻ `RL 836`):**
  - Thấy `RL 836` trả `HTTP 200 OK`, `NH_WIRE_TRACE ok = true`, `client_res` đủ `28` frames, và thấy tiền lệ `v0.5.8` từng thêm `codex.rate_limits` / `responsesapi.websocket_timing` vào danh sách ignore của `stream_responses.py`, nên định **ignore luôn `response.relay_ready`**.
- **Sự thật ĐÚNG (sau khi đối chiếu chuỗi `RL 830..838`):**
  1. `response.relay_ready` **không phải** telemetry chính chủ OpenAI/Codex mà là tín hiệu relay handoff của proxy `prov-xingchi-api`.
  2. Nó xuất hiện đúng trên **4 lượt liên tiếp (`RL 833..836`) bị sụt KV-Cache từ `97.59%` xuống `42.06%–49.07%`**, và biến mất khi quay lại pool chính (`RL 838` phục hồi `99.51%`).
  3. Ignore mù quáng sẽ làm mất hoàn toàn bằng chứng giải thích vì sao Prompt Cache sụt một nửa dù `nh-router` giữ nguyên key và prefix.

---

## 6. Phán quyết & Hành động đã thực hiện

- **Phán quyết:** `UPSTREAM_PROXY_RELAY_DRIFT` → **`KEEP_WARNING`**.
- **Hành động:**
  1. **Không sửa code** `stream_responses.py` hay `stream_precommit_shield/atom.py` (giữ nguyên cảnh báo `WARNING` cho `response.relay_ready`).
  2. Lưu trữ hồ sơ `INV-20261128-001`, thiết lập hệ thống [`docs/investigations/`](file:///d:/Code/nh-router/docs/investigations/INDEX.md), quy tắc `IR-01..IR-05` trong [`AGENTS.md`](file:///d:/Code/nh-router/AGENTS.md), skill [`request-investigation`](file:///d:/Code/nh-router/skills/request-investigation/SKILL.md), và đối chiếu vào `SPEC.md` §4 (`INV-RELAY-READY-0511`).

---

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

Cần mở lại thành task sửa code (`protocol-bridge` + `nh-router`) ngay nếu gặp một trong 3 dấu hiệu sau:
1. Xuất hiện client chạy `openai_responses` với `unalias_tools` rỗng (`tap_mode = True`) bị lỗi SDK parser khi nhận frame `response.relay_ready` → lọc các frame non-spec ở nhánh `tap_passthrough` của [`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L435-L437) **nhưng vẫn giữ nguyên `DiagnosticWarning`**.
2. `response.relay_ready` xuất hiện **trước byte nội dung đầu tiên** trên `XING-*` khiến `PreCommitSseShield` xả sớm trước `response.failed` → bổ sung xử lý giữ trong `PreCommitSseShield` mà vẫn bảo toàn warning.
3. `StreamWireObserver` bắt đầu phát `NH_WIRE_ANOMALY` (`non_monotonic_sequence_number`) đi kèm `response.relay_ready`.

---

## 8. Chưa làm / Chưa verify

- Chưa test live hành vi của các coding client khác (Codex CLI / Cursor khi `unalias_tools` rỗng → `tap_mode = True`) nếu gặp `response.relay_ready` từ `prov-xingchi-api` (mới kiểm chứng tĩnh trên mã nguồn `D:\Code\protocol-bridge\src\protocol_bridge\turn_state.py` dòng `435–437`).
- Không có quyền truy cập hạ tầng server `api.xingchiapi.com`; cơ chế chuyển kênh relay được suy luận thực chứng từ vị trí timeline SSE, cặp `provider_request_id` và biến thiên `cached_tokens` trên `RL 830..838`.
