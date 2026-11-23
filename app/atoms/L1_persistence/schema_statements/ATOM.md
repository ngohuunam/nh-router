# ATOM: L1_persistence/schema_statements

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_statements.py
Verified At: 2026-11-23 06:20

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ toàn bộ câu lệnh DDL 16 bảng, 14 chỉ mục, hằng định danh client nội bộ (`ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`), snapshot baseline rỗng, và danh sách di trú cột Greenfield (`_GREENFIELD_COLUMN_MIGRATIONS`). Được gọi bởi `L1_persistence/schema_ddl`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`, `_BASELINE_SNAPSHOT_JSON`, `EXPECTED_TABLES`, `EXPECTED_INDEXES`, `DDL_STATEMENTS`, `_GREENFIELD_COLUMN_MIGRATIONS`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đủ 16 bảng trong `EXPECTED_TABLES`, 14 chỉ mục trong `EXPECTED_INDEXES`, và 30 câu lệnh trong `DDL_STATEMENTS`.
- Giữ nguyên 4 điều chỉnh Greenfield (`providers.protocol` 6 giá trị, `protocol_capabilities_json`, `cache_write_tokens` & `reasoning_tokens`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_statements.py`
- Passed: `2/2` (`test_L1_schema_statements.py`) (`atom.py` 212` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
