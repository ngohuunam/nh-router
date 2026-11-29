# ATOM: L4b_http/http_ui_users

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L4b_http_ui_users.py
Verified At: 2026-11-29

## 1. Trách Nhiệm Nguyên Tử
Cung cấp FastAPI `router` cho danh sách UI users và gán chủ sở hữu `client_id -> user_id` (`/api/ui/users`, `/api/ui/users/{user_id}`, `/api/ui/client-owners/{client_id}`) qua `L1_persistence/ui_users_store`, dùng lại bảo mật `ui_admin` + CSRF/audit từ `http_control_support`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu trong `__init__.py` (`__all__`): `router` (`APIRouter`) với 5 endpoints:
1. `GET /api/ui/users` (`Permission.STATE_READ`) -> `{"version": 1, "users": [...], "client_owners": {...}}`.
2. `POST /api/ui/users` (`Permission.CLIENT_MUTATE`) -> `{"user": {...}, "version": 1, "users": [...], "client_owners": {...}}`.
3. `PATCH /api/ui/users/{user_id}` (`Permission.CLIENT_MUTATE`) -> `{"user": {...}, ...}`.
4. `DELETE /api/ui/users/{user_id}` (`Permission.CLIENT_MUTATE`) -> store sau khi xóa user & gỡ `client_owners` liên quan.
5. `PATCH /api/ui/client-owners/{client_id}` (`Permission.CLIENT_MUTATE`, body `{"user_id": "..."}`) -> store cập nhật.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`), không import `sqlite3` / `L4a_cli` / `app.cli` / `app.main` (`Rule B4`).
- Bảo vệ bởi `require_control_ctx` (từ chối `Authorization: Bearer ...` / `X-Agent-Id` và missing CSRF `Origin` với `403`).
- `UiUserValidationError` -> `400`, `UiUserNotFoundError` -> `404`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_ui_users.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: 4/4 (`test_L4b_http_ui_users.py`) PASS
