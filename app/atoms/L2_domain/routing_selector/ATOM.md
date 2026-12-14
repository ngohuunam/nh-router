# ATOM: L2_domain/routing_selector

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: nhctl draft simulate
Tool: simulate
Test File: tests/atoms/test_L2_routing_selector.py
Verified At: 2026-12-14

## 1. Trách Nhiệm Nguyên Tử
Giải mã client/template theo ID hoặc tên (ưu tiên ID), áp dụng overlay bản nháp (`leg_overrides`, `templates`, `client_assignments`, `client_renames`, `deleted_client_ids`) không ghi DB, lựa chọn chuỗi leg & credential khả dụng theo AND-Gate (`capability_and_gate`), và thực thi mô phỏng định tuyến + kịch bản lỗi (`error_script_engine`) dùng chung cho cả Data Plane (`L3`) và Control Plane (`M2.3`/`L4a_cli`/`L4b_http`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu tường minh trong `__init__.py` (`__all__`):
- **Exceptions:**
  - `RoutingSelectorError(ValueError)`: `http_status = 400`, `cli_exit_code = 2`, `code = "ROUTING_SELECTOR_ERROR"`
  - `SelectorValidationError(RoutingSelectorError)`: `http_status = 400`, `cli_exit_code = 2`, `code = "VALIDATION_ERROR"`
  - `SelectorNotFoundError(RoutingSelectorError, LookupError)`: `http_status = 404`, `cli_exit_code = 3`, `code = "NOT_FOUND"`
  - `SimulationTargetNotFoundError` (alias của `SelectorNotFoundError`)
- **Dataclasses (`frozen=True, slots=True`):**
  - `CandidateLegDecision(leg, provider, gate: GateResult, initial_cred, credentials: tuple = ())`
  - `RouteSelection(template, client, candidates: tuple[CandidateLegDecision, ...], blocked_status: int | None = None, outcome_category: str = "", reason: str = "")` với properties `usable_legs`, `selected_legs`, `status_code`
  - `SimResult(final_status: int, outcome_category: str, path_summary: str, path_full: str, steps: list[dict[str, str]], leg_id: str | None = None, route_reason: str = "", gate_blocked: bool = False, error_reason: str = "", template_id: str | None = None, client_id: str | None = None, request_type: str = "TEXT_TOOL")` với `.to_dict()`
- **Functions:**
  - `resolve_client(source, id_or_name: str) -> Any | None`
  - `resolve_template(source, id_or_name: str) -> Any | None`
  - `overlay_draft_state(draft_state, catalog, clients=()) -> dict[str, Any]`
  - `build_live_routing_view(conn, *, draft_id: str | None = None) -> dict[str, Any]`
  - `iter_usable_credentials(leg, *, now_ts: float | None = None, short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S) -> tuple[Any, ...]`
  - `format_path_summary(summary_hops: Sequence[str], full_hops: Sequence[str] | None = None, *, max_hops: int = 3) -> tuple[str, str]`
  - `select_candidate_legs(source, profile, *, client=None, client_id=None, template=None, template_id=None, requested_model: str | None = None, at_utc=None, short_cooldown_wait_s=...) -> RouteSelection`
  - `select_client_route(source, client_id_or_name: str, profile, *, requested_model: str | None = None, at_utc=None, short_cooldown_wait_s=...) -> RouteSelection`
  - `simulate(source, *, draft_id=None, client=None, client_id=None, template=None, template_id=None, profile=None, request_type="TEXT_TOOL", has_tool=False, estimated_context_tokens=0, requested_max_output=None, simulated_failures=None, at_utc=None, short_cooldown_wait_s=...) -> SimResult`
  - `simulate_routing(*, snapshot=None, draft_state=None, catalog=None, clients=(), conn=None, draft_id=None, client=None, client_id=None, template=None, template_id=None, request_type="TEXT_TOOL", profile=None, has_tool=False, estimated_context_tokens=0, requested_max_output=None, simulated_failures=None, at_utc=None, short_cooldown_wait_s=...) -> SimResult`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Khi Error Script dừng hoặc hết tuyến sau HTTP 429, `final_status` là 429 và `outcome_category` là `final_error`. Kết quả của tuyến được gửi sau vẫn có quyền thay thế lỗi trước đó.
- Mô phỏng theo client đọc trạng thái `cache_hit_guard` cùng tiến trình và DB, không ghi mẫu. Mô phỏng chỉ theo template không mượn số liệu của client.
- **ID trước Name:** `resolve_client` & `resolve_template` luôn kiểm tra khớp chính xác `id` trước rồi mới khớp chính xác `name`.
- **Client checks trước Gate:** `client.enabled == False` → `403`, `outcome_category = "client_disabled"`; ô `(client_id, request_type)` chưa gán template → `422`, `outcome_category = "unassigned_type"`. Target theo `template` bỏ qua 2 kiểm tra này.
- **Không tìm thấy target / Thiếu target / Tham số simulation không hợp lệ:** Target không tồn tại → `SelectorNotFoundError` (`404`/`3`); thiếu cả `client` và `template`, `request_type` không hợp lệ, `estimated_context_tokens < 0`, `requested_max_output < 0`, hoặc `simulated_failures` sai kiểu / `repeat` không phải `int >= 1` → `SelectorValidationError` (`400`/`2`). (`requested_max_output == 0` được phép.)
- **FE `SimResult` Contract:** `path_summary` dùng ASCII `" -> "` (tuyệt đối không dùng `" → "`), rút gọn `"{first} -> ... (+{n-2} leg) -> {last}"` khi `> 3` chặng; `path_full` giữ nguyên toàn bộ chặng. Bước thắng có `result == "200"`. Các leg tạm dừng/tắt cấu hình tĩnh (`is_paused_gate_reason(gate.reason)`) được ghi nhận trong `steps` với `result == "skipped"` và không đưa vào `path_summary` / `path_full`; nếu toàn bộ leg trong dây đang tạm dừng → `503 gate_blocked_all` với lý do `"Mọi leg trong chuỗi đều đang tạm dừng"`.
- **Gate block ≠ Recovered:** `[Leg1 gate_blocked -> Leg2 200]` cho `outcome_category = "success"`; chỉ khi có ít nhất 1 lỗi upstream mới trả `"recovered"`. Toàn bộ leg bị cổng chặn hoặc chuỗi rỗng → `503`, `outcome_category = "gate_blocked_all"`, `gate_blocked = True`.
- **Local no-auth:** Provider `extra.auth_optional=True` with no stored credentials uses the same synthetic `noauth:<leg_id>` identity for success, retry, failure and failover. Auth-required providers without usable credentials remain gate-blocked; simulation never persists synthetic credentials or mutates its input.
- **Cursor, Streaks & Caps:** Khởi tạo `ErrorScriptCursor(..., tried_key_ids=(initial_cred_id,))` theo M2.1; theo dõi chuỗi `consecutive_failures` theo credential trong `_simulate_leg_loop` (bỏ qua `turn_limit`/`client_not_allowed`/`provider_quota_exhausted`, pop khi key bị mutate) và truyền `response_headers` cho `Retry-After`; tôn trọng `MAX_ATTEMPTS_PER_LEG = 6`, `MAX_TOTAL_ATTEMPTS = 24`; `provider_quota_exhausted` cập nhật `quota_exhausted_until` trên bản sao in-memory để các leg sau của cùng provider bị cổng chặn mà không giết key dùng chung.
- **Requested Model Partitioning:** Khi truyền `requested_model` vào `select_candidate_legs` / `select_client_route` / `simulate()`, các leg có `lg.model_id == requested_model` được phân hoạch ổn định lên đầu danh sách nhưng vẫn giữ toàn bộ leg còn lại phía sau để failover.
- **Zero DB Writes & `B1–B10`:** Không gọi `.commit()`/`.rollback()`, không làm biến đổi dict/DB đầu vào, `atom.py <= 250` dòng, không import `protocol_bridge`, `L3`, `L4a_cli`, `L4b_http`, `app.main`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_routing_selector.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `53/53` (`tests/atoms/test_L2_routing_selector.py`), 2026-12-07.
- Verified runtime consumers: 28/28 existing upstream executor cases plus 2/2 dedicated time-lock MockTransport cases. No live upstream verification.

## Time-lock regression verification (2026-12-07)
- Common scoped gate reevaluates each candidate with its original `hook_time_locks` and injected `at_utc`, so simulated quota changes cannot bypass locks.
- Coverage: allow/block inversion, both windows and boundaries, overnight/end24, consecutive AND, disabled consumption, nested/repeated leg occurrences, model promotion, invalid fail-closed fallback, and unchanged source state.
- RED: 12 boundary/routing cases failed before implementation (plus expansion failures); GREEN: 53/53 selector cases. Dedicated live MockTransport regression: 2/2 passed; blocked leg never reaches HTTP transport. No live server/DB changes.
