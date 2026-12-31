# ATOM: L1_persistence/schema_statements

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_statements.py
Verified At: 2026-12-13 18:23

## 1. Trách Nhiệm Nguyên Tử
Lưu DDL bảng và chỉ mục SQLite, hằng định danh client nội bộ (`ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`), snapshot baseline rỗng và danh sách di trú cột Greenfield (`_GREENFIELD_COLUMN_MIGRATIONS`, `40` mục). Được gọi bởi `L1_persistence/schema_ddl`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ASSISTANT_CLIENT_ID`, `ASSISTANT_CLIENT_NAME`, `_BASELINE_SNAPSHOT_JSON`, `EXPECTED_TABLES`, `EXPECTED_INDEXES`, `DDL_STATEMENTS`, `_GREENFIELD_COLUMN_MIGRATIONS`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Đủ 21 bảng trong `EXPECTED_TABLES`, 30 chỉ mục trong `EXPECTED_INDEXES` và 45 câu lệnh trong `DDL_STATEMENTS`.
- `clients.continuity_override_json` mặc định `NULL` để kế thừa cấu hình. `continuity_revision` mặc định là chuỗi hex ngẫu nhiên 128 bit độc lập cho từng hàng. `schema_ddl` cấp giá trị tương đương cho DB nâng cấp.
- `clients.unused_capabilities_json` là JSON mảng, `NOT NULL DEFAULT '[]'`, có migration cho DB hiện hữu.
- Bổ sung `turn_limit_scope` (`'turn'|'session'`) trên `providers`, `legs`, `leg_credentials`, `prior_session_turns INTEGER NOT NULL DEFAULT 0` trên `request_logs`, và trạng thái `'disabled'` trên `leg_credentials.status`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L1_schema_statements.py`
- Passed: `2/2` (`test_L1_schema_statements.py`)
