# ATOM: L1_persistence/repo_logs_diagnostics

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none | Tool: none
Test File: tests/atoms/test_L1_repo_logs_diagnostics.py
Verified At: 2026-11-24 22:55

## 1. Trách Nhiệm Nguyên Tử
Repository `Tx: participant` quản lý lưu trữ, truy vấn và dọn dẹp cho `diagnostic_events`, `system_events`, `schema_migrations`, tra cứu `request_attempt_id` theo `request_log_id`, truy vấn gói chẩn đoán liên kết (`get_request_diagnostics_bundle` hỗ trợ cả `request_id`/`trace_id` và fallback pre-bridge), và thống kê cho `nhctl doctor`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `fetch_attempt_id_map`, `insert_diagnostic_events`, `insert_system_events`
  - `query_diagnostic_events`, `query_system_events`, `get_request_diagnostics_bundle`
  - `purge_diagnostic_and_system_logs`, `get_db_file_sizes`, `get_logging_doctor_stats`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `get_logging_doctor_stats` luôn loại trừ `final_error_class = 'client_disconnected'` khỏi `errors_24h`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_diagnostics.py tests/atoms/test_arch_guard.py`
- Passed: `3/3` (`test_L1_repo_logs_diagnostics.py`) PASS
