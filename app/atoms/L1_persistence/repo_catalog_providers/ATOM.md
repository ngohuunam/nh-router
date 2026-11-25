# ATOM: L1_persistence/repo_catalog_providers

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_providers.py
Verified At: 2026-11-25 09:24

## 1. Trách Nhiệm Nguyên Tử
Thực thi CRUD cho bảng `providers` (`get_provider`, `create_provider`, `update_provider`, `delete_provider`), kiểm tra SSRF ở `base_url`, xác thực `protocol_capabilities` (cấm UI gate keys), và tự làm sạch `origin_protocol`/`default_protocol` khi đổi giao thức provider theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ENUMS`, `_PROV_JSON`, `_ts`, `_enum`, `_chk_url`, `_chk_pcaps`, `get_provider`, `create_provider`, `update_provider`, `delete_provider`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- Tất cả 7 cột `_PROV_EMPTY_STR` (`balance_api_path`, `topup_url`, `last_balance_raw`, `plan_name`, `quota_source_note`, `manage_url`, `last_ping_status`) trong `create_provider`/`update_provider` tự ép `None` thành `""`, cắt khoảng trắng đầu/cuối, và ném `CatalogValidationError` nếu là `bool` hoặc không phải `str`.
- `delete_provider` chặn (`CatalogConflictError`) nếu còn leg tham chiếu.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_providers.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_repo_catalog_providers.py`) (`atom.py` `244` lines)
