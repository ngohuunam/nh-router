# ATOM: L1_persistence/schema_logging_ddl

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L1_schema_logging_ddl.py
Verified At: 2026-11-27

## 1. Trách Nhiệm Nguyên Tử
Lưu trữ DDL cho 3 bảng log mới (`schema_migrations`, `diagnostic_events`, `system_events`), 8 index không phụ thuộc migration, 6 post-migration indexes (`idx_logs_trace`, `idx_logs_drift_ts`, `idx_logs_warn_ts`, `idx_attempts_leg_log`, `idx_diag_code_ts`, `idx_tags_type_tag`), và 14 khai báo di trú cột (`request_logs` +6, `request_attempts` +8) cho hệ thống logging `v0.4.0–v0.5.0`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `LOGGING_MIGRATION_VERSION = "0001_logging_v040"`
  - `TURN_COALESCE_MIGRATION_VERSION = "0002_turn_loop_coalesce_v0512"`
  - `LOGGING_TABLES` (`3` bảng)
  - `LOGGING_INDEXES` (`8` non-migrated indexes)
  - `LOGGING_DDL_STATEMENTS` (`11` câu lệnh DDL)
  - `LOGGING_POST_MIGRATION_INDEXES` (`6` indexes chạy sau `ALTER TABLE`)
  - `LOGGING_COLUMN_MIGRATIONS` (`14` entries)
  - `coalesce_historical_turn_ids(conn: sqlite3.Connection) -> int`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `idx_logs_trace` tuyệt đối không nằm trong `LOGGING_DDL_STATEMENTS` (tránh lỗi `no such column: trace_id` trên DB `16` bảng cũ).
- Không import từ `schema_statements` để giữ DAG 1 chiều (`schema_statements -> schema_logging_ddl`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_logging_ddl.py tests/atoms/test_arch_guard.py`
- Passed: 1/1 (`test_L1_schema_logging_ddl.py`) PASS
