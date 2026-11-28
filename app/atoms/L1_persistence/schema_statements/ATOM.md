# ATOM: L1_persistence/schema_statements

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_statements.py
Verified At: 2026-11-28

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ toàn bộ câu lệnh DDL 20 bảng (`16` gốc + `3` logging `v0.4.0` + `template_items`), 30 chỉ mục post-init (24 non-migrated + 6 post-migration indexes), hằng định danh client nội bộ (`ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`), snapshot baseline rỗng, và danh sách di trú cột Greenfield (`_GREENFIELD_COLUMN_MIGRATIONS`, `33` mục gồm `request_logs.prior_session_turns`). Được gọi bởi `L1_persistence/schema_ddl`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`, `_BASELINE_SNAPSHOT_JSON`, `EXPECTED_TABLES`, `EXPECTED_INDEXES`, `DDL_STATEMENTS`, `_GREENFIELD_COLUMN_MIGRATIONS`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đủ 20 bảng trong `EXPECTED_TABLES`, 30 chỉ mục trong `EXPECTED_INDEXES`, và 44 câu lệnh trong `DDL_STATEMENTS`.
- Bổ sung `turn_limit_scope` (`'turn'|'session'`) trên `providers`, `legs`, `leg_credentials`, `prior_session_turns INTEGER NOT NULL DEFAULT 0` trên `request_logs`, và trạng thái `'disabled'` trên `leg_credentials.status`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_statements.py`
- Passed: `2/2` (`test_L1_schema_statements.py`)
