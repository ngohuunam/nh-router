# ATOM: L4b_http/http_routing_sim

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_routing_sim.py
Verified At: 2026-11-25 21:40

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

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_routing_sim.py`
- Passed: `1/1` PASS (`atom.py`: `107` lines)
