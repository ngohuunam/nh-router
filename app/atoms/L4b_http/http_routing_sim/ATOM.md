# ATOM: L4b_http/http_routing_sim

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_routing_sim.py
Verified At: 2026-12-17 09:05

## 1. Trách Nhiệm Nguyên Tử
Tách các helper dùng chung cho định tuyến HTTP (`wrap_routing_repo_call`, `parse_opt_args`, `run_sim_ro`, `run_commit_rw`) để `http_agent_auth`, `http_routing_drafts`, `http_agent_gateway` và `http_routing` (`POST /api/routing/simulate`) dùng chung với `turn_limit_scope` mà vẫn giữ kích thước `atom.py <= 120` dòng.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `wrap_routing_repo_call(fn, *a, **kw) -> Any`
- `parse_opt_args(v: Any) -> dict[str, Any]`
- `run_sim_ro(request: Request, ctx: InvocationContext, draft_id: str | None, body: Mapping[str, Any]) -> dict[str, Any]`
- `run_commit_rw(request: Request, ctx: InvocationContext, draft_id: str, src: Mapping[str, Any]) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` (`Rule B4`).
- Khi `draft_id is not None`: kiểm tra quyền sở hữu draft (`require_draft_access(..., mutate=False)`) và `d.status == "open"` (`409` nếu đóng).
- Chuyển tiếp `turn_limit_scope` (từ chối giá trị không hợp lệ như `"global"` bằng HTTP `400`) và `turn_request_count` vào `L2_domain.routing_selector.simulate`.
- `body.at_utc` là số UTC epoch seconds hữu hạn chuyển được bằng `datetime.fromtimestamp`; thiếu hoặc `null` dùng thời điểm hiện tại. Từ chối bool, chuỗi, list/object, `NaN`, vô cực và timestamp ngoài khả năng runtime bằng HTTP `400`, áp dụng cho cả live và draft simulate.
- Policy được staging qua generic `POST /api/routing/drafts/{draft_id}/ops` với `tool="set_route_policy"`; quyền ghi, Origin và quyền sở hữu draft vẫn do adapter/domain hiện hữu kiểm tra. Staging không đổi policy live.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L4b_http_routing_sim.py`
- Passed: `2/2` PASS (`atom.py`: `117` lines).
- Phủ thêm: generic policy ops (thêm/xóa, payload lỗi, thiếu Origin, revision), alias và cửa sổ giờ draft, policy live không đổi khi staging, at_utc live/draft hợp lệ và không hợp lệ, `null` tương thích.
