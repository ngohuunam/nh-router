# Cẩm Nang & Quy Trình Điều Tra Request, Warning & Sự Cố Live (`nh-router`)

> **Đối tượng đọc mặc định:** AI Agent chưa có ngữ cảnh phiên trước (`GLOBAL-RULES.md` §2).  
> **Cập nhật:** `2026-12-02` (Bổ sung bắt buộc đề xuất hướng xử lý / giải pháp từ `v0.5.21`)  
> **Chỉ mục tra cứu ngược:** [`d:\Code\nh-router\docs\investigations\INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md)  
> **Skill tác chiến nhanh:** [`d:\Code\nh-router\skills\request-investigation\SKILL.md`](file:///d:/Code/nh-router/skills/request-investigation/SKILL.md)

Tài liệu này quy định **bộ quy tắc bắt buộc (`IR-01`..`IR-05`)**, **quy trình 7 bước (`P1`..`P7`)**, **bản đồ truy vết liên-repo (`nh-router` + `protocol-bridge`)**, **ma trận phán quyết 5 nhánh**, và **khuôn mẫu hồ sơ lưu trữ** để mọi phiên điều tra `req-...`, cảnh báo `protocol-bridge`, sụt Prompt Cache, hoặc lỗi `4xx`/`5xx`/`499` đều có thể kiểm chứng độc lập bằng số liệu thực đo và tra ngược lại khi sửa bug về sau.

---

## 1. 5 Quy Tắc Bất Biến Khi Điều Tra (`IR-01` → `IR-05`)

| Mã | Tên Quy Tắc | Nội Dung Bắt Buộc & Lý Do Tồn Tại |
|---|---|---|
| **`IR-01`** | **Cấm Ignore Mù Quáng (`No Blind Suppression`)** | Tuyệt đối **CẤM** thêm SSE event type, warning code hoặc error pattern vào danh sách bỏ qua im lặng ([`stream_responses.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py#L209-L216), [`stream_precommit_shield/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py#L31-L37), [`log_event_codec/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/log_event_codec/atom.py#L81-L117)) chỉ vì thấy `status_code == 200` và `NH_WIRE_TRACE ok == true` trên 1 request đơn lẻ. Phải chứng minh nguồn gốc vật lý của frame/lỗi và đối chiếu trên chuỗi lân cận trước. |
| **`IR-02`** | **Bắt Buộc Đối Chiếu Chuỗi Lân Cận (`Mandatory Neighboring-Turn Correlation`)** | Luôn truy vấn tối thiểu `±5` đến `±10` requests liền kề trong cùng `session_id` và trên cùng `leg_id` để đo: biến thiên tỷ lệ Prompt Cache (`cached_tokens / input_tokens * 100%`), `prefix_hash`, `key_masked`, `provider_request_id`, `latency_ms`, `prior_session_turns`, và vị trí chèn sự kiện trong `stages.upstream_res.timeline` so với `stages.client_res.timeline`. |
| **`IR-03`** | **Kiểm Tra Đa Chế Độ Wire (`Dual-Mode Wire & Cache Impact Check`)** | Mọi bất thường trên SSE bắt buộc phải kiểm tra tác động trên **cả 2 chế độ** của `BaseStreamTranslator` ([`turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L372-L445)):<br>1. `tap_mode = False` (`src_proto != dst_proto` hoặc `unalias_tools` khác rỗng → tái phát qua `StreamEmitter`).<br>2. `tap_mode = True` (`src_proto == dst_proto` và `unalias_tools` rỗng → `feed_sse_line` chạy `return [clean + "\n"]`, bơm nguyên dòng SSE thô về thẳng Coding Client).<br>Đồng thời kiểm tra tác động lên `PreCommitSseShield` (`DEFAULT_SHIELD_MAX_FRAMES = 16`, `DEFAULT_SHIELD_MAX_BYTES = 4096`), bộ kiểm tra đơn điệu `sequence_number` của `StreamWireObserver` ([`wire_trace.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L384-L388)), và nguyên tắc **Cache-Safe Priority #1** (`d:\Code\nh-router\AGENTS.md` §0.1). |
| **`IR-04`** | **Truy Vấn Chỉ Đọc & Không Lộ Bí Mật (`Read-Only & Zero-Secret`)** | Khi truy vấn trực tiếp SQLite `d:\Code\nh-router\data\nh_router.db`, bắt buộc mở qua URI Read-Only `sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)` hoặc dùng `C:\Python314\python.exe -m app.cli --json logs ...`. **CẤM** chạy `INSERT`/`UPDATE`/`DELETE` lên DB live khi điều tra; **CẤM** giải mã `secret_ciphertext` / `oauth_refresh_ciphertext`; chỉ ghi `key_masked` và `key_fingerprint` vào hồ sơ. |
| **`IR-05`** | **Tra Ngược Trước, Lưu Hồ Sơ Sau (`Trace-First, Archive-Always`)** | Đầu phiên bắt buộc quét [`INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md) và [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) xem đã có tiền lệ chưa; cuối phiên điều tra có kết luận/phát hiện mới bắt buộc tạo hồ sơ tại `d:\Code\nh-router\docs\investigations\cases\INV-YYYYMMDD-NNN-<slug>.md` và cập nhật [`INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md). |

---

## 2. Quy Trình Điều Tra 7 Bước (`P1` → `P7`)

### `P1`. Khử Nhiễu Định Danh & Tra Ngược Tiền Lệ
- **Bẫy copy từ Web UI:** Trên bảng Logs của Web UI, badge loại request (`TXT`, `VIS`, `IMG`, `VID`) hiển thị liền kề phía trước `request_id`. Khi người dùng bôi đen copy cả hàng, chuỗi thường bị dính tiền tố thành `TXTreq-ba4b60ca03434533bc6b72f8708fde03`. Luôn tách lấy đúng phần `req-[0-9a-f]{32}` (hoặc `trc-...`, `session-...`, `RL <id>`).
- **Quét tiền lệ trước khi phân tích lại từ đầu:**

```powershell
Select-String -Path "d:\Code\nh-router\docs\investigations\**\*.md","d:\Code\nh-router\SPEC.md" -Pattern "<req_id_hoac_event_code>"
```

### `P2`. Thu Thập Hồ Sơ Đơn Điểm (`nhctl` + JSONL Runtime)
Chạy các lệnh sau từ `d:\Code\nh-router` (thời gian đo thực tế ngày `2026-11-28`: `< 8s` cho cả cặp `trace` + `diagnostics`):

```powershell
cd d:\Code\nh-router
C:\Python314\python.exe -m app.cli --json logs trace <req-id>
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id <req-id>
Select-String -Path "d:\Code\nh-router\data\logs\nh-router*.jsonl" -Pattern "<req-id>"
```

**3 bẫy đọc số bắt buộc phải kiểm tra (đã xác minh trong mã nguồn):**
1. **`request_attempts.warnings_count` ≠ `request_logs.warning_count`:** `request_attempts.warnings_count` đếm tổng số warning trong `attempt.warnings` từ `protocol-bridge` (bao gồm cả các mã `REQUEST_COERCION_CODES` mức `DEBUG` như `effort_clamped`), còn `request_logs.warning_count` chỉ đếm các bản ghi `diagnostic_events` có `severity IN ('WARNING', 'ERROR')` ([`log_event_codec/atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/log_event_codec/atom.py#L18-L24), [`L91-L98`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/log_event_codec/atom.py#L91-L98)).
2. **`input_tokens` đã bao gồm `cached_tokens` (`RC12`):** Theo [`billing_and_cost/atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/billing_and_cost/atom.py), `total_tokens = input_tokens + output_tokens`. Tỷ lệ cache hit tính bằng `cached_tokens / input_tokens * 100%` (khi `input_tokens > 0`).
3. **`NH_WIRE_TRACE ok = true` không đồng nghĩa `drift_count = 0`:** `wire_trace_recorder` chỉ kiểm tra tính hợp lệ cấu trúc 4 chặng (`anomalies == []` và `healed_frames == 0`). Nếu parser gặp frame lạ không nằm trong spec (như `sse_unknown_event_type`) và bỏ qua an toàn, `NH_WIRE_TRACE` vẫn báo `ok: true` trong khi `diagnostic_events` ghi thêm 1 dòng `WARNING / stream_drift`.

### `P3`. Đối Chiếu Chuỗi Lân Cận & Tần Suất Toàn DB (SQLite Read-Only)
Thay `<session_id>`, `<leg_id>`, `<event_code>` bằng giá trị lấy từ `P2`:

```powershell
cd d:\Code\nh-router
# (A) Chuỗi request cùng session_id (đối chiếu Cache %, latency, provider_request_id, warning_count)
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); conn.row_factory = sqlite3.Row; rows = conn.execute('SELECT id, request_id, turn_id, leg_id, model_id, status_code, outcome_category, input_tokens, cached_tokens, ROUND(CASE WHEN input_tokens>0 THEN 100.0*cached_tokens/input_tokens ELSE 0 END, 2) AS cache_pct, output_tokens, ROUND(latency_ms, 1) AS latency_ms, key_masked, prefix_hash, provider_request_id, warning_count, drift_count, prior_session_turns FROM request_logs WHERE session_id = ? ORDER BY id', ('<session_id>',)).fetchall(); print(json.dumps([dict(r) for r in rows], indent=2, ensure_ascii=False))"

# (B) Thống kê tần suất của sse_unknown_event_type hoặc event_code theo provider + leg
C:\Python314\python.exe -c "import sqlite3, json; from app.config import get_settings; conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True); rows = conn.execute('''SELECT event_code, json_extract(wire_shape_json, '$.event_type') AS ev, provider_id, leg_id, COUNT(*) AS cnt, MIN(ts_utc) AS first_seen, MAX(ts_utc) AS last_seen FROM diagnostic_events WHERE event_code = ? GROUP BY event_code, ev, provider_id, leg_id ORDER BY last_seen DESC''', ('<event_code>',)).fetchall(); print(json.dumps(rows, indent=2, ensure_ascii=False))"
```

### `P4`. Truy Vết Mã Nguồn Liên-Repo (`nh-router` + `protocol-bridge`)

| `source` / Triệu chứng trong log | File nguồn sự thật (Đường dẫn tuyệt đối) | Điểm cần kiểm tra |
|---|---|---|
| `protocol_bridge.stream_responses` | [`D:\Code\protocol-bridge\src\protocol_bridge\stream_responses.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_responses.py) | `RESPONSES_SSE_EVENT_TYPES` (`59` events), `_process_event()` danh sách telemetry bỏ qua & `_warn()` |
| `protocol_bridge.openai_responses` | [`D:\Code\protocol-bridge\src\protocol_bridge\openai_responses.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/openai_responses.py) | `request_to_ir`, `ir_to_request`, `reasoning.effort` clamping, `_KNOWN_RESP_ITEMS` |
| `protocol_bridge.turn_state` / `__init__` | [`D:\Code\protocol-bridge\src\protocol_bridge\turn_state.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py), [`__init__.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/__init__.py#L371) | `create_stream_translator()` (`tap_mode`), `BaseStreamTranslator.feed_sse_line()`, `finalize()` Commit-on-Success |
| `protocol_bridge.wire_trace` | [`D:\Code\protocol-bridge\src\protocol_bridge\wire_trace.py`](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py) | `StreamWireObserver._observe_responses()` kiểm tra `sequence_number` & vòng đời `output_index` |
| `stream_precommit_shield` / `stream_post_byte_outcome` | [`d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_precommit_shield\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py), [`stream_post_byte_outcome\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py) | `_LIFECYCLE_EVENTS`, `PreCommitSseShield` (`16` frames / `4096` B) + telemetry `NH_STREAM_PRECOMMIT_COMMITTED` (`commit_reason`), `finalize_post_byte_stream_outcome()` |
| `stream_live_sse` / `stream_sse_consumer` | [`d:\Code\nh-router\app\atoms\L3_protocol_bridge\stream_live_sse\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_live_sse/atom.py), [`stream_sse_consumer\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/stream_sse_consumer/atom.py) | `iter_live_sse_stream`, `ContextVar` isolation (`own_ctx`), `ShieldedLogFlusher` |
| `bridge_diagnostics` / `log_event_codec` | [`bridge_diagnostics\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/bridge_diagnostics/atom.py), [`log_event_codec\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/log_event_codec/atom.py) | `classify_bridge_code()`, `bridge_warning_dedupe_key()` 4-tuple |
| `wire_trace_recorder` | [`d:\Code\nh-router\app\atoms\L3_protocol_bridge\wire_trace_recorder\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py) | `classify_error_stage()`, `build_wire_trace_payload()` 4 chặng |
| `stream_health_guard` / `turn_limit_policy` / `routing_candidate_picker` | [`stream_health_guard\atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/stream_health_guard/atom.py), [`turn_limit_policy\atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/turn_limit_policy/atom.py), [`routing_candidate_picker\atom.py`](file:///d:/Code/nh-router/app/atoms/L2_domain/routing_candidate_picker/atom.py) | Burst cooldown (`3` lỗi / `900s`), ngưỡng lượt 3 cấp, thứ tự ứng viên |
| `inbound_history_turns` / `turn_session_tracker` | [`inbound_history_turns\atom.py`](file:///d:/Code/nh-router/app/atoms/L3_protocol_bridge/inbound_history_turns/atom.py), [`turn_session_tracker\atom.py`](file:///d:/Code/nh-router/app/atoms/L1_persistence/turn_session_tracker/atom.py) | Đếm lượt phiên tiếp tục giữa chừng (`ext_hwm`, `prior_session_turns`) |
| `http_proxy_path_adapter` / `http_spa_static` | [`http_proxy_path_adapter\atom.py`](file:///d:/Code/nh-router/app/atoms/L4b_http/http_proxy_path_adapter/atom.py), [`app/main.py`](file:///d:/Code/nh-router/app/main.py) | Chuẩn hóa đường dẫn proxy & ghi `NH_HTTP_METHOD_NOT_ALLOWED` |

**Ranh giới quan sát translator (cập nhật 2026-12-07):** `stages.upstream_res` / `stages.client_res` và `tr.wire_trace_summary()` phản ánh đầu vào/đầu ra tại translator, không phải receipt bytes đã tới socket/client. Live parse/observe trước khi giữ hoặc thay terminal bằng `format_terminal_sse_error`; terminal tap vì vậy không còn byte-exact dù success frames vẫn giữ bytes. Buffered còn có thể bỏ toàn bộ output của attempt lỗi trước khi client nhận gì. Đối chiếu thêm shield commit (`NH_STREAM_PRECOMMIT_COMMITTED`), capture downstream và receipt SDK thực tế; không lấy `client_res`/HTTP 200/`ok=true` làm bằng chứng terminal đã được giao hay client sẽ retry. Khi chứng minh tap/replay, capture `_tap_passthrough` và alias map thực tế; tên fixture hoặc tool thường có alias map rỗng không chứng minh replay. Xem [hợp đồng recovery và giới hạn nghiệm thu](../backend/STREAM-RECOVERY.md).

### `P5`. Ma Trận Phán Quyết 5 Nhánh (`Decision Rubric`)

| Nhánh Phán Quyết | Dấu Hiệu Thực Đo Định Lượng | Tiền Lệ Đã Gặp | Hành Động Bắt Buộc |
|---|---|---|---|
| **`ROUTER_OR_BRIDGE_BUG`** | Lỗi phát sinh tại code dịch/ghi log/routing của `nh-router` hoặc `protocol-bridge` (sai dedupe, mất `trace_id`, làm rơi field chuẩn, chặn sai HTTP status). | `STREAM-CLOSE-057`, `SKIP-PAUSED-056`, `ADAPTIVE-PROXY-PATH-059`, `SESSION-RESUME-TURN-SYNC-0510` | Thiết kế bản vá tuân thủ `B1–B10` & Cache-Safe Priority #1, viết test hồi quy, nâng SemVer theo `AGENTS.md` §0. |
| **`BENIGN_VENDOR_SPEC_TELEMETRY`** | Frame telemetry chính chủ vendor phát đều đặn (ví dụ `codex.rate_limits`, `codex.response.metadata`, `responsesapi.websocket_timing`, `response.metadata`, `keepalive`), **không** tương quan với sụt KV-cache hay hỏng dữ liệu. | `SSE-TELEMETRY-DEDUPE-058` (`req-20e23b1259904607976311dc6efaaa9a`) | Cho phép bỏ qua im lặng ở `stream_responses.py` & giữ nguyên danh sách 59 events chuẩn. |
| **`UPSTREAM_PROXY_RELAY_DRIFT`** | Frame tự chế của proxy trung gian bên thứ 3 (như `response.relay_ready`), mang `sequence_number` hoặc nằm kẹp giữa stream, tương quan trực tiếp với **sụt Prompt Cache / chuyển pool phụ** hoặc có thể lọt xuống client khi `tap_mode = True`. | **`INV-20261128-001`** (`req-ba4b60ca03434533bc6b72f8708fde03`, `97.6% → 42.1%`) | **KHÔNG IGNORE MÙ QUÁNG (`KEEP_WARNING`)**. Giữ `WARNING` để giám sát chất lượng relay; chỉ bổ sung lọc ở `tap_passthrough` (vẫn giữ warning) nếu gặp client `tap_mode = True` bị lỗi. |
| **`UPSTREAM_CAPACITY_OR_POLICY_LIMIT`** | Upstream trả `400`/`403`/`429`/`5xx` hoặc `response.failed` với lý do chính sách/hạn mức/relay pool (chú ý `stream_health_guard` & `turn_limit_policy`). | `STREAM-053`, `STREAM-054`, `V048-403` | Điều chỉnh rule error-script / UA / turn-limit / shield theo `AGENTS.md` §0.1; không xoay key sớm sau 1 lỗi đơn lẻ. |
| **`CLIENT_INBOUND_ISSUE`** | Request vào thiếu/sai schema, URL thiếu `/v1` hoặc client tự ngắt (`499 client_disconnected` sau vài giây). | `RL 839` (`499` sau `12.6s`), `405` trước `v0.5.9` | Xác nhận `error_stage.source == "client_disconnect"` / `"client_inbound"`; đối chiếu xem có rò rỉ resource hay không. |

### `P6`. Đề Xuất Hướng Xử Lý, Ghi Hồ Sơ Lưu Trữ & Cập Nhật Chỉ Mục
1. Cấp mã định danh tăng dần trong ngày: `INV-YYYYMMDD-NNN` (ví dụ `INV-20261128-001`).
2. **Bắt buộc đề xuất hướng xử lý / giải pháp cụ thể** ngay sau khi chốt phán quyết (trong cả Mục `## 6` của hồ sơ `INV-*` lẫn câu trả lời cuối cho người dùng), gồm đủ 3 phần:
   - Phân nhóm rõ: **Khuyến nghị làm ngay** / **Tùy chọn tối ưu** / **Giữ nguyên theo thiết kế (kèm lý do)**.
   - Chỉ rõ file mã nguồn hoặc cấu hình (`nhctl` / `protocol_capabilities` / `protocol-bridge`) cần chạm tới.
   - Đánh giá tác động lên Prompt Cache (`AGENTS.md` §0.1) & cả `tap_mode = False/True` (`IR-03`), nêu rõ **phương án khuyến nghị** để người dùng duyệt triển khai ngay.
3. Tạo file `d:\Code\nh-router\docs\investigations\cases\INV-YYYYMMDD-NNN-<slug>.md` theo **đúng Khuôn Mẫu 9 Mục ở Mục 3** dưới đây.
4. Đăng ký dòng mới vào Bảng 1 và cập nhật Bảng 2 của [`d:\Code\nh-router\docs\investigations\INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md).
5. Nếu có phát hiện bug mới hoặc kết luận cần lưu vết cấp kiến trúc, thêm dòng đối chiếu vào `SPEC.md` §4 (và `CHANGELOG.md`).

### `P7`. Kiểm Chứng & Tự Kiểm
Chạy 1 lệnh sau để xác nhận toàn bộ chỉ mục, hồ sơ, rule và spec đều đồng bộ:

```powershell
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py
```

---

## 3. Khuôn Mẫu Bắt Buộc Cho Mọi File Hồ Sơ (`cases/INV-YYYYMMDD-NNN-<slug>.md`)

Mọi hồ sơ trong `docs/investigations/cases/` **bắt buộc** giữ đủ 9 phần sau (cấm bỏ sót mục `5`, `7`, `8`):

```markdown
# INV-YYYYMMDD-NNN — <Tiêu đề ngắn gọn, nêu rõ triệu chứng & kết luận>

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-YYYYMMDD-NNN` |
| **Ngày xảy ra / điều tra** | `YYYY-MM-DD HH:MM:SSZ` (`+07:00`) |
| **Request chính** | `req-...` (`request_logs.id = ...`, `request_attempts.id = ...`, `diagnostic_events.id = ...`) |
| **Chuỗi liên quan** | `RL ...` |
| **Session / Turn** | `session-...` / `turn_...` |
| **Client / Template / Leg / Provider** | `cli-...` / `tpl-...` / `<LEG-ID>` (`<provider_id>`, `<model_id>`) |
| **Mã lỗi / Cảnh báo** | `<HTTP status>` · `<severity>` · `<category>` · `<event_code>` |
| **Phiên bản Router lúc xảy ra** | `vX.Y.Z` |
| **Phán quyết** | `<ROUTER_OR_BRIDGE_BUG | BENIGN_VENDOR_SPEC_TELEMETRY | UPSTREAM_PROXY_RELAY_DRIFT | UPSTREAM_CAPACITY_OR_POLICY_LIMIT | CLIENT_INBOUND_ISSUE>` (`<action>`) |

## 1. Tóm tắt kết luận (Đọc 30 giây)
## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)
## 3. Số liệu thực đo & Diễn biến chuỗi lân cận
## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế
## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)
## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện
<!-- Bắt buộc phân nhóm: Khuyến nghị làm ngay / Tùy chọn tối ưu / Giữ nguyên theo thiết kế; ghi rõ file/config tác động, đánh giá Cache-Safe & tap_mode = False/True, và phương án khuyến nghị -->
## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)
## 8. Chưa làm / Chưa verify
```

---

## 4. Điều Kiện Dừng & Phần Chưa Làm / Chưa Verify Của Quy Trình Này

- **Điều kiện dừng phiên điều tra (phải báo người dùng trước khi làm tiếp):**
  1. SQLite trả `database disk image is malformed` hoặc không mở được ở chế độ `?mode=ro`.
  2. Để kiểm chứng giả thuyết cần gửi request live tốn hạn mức/chi phí thật tới nhà cung cấp bên ngoài.
  3. Phát hiện dấu hiệu lộ secret chưa được redaction trong `diagnostic_events` / `nh-router*.jsonl` (cần báo xoay key ngay).
- **Chưa làm / Chưa verify:**
  - Hiện chưa có lệnh CLI gộp `nhctl logs investigate <req_id>` (chức năng đang được thực hiện qua tổ hợp `nhctl --json logs trace` + `nhctl --json logs diagnostics` + truy vấn SQLite `?mode=ro` đã kiểm chứng chạy trong `< 8s` ngày `2026-11-28`).
