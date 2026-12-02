# ATOM: L1_persistence/repo_antigravity_settings

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_antigravity_settings.py
Verified At: 2026-12-02 15:13

## 1. Trách Nhiệm Nguyên Tử
Quản lý cấu hình singleton `antigravity_settings` (id=1), chuẩn hóa/kiểm tra `legs.antigravity_config_json` (chống trùng alias đang bật), và bootstrap Client chuyên dụng `cli-antigravity-byom`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DEFAULT_AGY_CLIENT_ID`, `DEFAULT_AGY_CLIENT_NAME`, `DEFAULT_PREFERRED_CLOUDCODE_URL`, `slugify_antigravity_alias`, `normalize_antigravity_config`, `validate_leg_antigravity_config`, `get_antigravity_settings`, `update_antigravity_settings`, `ensure_antigravity_client`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`/`.rollback()`; chỉ nhận `sqlite3.Connection` đang trong transaction.
- Hai Leg đang bật `antigravity_config.enabled == True` không được trùng `alias`.
- Selecting the reserved default client bootstraps it before validation, including fresh DB updates; missing custom client IDs remain errors. Bootstrap is idempotent in the caller-owned transaction.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_antigravity_settings.py tests/atoms/test_arch_guard.py`
- Passed: `2/2` (`test_L1_repo_antigravity_settings.py`)
