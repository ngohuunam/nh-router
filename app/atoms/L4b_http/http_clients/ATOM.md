# ATOM: L4b_http/http_clients

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_clients.py
Verified At: 2026-12-25 17:20

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho toàn bộ vòng đời proxy clients qua HTTP (`/api/clients`, `/api/clients/{client_id}`, `/api/clients/{client_id}/rotate-token`), kiểm tra quyền `ui_admin` + CSRF, giải mã token đúng chuẩn 4-principal, và gắn thống kê 24h (`req_24h`, `cost_24h_vnd`) từ `repo_logs_metrics`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với 5 endpoints:
1. `GET /api/clients` (`Permission.CLIENTS_READ_TOKENS`) -> `{"clients": [...]}` từ `list_clients(rx, ctx)` (có `token` giải mã cho `ui_admin`, `token_masked`, `assignments`), bổ sung `req_24h: int` và `cost_24h_vnd: float` từ `query_dashboard_metrics(rx, 86400)["by_client"]`. Mỗi client có `session_continuity: {mode, effective_enabled, runtime_synced}` lấy từ một truy vấn chung và snapshot RAM. Chi tiết do [http_client_continuity](../http_client_continuity/ATOM.md) xử lý.
2. `POST /api/clients` (`Permission.CLIENT_MUTATE`) -> phân giải `text_tool_template` / `template_id` / `template` theo ID hoặc tên qua `list_templates(tx)`, gọi `create_client(...)`, refresh snapshot + SSE `"snapshot_reloaded"`.
3. `PATCH /api/clients/{client_id}` (`Permission.CLIENT_MUTATE`) -> lọc `{enabled, name, unused_capabilities}` (từ chối patch rỗng `400`), gọi `update_client(...)` rồi trả `get_client(tx, client_id, ctx)` (có `token` giải mã cho `ui_admin`), refresh + SSE `"snapshot_reloaded"`.
4. `POST /api/clients/{client_id}/rotate-token` (`Permission.CLIENT_MUTATE`) -> `rotate_client_token(tx, client_id, new_token=body.get("new_token"))` (`409` nếu client đang disabled), refresh + SSE `"snapshot_reloaded"`.
5. `DELETE /api/clients/{client_id}` (`Permission.CLIENT_MUTATE`) -> `delete_client(tx, client_id)` (`409` nếu `enabled` hoặc `is_internal`), refresh + SSE `"snapshot_reloaded"`, trả `{"ok": True, "deleted": True, "client_id": client_id}`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- `proxy_client` (`Authorization: Bearer ...`) kèm same-origin `Origin` bị từ chối `403` khi `NH_ADMIN_TOKEN` chưa đặt.
- Không thể xóa (`409`) client đang bật (`enabled=True`) hoặc client nội bộ (`is_internal=True`), và không thể xoay token (`409`) khi client đang tắt.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L4b_http_clients.py tests/atoms/test_arch_guard.py`
- Passed: `5/5` (`test_L4b_http_clients.py`) PASS (`atom.py` 115 dòng). RED thiếu `session_continuity` trong danh sách. GREEN có summary từng client và thống kê 24 giờ; bổ sung roundtrip và validation `unused_capabilities`. B1–B9 PASS. B10 loại vì phiên này có thay đổi UI.
- Chưa verify: Live uvicorn server và `ui/dist/` E2E (thuộc M5.2 / Pha 6).
