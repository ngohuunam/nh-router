# TURN-LIMIT-SPEC.md — Đặc tả Giới Hạn Lượt Theo Prompt 3 Cấp & Chặn Theo Dây (`v0.4.7`)

> **Tài liệu dành cho AI Agent & Kỹ sư vận hành `d:\Code\nh-router`.**  
> **Cập nhật:** `2026-11-25` · **Trạng thái:** `APPROVED / IMPLEMENTED` (`v0.4.7`) · **Atoms chính:** `#101 L1_persistence/turn_usage_tracker`, `#102 L2_domain/turn_limit_policy`.

---

## 1. Hợp đồng Kiến trúc & Ngữ nghĩa Cốt lõi

- **Đơn vị tính:** Mỗi lần gọi hoàn tất mã HTTP `2xx` nằm trong cùng `(session_id, turn_id)` của cùng 1 prompt người dùng cộng `+1` cho cả `Provider`, `Leg`, và `Credential` (khớp theo `cred_id` và `(leg_id, key_fingerprint)`).
- **Điều kiện bỏ qua (Stateless Fallback):** Không đếm và không chặn khi `turn_source == "fallback"` hoặc khi `session_id` / `turn_id` rỗng (bảo toàn 100% request đơn lẻ / stateless không gắn header phiên/lượt).
- **Công thức cặp ngưỡng (`max_requests_per_turn`, `allow_requests_per_turn`):**
  - Ràng buộc bất biến tại mọi API / CLI / Draft: `1 <= allow_requests_per_turn <= max_requests_per_turn`.
  - Khi người dùng chỉ truyền `max_requests_per_turn = M` (`M >= 1`) và bỏ trống `allow_requests_per_turn`: mặc định an toàn là `allow = max(1, M - 2)` (ví dụ `M=20 -> allow=18`, chừa `2` lượt đệm cho tool/substep cuối trước khi chạm trần upstream; `M=2 -> allow=1`, `M=1 -> allow=1`).
  - Khi patch `max_requests_per_turn = None` (hoặc CLI `--max-requests-per-turn null`): tự động xóa `allow_requests_per_turn = None` về trạng thái không giới hạn.

---

## 2. Cấu trúc DB & RAM Counter

- **8 cột trong SQLite (`app/atoms/L1_persistence/schema_statements/atom.py`):**
  - `providers`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`, `turn_limit_error_patterns_json TEXT NOT NULL DEFAULT '[]'`.
  - `legs`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`.
  - `leg_credentials`: `max_requests_per_turn INTEGER`, `allow_requests_per_turn INTEGER`.
  - `templates` (`v0.4.7`): `stop_on_turn_limit INTEGER NOT NULL DEFAULT 0` (cấu hình độc lập theo từng dây/template trong Routing Studio Inspector).
  - Bảo toàn tổng số bảng (`19` tables, `23` indexes, `41` DDL statements); dùng lại chỉ mục `idx_logs_turn(session_id, turn_id, timestamp DESC)` hiện có trên `request_logs` (với điều kiện `status_code BETWEEN 200 AND 299`).
- **Bộ đếm RAM + SQLite Lazy Hydration (`d:\Code\nh-router\app\atoms\L1_persistence\turn_usage_tracker\atom.py`):**
  - `TurnUsageStore(max_entries=4096, ttl_sec=7200.0)` khóa `RLock`, giữ đếm theo `(db_key, session_id, turn_id)` cho `provider_counts`, `leg_counts`, `cred_counts`, `fp_counts`, và 3 tập reactive `exhausted_providers`, `exhausted_legs`, `exhausted_creds`.
  - Khi cache miss (vd vừa restart daemon `nhctl serve`), `_hydrate_bucket` đọc `request_logs` trong `read_transaction` (`Tx: none`) để khôi phục ngay số lượt `2xx` đã dùng trong prompt.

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
3. **Chính Sách Chặn Theo Dây (`templates.stop_on_turn_limit` — `v0.4.7`):**
   - **Tắt (`False`, mặc định):** Khi leg/provider hết lượt (proactive hoặc reactive sau khi hết sibling key), nhảy sang leg tiếp theo trong dây và đánh dấu bỏ qua leg/provider/key đó trong RAM tới khi bộ đếm `(session_id, turn_id)` reset.
   - **Bật (`True` trên Studio Inspector hoặc `nhctl draft template attr`):** Chạm giới hạn lượt ở bất kỳ chặng nào trong dây (sau khi đã xoay hết key khả dụng cùng leg nếu scoped `credential`) → **DỪNG NGAY và trả HTTP `400`** (`outcome_category="client_4xx"`, `error_class="turn_limit"`, `error.code="session_turn_limit_exceeded"`) kèm thông điệp hướng dẫn `/compress` hoặc `/new`, đồng thời vẫn giữ đánh dấu hết lượt trong RAM để các request tiếp theo trong cùng turn trả `400` ở `0 ms` mà không gọi upstream lại.
   - Các lý do cổng khác không phải turn limit (vd: `enabled=False`, chặn `VISION`, vượt `max_context`) **không** bị dừng bởi cờ này và vẫn failover sang leg tiếp theo bình thường.

---

## 4. Lệnh CLI & HTTP Copy-Paste

```powershell
cd d:\Code\nh-router

# Cấu hình giới hạn ở 3 cấp qua CLI Agent-First
C:\Python314\python.exe -m app.cli provider update <provider_id> --max-requests-per-turn 20 --turn-limit-patterns-json '["custom cap","re:turn=\\d+/\\d+"]' --json
C:\Python314\python.exe -m app.cli leg update <leg_id> --max-requests-per-turn 12 --allow-requests-per-turn 10 --json
C:\Python314\python.exe -m app.cli key update <cred_id> --max-requests-per-turn 6 --json

# Gỡ giới hạn
C:\Python314\python.exe -m app.cli key update <cred_id> --max-requests-per-turn null --json

# Giả lập định tuyến tại lượt thứ N của prompt (CLI & HTTP)
C:\Python314\python.exe -m app.cli draft simulate <draft_id> --client <client> --turn-requests 18 --json

# Bật / tắt chính sách trả HTTP 400 khi hết lượt cho riêng 1 template/dây
C:\Python314\python.exe -m app.cli draft template attr <draft_id> --id <template_id> --attr stop_on_turn_limit --value true --json

# Kiểm thử riêng bộ Turn Limit (Backend + Integration + UI)
C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_turn_usage_tracker.py tests/atoms/test_L2_turn_limit_policy.py tests/integration/test_turn_limit_e2e.py
cd d:\Code\nh-router\ui; npx vitest run src/__tests__/turn-limit.test.ts; cd d:\Code\nh-router
```

- **HTTP Endpoints liên quan:** `POST/PATCH /api/providers/{id}`, `POST/PATCH /api/legs/{id}`, `POST /api/legs/{id}/keys`, `PATCH /api/keys/{cred_id}`, và `POST /api/routing/drafts/{id}/simulate` (`turn_request_count`).

---

## 5. Cái Đã Từng Sai / Bẫy Cần Tránh

- **ĐÃ NÓI SAI / BẪY 1:** Nếu truyền `create_client(..., text_tool_template="tpl-main")` trước `commit_draft`, SQLite chưa có `tpl-main` trong bảng `templates` live → ném `CatalogNotFoundError`. **Chuẩn đúng:** Luôn `commit_draft` trước khi `create_client`.
- **ĐÃ NÓI SAI / BẪY 2:** Dùng route `/api/drafts/{id}/simulate` sẽ gặp `404`. **Chuẩn đúng:** Router studio gắn tại `/api/routing/drafts/{id}/simulate`.
- **ĐÃ NÓI SAI / BẪY 3:** Truyền `lg["credentials"]` thô vào `step_error_script` trong `routing_selector.simulate` làm simulator xoay nhầm sang key đã hết lượt prompt. **Chuẩn đúng:** Luôn truyền `usable_creds = iter_usable_credentials(..., turn_usage=turn_usage)` cho `available_keys`.

---

## 6. Kết Quả Kiểm Chứng & Phần Chưa Làm (`2026-11-25`)

- **Đã verify (`2026-11-25`):**
  - `tests/atoms/test_L1_turn_usage_tracker.py` (`5/5` PASS), `tests/atoms/test_L2_turn_limit_policy.py` (`7/7` PASS), `tests/integration/test_turn_limit_e2e.py` (`5/5` scenarios PASS gồm luồng log SQLite/Wire Trace/JSONL).
  - `tests/atoms/test_L4b_http_catalog_keys.py` (`5/5` PASS), `tests/atoms/test_L4a_cli_catalog_legs_keys.py` (`4/4` PASS), `tests/atoms/test_L4a_cli_routing_draft.py` (`6/6` PASS).
  - Web UI `d:\Code\nh-router\ui\src\__tests__\turn-limit.test.ts` (`4/4` PASS), toàn bộ Vitest (`36` files / `133/133` PASS) + `tsc --noEmit` + `npm run build` (`ui/dist/` nhúng `UI_VERSION = "0.4.1"`).
- **Chưa làm / Chưa verify:** Chưa kiểm tra trực tiếp trình duyệt thật trên Playwright/Chromium sau thay đổi UI `0.4.0–0.4.1` (chỉ mới chạy jsdom Vitest + `tsc` + `vite build`); chưa `git commit` / `git push` theo chỉ thị.
