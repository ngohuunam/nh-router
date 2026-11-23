# ATOM: L0_foundation/principal_rbac

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_principal_rbac.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa 4 principals (`proxy_client`, `ui_admin`, `external_agent`, `internal_assistant`), ma trận phân quyền deny-by-default (`PERMISSION_MATRIX`), ánh xạ công cụ `TOOL_PERMISSION_MAP`, kiểm tra sở hữu draft (`require_draft_access`) và chính sách `draft_revision` (`requires_strict_draft_revision`). Được gọi bởi `L0_foundation/principal_auth` và các lớp `L1`–`L4b`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `Principal`, `VALID_PRINCIPALS`, `Permission`, `PERMISSION_MATRIX`, `CSRF_REQUIRED_FOR_UI_ADMIN`, `TOOL_PERMISSION_MAP`
  - `ControlPlanePermissionError(PermissionError)`, `InvocationContext(principal, actor_id, csrf_verified=False)`
  - `has_permission`, `require_permission`, `require_tool_permission`, `require_draft_access`, `requires_strict_draft_revision`, `validate_agent_id`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Deny-by-default: principal lạ, permission lạ hoặc tool lạ ném `ControlPlanePermissionError` (`http_status=403`, `cli_exit_code=5`).
- `ui_admin` yêu cầu `csrf_verified=True` cho các permission trong `CSRF_REQUIRED_FOR_UI_ADMIN`.
- `InvocationContext` từ chối `actor_id` rỗng hoặc chỉ toàn khoảng trắng (`ValueError`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_principal_rbac.py`
- Passed: `3/3` (`test_L0_principal_rbac.py`) + `10/10` (`test_arch_guard.py`) (`atom.py` 229` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
