# ATOM: L1_persistence/schema_statements

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_statements.py
Verified At: 2026-11-25 14:06

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ toàn bộ câu lệnh DDL 19 bảng, 23 chỉ mục post-init (22 non-migrated + `idx_logs_trace` sau migration), hằng định danh client nội bộ (`ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`), snapshot baseline rỗng, và danh sách di trú cột Greenfield (`_GREENFIELD_COLUMN_MIGRATIONS`, 28 mục). Được gọi bởi `L1_persistence/schema_ddl`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`, `_BASELINE_SNAPSHOT_JSON`, `EXPECTED_TABLES`, `EXPECTED_INDEXES`, `DDL_STATEMENTS`, `_GREENFIELD_COLUMN_MIGRATIONS`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đủ 19 bảng trong `EXPECTED_TABLES`, 23 chỉ mục trong `EXPECTED_INDEXES`, và 41 câu lệnh trong `DDL_STATEMENTS`.
- Giữ nguyên 4 điều chỉnh Greenfield + 14 cột logging v0.4.0 + 7 cột turn limit v0.4.0 (28 mục di trú).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_statements.py`
- Passed: `2/2` (`test_L1_schema_statements.py`)
