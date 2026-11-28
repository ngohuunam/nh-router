# TURN-LIMIT-SPEC.md — Đặc tả Giới Hạn Lượt 3 Cấp (`turn`/`session`), Đồng Bộ Lượt Phiên Tiếp Tục & `error_script["turn_limit"]` (`v0.5.10`)

> **Tài liệu dành cho AI Agent & Kỹ sư vận hành `d:\Code\nh-router`.**  
> **Cập nhật:** `2026-11-28` · **Trạng thái:** `APPROVED / IMPLEMENTED` (`v0.4.8` + `v0.5.1` Telemetry/Sessions + `v0.5.10` Mid-Session Resume Turn Sync) · **Atoms chính:** `#101 L1_persistence/turn_usage_tracker`, `#106 L1_persistence/turn_session_tracker`, `#102 L2_domain/turn_limit_policy`, `#107 L2_domain/turn_limit_validator`, `#104 L1_persistence/repo_catalog_policy`, `#120 L1_persistence/repo_logs_limit_index`, `#121 L1_persistence/repo_logs_limit_usage`, `#122 L1_persistence/repo_logs_sessions`, `#128 L3_protocol_bridge/inbound_history_turns`.

---

## 1. Hợp đồng Kiến trúc & Ngữ nghĩa Cốt lõi

- **2 Phạm vi đếm (`turn_limit_scope` — `v0.4.8`):**
  - `"turn"` (mặc định, `max_requests_per_turn`): mỗi lần gọi hoàn tất mã HTTP `2xx` trong cùng `(session_id, turn_id)` cộng `+1` cho cả `Provider`, `Leg`, và `Credential` (bỏ qua khi `turn_source == "fallback"` hoặc thiếu `session_id`/`turn_id`).
  - `"session"` (`session_turn_limit_exceeded`): đếm theo toàn bộ `session_id` (vd: ngưỡng 105 lượt/phiên của Xingchi) qua `L1_persistence/turn_session_tracker` — **hoạt động kể cả khi `turn_source == "fallback"`** miễn là có `session_id` hợp lệ.
- **Công thức cặp ngưỡng (`max_requests_per_turn`, `allow_requests_per_turn`):**
  - Ràng buộc bất biến tại mọi API / CLI / Draft: `1 <= allow_requests_per_turn <= max_requests_per_turn`.
  - Khi người dùng chỉ truyền `max_requests_per_turn = M` (`M >= 1`) và bỏ trống `allow_requests_per_turn`: mặc định an toàn là `allow = max(1, M - 2)` (ví dụ `M=20 -> allow=18`, chừa `2` lượt đệm cho tool/substep cuối trước khi chạm trần upstream; `M=2 -> allow=1`, `M=1 -> allow=1`).
  - Khi patch `max_requests_per_turn = None` (hoặc CLI `--max-requests-per-turn null`): tự động xóa `allow_requests_per_turn = None` về trạng thái không giới hạn (và chặn giữ `error_script["turn_limit"]` ở chế độ `stop`/`return_400` nếu leg không còn ngưỡng hiệu lực nào ở 3 cấp).

---

## 2. Cấu trúc DB & RAM Counter

- **Cột trong SQLite (`app/atoms/L1_persistence/schema_statements/atom.py` + `schema_chain_ddl/atom.py`):**
  - `providers`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`, `turn_limit_error_patterns_json TEXT NOT NULL DEFAULT '[]'`, `turn_limit_scope TEXT NOT NULL DEFAULT 'turn'`.
  - `legs`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`, `turn_limit_scope TEXT NOT NULL DEFAULT 'turn'`.
  - `leg_credentials`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`, `turn_limit_scope TEXT NOT NULL DEFAULT 'turn'`.
  - `templates.stop_on_turn_limit`: giữ lại cột trong SQLite để tương thích ngược dữ liệu cũ (không còn toggle cấp dây trên UI từ `v0.4.8`; hành vi dừng HTTP `400` chuyển sang `error_script["turn_limit"]` theo từng leg).
  - Hệ thống có `20` bảng SQLite (gồm `template_items` cho hook & sub-chain); dùng `idx_logs_turn` cho `"turn"` và tra cứu `session_id` với `status_code BETWEEN 200 AND 299` cho `"session"`.
- **Bộ đếm RAM + SQLite Lazy Hydration (`turn_usage_tracker` + `turn_session_tracker`):**
  - `TurnUsageStore(max_entries=4096, ttl_sec=7200.0)` khóa `RLock`, giữ đếm riêng cho phạm vi `(db_key, session_id, turn_id)` và `(db_key, session_id)` cho `provider_counts`, `leg_counts`, `cred_counts`, `fp_counts`, cùng 3 tập reactive `exhausted_providers`, `exhausted_legs`, `exhausted_creds`.
  - Khi cache miss (vd vừa restart daemon `nhctl serve`), `_hydrate_bucket` đọc `request_logs` trong `read_transaction` (`Tx: none`) để khôi phục ngay số lượt `2xx` đã dùng.

### 2.1. Đồng Bộ Lượt Tiền Sử Cho Phiên Tiếp Tục Giữa Chừng (`v0.5.10`, `SESSION-RESUME-TURN-SYNC-0510`)
- **Bài toán thực tế:** Khi người dùng tiếp tục một phiên vốn bắt đầu ngoài `nh-router` (vd trực tiếp trên Xingchi rồi chuyển proxy giữa phiên), `request_logs` có `0` dòng `2xx` nên bộ đếm phiên bắt đầu từ `0`, trong khi upstream stateless (như `prov-xingchi-api` ngưỡng `105` lượt) đếm trực tiếp số lượt mô hình trong payload lịch sử và chặn ngay HTTP `400 session_turn_limit_exceeded`.
- **Atom mới `#128 L3_protocol_bridge/inbound_history_turns` (`d:\Code\nh-router\app\atoms\L3_protocol_bridge\inbound_history_turns\atom.py`):**
  - Hàm thuần `count_history_model_turns(src_proto: str, payload: Mapping[str, Any] | None) -> int` quét `O(N)` chỉ đọc trên `original_payload` đã đóng băng (`_ReadOnlyDict`/`_ReadOnlyList`, zero-copy, zero `deepcopy`, bảo toàn tuyệt đối `RC03` & Prompt Cache Priority #1):
    - `openai` (`messages`): đếm `role == "assistant"`; bỏ qua phần tử cuối nếu là bare prefill (không có `tool_calls` và không có `function_call`).
    - `anthropic` (`messages`): đếm `role == "assistant"`; bỏ qua phần tử cuối nếu là bare prefill (không có block `type == "tool_use"`).
    - `gemini_v1beta` (`contents`): đếm `role == "model"`; bỏ qua phần tử cuối nếu là bare prefill (không có part `functionCall`/`function_call`).
    - `openai_responses` (`input`): `str`/rỗng/`None` → `0`; với `list`, đếm số cụm liên tiếp (contiguous runs) các mục phía trợ lý (`message` có `role == "assistant"` kể cả thiếu `type`, `reasoning`, `function_call`, và các mục `*_call`/`mcp_approval_request`) ngăn bởi ranh giới không phải trợ lý (`user`/`system`/`developer`, `function_call_output`, `compaction`, `configuration_update`, `additional_tools`, `*_output`, `*_response`); bỏ qua cụm cuối nếu chỉ gồm duy nhất 1 `message` `role == "assistant"` (bare prefill). Các trường stateful (`previous_response_id`, `conversation`, `item_reference`, `store=True`, `background=True`) đã bị chặn từ trước bởi `RC06`.
    - Payload rỗng, chỉ có `system`/`developer`, media (`/v1/images|videos/generations`) hoặc giao thức lạ → `0`.
- **Công thức bù đơn điệu `ext_hwm` (`L1_persistence/turn_session_tracker` + `turn_usage_tracker`):**
  - Mỗi bucket phiên lưu tổng lượt `2xx` đã đi qua router (`tot`) và mức bù ngoại biên đơn điệu:
    `ext_hwm = max(prev_po, max(0, history_turns - tot))`
  - Với mọi thực thể dùng `scope == "session"`, `effective_used = entity_2xx + ext_hwm`; `scope == "turn"` **không bị ảnh hưởng** (`session_prior_turns` không cộng vào `scope == "turn"`).
  - **Bất biến quan trọng:**
    - Không đếm trùng lượt `2xx` của router: vào giữa phiên `tot=0, H=80 → ext_hwm=80, used=80`; sau 1 lần `200 OK` trên router `tot=1, H=81 → ext_hwm=max(80, 81-1)=80, used=1+80=81`.
    - An toàn khi failover phiên sinh ra trong router: `tot == H → ext_hwm == 0`, nên khi Provider A chạm trần và failover sang Provider B (`scope="session"`), Provider B thấy `used(B) = 0 + 0 = 0` và không bị chặn nhầm.
- **Lưu trữ DB, Restart Hydration & Telemetry `limit_usage`:**
  - Cột `request_logs.prior_session_turns INTEGER NOT NULL DEFAULT 0` (`L1_persistence/schema_statements`, `_GREENFIELD_COLUMN_MIGRATIONS` 33 mục, `L1_persistence/repo_logs_write._ZERO_INT_COLS`, truyền từ `L3/stream_and_response_bridge` → `stream_live_sse` / `stream_log_flusher`).
  - `TurnSessionStore` hydrate với `hydrate_usage_bucket(..., with_prior=True)` trên điều kiện `status_code BETWEEN 200 AND 299 OR prior_session_turns > 0`: luôn lấy `max(po, prior_session_turns)` kể cả dòng bị chặn `400` ở request đầu tiên (`0` dòng `2xx`), nhưng chỉ cộng `tot` và bộ đếm thực thể trên `200..299`.
  - `L1_persistence/repo_logs_limit_index` (`prior_at`) & `repo_logs_limit_usage` cộng chuỗi prefix-max `prior_session_turns` vào `used` khi `scope == "session"` trên toàn bộ Requests / Turns / Sessions / Dashboard (vd `81/105`, hoặc `105/105` `exceeded=True` khi chặn ngay ở request đầu) mà giữ nguyên `request_count`, `ok_request_count` và `cost_vnd`.
- **Ranh giới thiết kế với `/compact` (giới hạn đã biết):**
  - `ext_hwm` là **đơn điệu không giảm** trong cùng `session_id` (bảo vệ an toàn trước các nhánh phụ ngắn / retry lịch sử hoặc provider đếm phía server và bảo toàn số đếm sau restart). Nếu client chạy `/compact` làm lịch sử co lại (vd `99 → 20` lượt) mà vẫn giữ nguyên `prompt_cache_key` (`session_id`), `ext_hwm` sẽ **không** tự hạ xuống cho tới khi mở phiên mới (`/new`, đổi `session_id`) hoặc hết `ttl_sec = 7200s` (RAM) — dù các provider stateless như Xingchi có thể đã cho phép tiếp tục sau `/compact`.
- **Lệnh kiểm thử nhanh (`v0.5.10`):**
  ```powershell
  cd d:\Code\nh-router
  C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_inbound_history_turns.py tests/atoms/test_L3_inbound_adapter.py tests/atoms/test_L1_turn_session_tracker.py tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_L1_repo_logs_limit_usage.py tests/integration/test_turn_limit_e2e.py
  ```

---

## 3. Cổng AND 3 Cấp & Xoay Vòng Khi Lỗi Thực Tế (Reactive)

1. **Thứ tự đánh giá Proactive (`d:\Code\nh-router\app\atoms\L2_domain\turn_limit_policy\atom.py` + `capability_and_gate` + `routing_overlay_view`):**
   - **Cấp 1 — Provider:** Nếu Provider nằm trong `exhausted_providers` hoặc `provider_used >= provider.allow_requests_per_turn` → khóa toàn bộ Leg thuộc Provider đó trong prompt hiện tại (tránh tràn khi xoay nhiều API key hoặc nhiều leg dùng chung tài khoản Provider).
   - **Cấp 2 — Leg:** Nếu Leg nằm trong `exhausted_legs` hoặc `leg_used >= leg.allow_requests_per_turn` → khóa Leg hiện tại và chuyển Leg tiếp theo trong Template.
   - **Cấp 3 — Credential (`Key`/`OAuth`):** Nếu Credential nằm trong `exhausted_creds` hoặc `cred_used(cred_id, leg_id, key_fingerprint) >= cred.allow_requests_per_turn` → bỏ qua Key đó trong `iter_usable_credentials` / `has_usable_credential`; nếu mọi key đều hết lượt mà vẫn active theo ngày, trả lý do `"Hết lượt prompt trên mọi key khả dụng"`.
2. **Xử lý Reactive (`L2/error_script_classifier` + `error_script_engine` + `L3/upstream_attempt_io` + `upstream_http_executor`):**
   - Kiểm tra trên `status_code in (None, 0, 400, 403, 429)` qua `DEFAULT_TURN_LIMIT_MARKERS` (`"max turns"`, `"turn_limit"`, `"maximum number of turns"`, ...) kết hợp danh sách `provider.turn_limit_error_patterns` (hỗ trợ cả substring không phân biệt hoa thường lẫn regex tiền tố `re:...`).
   - Phân loại thành `FailureClassification("turn_limit", "turn_limit_reached", ..., force_next_leg=..., reason="prompt turn limit reached upstream")`, lưu `error_class="turn_limit"` ở `request_logs` / `request_attempts` và `error_code="turn_limit_reached"` ở `request_attempts`.
   - **KHÔNG BAO GIỜ phạt cooldown toàn cục / đánh `dead` key trong SQLite (`KeyMutation == ()`)**; chỉ gọi `mark_turn_exhausted` trong RAM cho đúng `(session_id, turn_id)` theo thứ tự ưu tiên phạm vi `resolve_reactive_exhaust_scope(provider, leg, cred)`:
     1. Nếu `provider.allow_requests_per_turn is not None` → `("provider", provider_id)` (`force_next_leg=True`, bỏ qua cả leg anh em cùng Provider trong `_run_route`).
     2. Else nếu `leg.allow_requests_per_turn is not None` và `cred.allow_requests_per_turn is None` → `("leg", leg_id)` (`force_next_leg=True`).
     3. Else → `("credential", cred_id)` (thử `next_key`, hết key chuyển `next_leg`).
   - **Ghi log đầy đủ (`v0.4.1`):**
     - `NH_TURN_LIMIT_REACTIVE` (`WARNING`, `routing_gate`) vào cả `diagnostic_events` lẫn JSONL `nh-router.jsonl` / `nh-router-error.jsonl`.
     - `NH_TURN_LIMIT_BLOCKED` (`WARNING`, `routing_gate`, `phase="proactive"` ở `routing_candidate_picker` hoặc `phase="failover"` ở `upstream_attempt_io`) vào cả `diagnostic_events` lẫn JSONL.
     - `NH_TURN_LIMIT_CRED_SKIPPED` (`INFO`, `routing_gate`) khi bỏ qua key hết lượt mà leg vẫn còn key khác, vào cả `diagnostic_events` lẫn `nh-router.jsonl`.
     - Wire Trace `error_stage`: tách riêng `"upstream_turn_limit"` (`"Hết lượt prompt (upstream)"`) và `"routing_turn_limit"` (`"Hết lượt prompt (Gate)"`).
3. **Chính Sách Khi Chạm Trần Theo Từng Leg (`error_script["turn_limit"]` — `v0.4.8`):**
   - **Mặc định (`next_leg`):** Khi leg/provider hết lượt (proactive hoặc reactive sau khi hết sibling key), nhảy sang leg tiếp theo trong dây và đánh dấu bỏ qua leg/provider/key đó trong RAM tới khi bộ đếm đặt lại.
   - **Bật dừng HTTP `400` (`stop` / `return_400` trên bảng `error_script` của leg):** Chạm giới hạn lượt ở leg đó → **DỪNG NGAY và trả HTTP `400`** (`outcome_category="client_4xx"`, `error_class="turn_limit"`, `error.code="session_turn_limit_exceeded"` ở scope `"session"` hoặc `"turn_limit_exceeded"`) kèm thông điệp hướng dẫn `/compress` hoặc `/new`, đồng thời giữ đánh dấu hết lượt trong RAM để các request tiếp theo trả `400` ở `0 ms` mà không gọi upstream lại.
   - **Ràng buộc active-ceiling (`L2/turn_limit_validator` + `L1/repo_catalog_policy` + `<nh-error-script-dialog>`):** Chỉ cho phép cấu hình `turn_limit -> stop/return_400` nếu bản thân leg, provider của leg, hoặc ít nhất 1 credential thuộc leg đó đang đặt `max_requests_per_turn > 0`; nếu không, UI khóa trường cấu hình và API/CLI trả lỗi validation. (Cột `templates.stop_on_turn_limit` `v0.4.7` vẫn tồn tại trong DB để tương thích ngược nhưng đã gỡ khỏi Studio Inspector.)

---

## 4. Lệnh CLI & HTTP Copy-Paste

```powershell
cd d:\Code\nh-router

# Cấu hình giới hạn & phạm vi (turn / session) ở 3 cấp qua CLI Agent-First
C:\Python314\python.exe -m app.cli provider update <provider_id> --max-requests-per-turn 20 --turn-limit-scope session --turn-limit-patterns-json '["custom cap","re:turn=\\d+/\\d+"]' --json
C:\Python314\python.exe -m app.cli leg update <leg_id> --max-requests-per-turn 12 --allow-requests-per-turn 10 --turn-limit-scope session --json
C:\Python314\python.exe -m app.cli key update <cred_id> --max-requests-per-turn 6 --turn-limit-scope turn --status active --json

# Gỡ giới hạn
C:\Python314\python.exe -m app.cli key update <cred_id> --max-requests-per-turn null --json

# Giả lập định tuyến tại lượt thứ N của prompt hoặc phiên (CLI & HTTP)
C:\Python314\python.exe -m app.cli draft simulate <draft_id> --client <client> --turn-requests 18 --turn-limit-scope session --json

# Cấu hình error_script["turn_limit"] = stop (HTTP 400) cho leg có trần hiệu lực
C:\Python314\python.exe -m app.cli draft leg error-script <draft_id> --leg <leg_id> --preset custom --rules-json '[{"on":"turn_limit","action":"stop"}]' --json

# Kiểm thử riêng bộ Turn Limit (Backend + Integration + UI)
C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_L1_turn_session_tracker.py tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_L2_turn_limit_validator.py tests/integration/test_turn_limit_e2e.py
cd d:\Code\nh-router\ui; npx vitest run src/__tests__/turn-limit.test.ts src/__tests__/m5-features.test.ts; cd d:\Code\nh-router
```

- **HTTP Endpoints liên quan:** `POST/PATCH /api/providers/{id}`, `POST/PATCH /api/legs/{id}`, `POST /api/legs/{id}/keys`, `PATCH /api/keys/{cred_id}`, `POST /api/routing/drafts/{id}/simulate` (`turn_request_count`, `turn_limit_scope`), và telemetry `limit_usage` (`v0.5.1`) trên `/api/logs/requests`, `/api/logs/requests/{id}`, `/api/logs/turns`, `/api/logs/turns/{sid}/{tid}/requests`, `/api/logs/sessions`, `/api/logs/sessions/{sid}/turns`, `/api/dashboard/metrics` (`live_activity.requests|turns|sessions`).

### 4.1. Hợp đồng Telemetry `limit_usage` trên Logs & Dashboard (`v0.5.1`)
- Mỗi bản ghi Request, Turn và Session được làm giàu theo lô không N+1 (`repo_logs_limit_index` + `repo_logs_limit_usage`, dùng `idx_logs_turn` + `bisect_right` O(log M), `0` truy vấn `request_logs` khi không có ngưỡng nào trong catalog) với mảng `limit_usage: [{level, scope, target_id, target_label, used, allow, max, exceeded}]` sắp xếp chặt nhất trước (`exceeded` desc, `used/allow` desc, `allow` asc, `credential → leg → provider`; riêng hàng Session ưu tiên `scope == "session"` trước).
- Chỉ các dòng `status_code BETWEEN 200 AND 299` làm tăng `used` (request lỗi/bị chặn giữ nguyên `used` lũy kế trước đó); `scope == "turn"` bỏ qua `turn_source == "fallback"`; `scope == "session"` vẫn đếm trên `turn_source == "fallback"` miễn `session_source != "fallback"` và `session_id != ""`.
- Ngữ nghĩa `exceeded`: cấp có `used >= allow` luôn `True`; chỉ khi `final_error_class == "turn_limit"` mà chưa cấp nào `used >= allow` mới đánh dấu đúng cấp reactive mục tiêu (`provider → leg → credential`), tránh tô đỏ nhầm cấp rộng hơn.

---

## 5. Cái Đã Từng Sai / Bẫy Cần Tránh

- **ĐÃ NÓI SAI / BẪY 1:** Nếu truyền `create_client(..., text_tool_template="tpl-main")` trước `commit_draft`, SQLite chưa có `tpl-main` trong bảng `templates` live → ném `CatalogNotFoundError`. **Chuẩn đúng:** Luôn `commit_draft` trước khi `create_client`.
- **ĐÃ NÓI SAI / BẪY 2:** Dùng route `/api/drafts/{id}/simulate` sẽ gặp `404`. **Chuẩn đúng:** Router studio gắn tại `/api/routing/drafts/{id}/simulate`.
- **ĐÃ NÓI SAI / BẪY 3:** Truyền `lg["credentials"]` thô vào `step_error_script` trong `routing_selector.simulate` làm simulator xoay nhầm sang key đã hết lượt prompt. **Chuẩn đúng:** Luôn truyền `usable_creds = iter_usable_credentials(..., turn_usage=turn_usage)` cho `available_keys`.

---

## 6. Kết Quả Kiểm Chứng & Phần Chưa Làm (`2026-11-28`)

- **Đã verify (`2026-11-28` cho `v0.5.10` Mid-Session Resume Turn Sync):**
  - Cụm targeted **`127/127` PASSED** gồm `tests/test_design_spec.py` (`14/14`), `tests/atoms/test_L3_inbound_history_turns.py` (`15/15`), `tests/atoms/test_L3_inbound_adapter.py` (`17/17`), `tests/atoms/test_L3_{stream_and_response_bridge,stream_live_sse,stream_log_flusher}.py` (`37/37`), `tests/atoms/test_L1_{schema_ddl,schema_statements,turn_session_tracker,turn_usage_tracker,repo_logs_limit_index,repo_logs_limit_usage,repo_logs_write}.py` (`35/35`), và `tests/integration/test_turn_limit_e2e.py` (`9/9`, gồm 3 E2E test mới cho phiên tiếp tục giữa chừng, chặn `0 ms` khi vượt trần `105`, restart hydration + `/compact` monotonicity, và failover an toàn cho phiên sinh ra từ router).
  - `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` `B1–B9` PASSED** · `nhctl --json map` (`128` atoms `ok: true`) · `nhctl --json schema` (`ok: true`) · `cd ui && npm run build` (`UI_VERSION = "0.5.10"`, `0` thay đổi `ui/src/`).
- **Đã verify (`2026-11-25..26` cho `v0.4.8`):**
  - `tests/atoms/test_L1_turn_usage_tracker.py`, `tests/atoms/test_L1_turn_session_tracker.py`, `tests/atoms/test_L2_turn_limit_policy.py`, `tests/atoms/test_L2_turn_limit_validator.py`, `tests/integration/test_turn_limit_e2e.py` (`22/22` Integration PASS), và `tests/e2e/` (`252/252` PASS across Tiers 1–5 gồm `test_v048_tier5_adversarial.py`).
  - Web UI `39` files / `155/155` Vitest PASS + `tsc --noEmit` + `npm run build` (`ui/dist/` nhúng `UI_VERSION = "0.4.8"`).
- **Chưa làm / Chưa verify:** Chưa kiểm tra trực tiếp trình duyệt thật trên Playwright/Chromium sau thay đổi UI `0.4.8` (mới kiểm chứng qua jsdom Vitest + `tsc` + `vite build` + HTTP `200` sau khi khởi chạy daemon `v0.4.8`).
