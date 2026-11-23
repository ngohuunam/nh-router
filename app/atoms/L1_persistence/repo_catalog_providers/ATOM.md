# ATOM: L1_persistence/repo_catalog_providers

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_catalog_providers.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Thực thi CRUD cho bảng `providers` (`get_provider`, `create_provider`, `update_provider`, `delete_provider`), kiểm tra SSRF ở `base_url`, xác thực `protocol_capabilities` (cấm UI gate keys), và tự làm sạch `origin_protocol`/`default_protocol` khi đổi giao thức provider theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ENUMS`, `_PROV_JSON`, `_ts`, `_enum`, `_chk_url`, `_chk_pcaps`, `get_provider`, `create_provider`, `update_provider`, `delete_provider`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `delete_provider` chặn (`CatalogConflictError`) nếu còn leg tham chiếu.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_catalog_providers.py`
- Passed: `3/3` (`test_L1_repo_catalog_providers.py`) (`atom.py` 249` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
