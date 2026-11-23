# ATOM: L1_persistence/repo_row_codec

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_row_codec.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Cung cấp các lớp lỗi danh mục (`CatalogRepoError`, `CatalogValidationError`, `CatalogNotFoundError`, `CatalogConflictError`), hàm ép kiểu và giải mã JSON/Row dùng chung (`parse_catalog_*`, `rows_to_dicts`, `one_row`), sinh ID tự động (`next_slug`, `next_leg_id`), và ghi/cập nhật bảng danh mục (`insert_catalog_row`, `apply_catalog_patch`, `bump_catalog_revision`) theo ranh giới `Tx: participant`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `CatalogRepoError`, `CatalogValidationError`, `CatalogNotFoundError`, `CatalogConflictError`, `parse_catalog_int`, `parse_catalog_bool`, `parse_catalog_float`, `req_str_field`, `opt_http_url`, `validate_entity_id`, `pick_json_field`, `jdec_field`, `rows_to_dicts`, `one_row`, `bump_catalog_revision`, `next_slug`, `next_leg_id`, `insert_catalog_row`, `apply_catalog_patch`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `parse_catalog_int` từ chối `bool`/`float`; `parse_catalog_float` từ chối `NaN`/`inf`/`bool`; `sqlite3.IntegrityError` được chuyển thành `CatalogConflictError` (HTTP `409`, CLI exit `4`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_row_codec.py`
- Passed: `3/3` (`test_L1_repo_row_codec.py`) (`atom.py` 227` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
