# ATOM: L1_persistence/repo_logs_write

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_repo_logs_write.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Ghi nhận nhật ký `sessions`, `request_logs`, và `request_attempts` theo ranh giới `Tx: participant`, chuẩn hóa `path_summary` ASCII `" -> "`, áp dụng `redact_secrets` cho thông điệp lỗi, và tính `total_tokens = input_tokens + output_tokens` (`RC12`). Được gọi bởi `L1_persistence/repo_logs_metrics`, `L3`, `L4b_http`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_ts`, `_rows`, `_norm_path`, `upsert_session`, `record_request_log`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: không gọi `.commit()`, `.rollback()`, `.executescript()`, hay `sqlite3.connect()`.
- `record_request_log` ném `ValueError` nếu thiếu `request_id`; fallback `session_id = f"sess_{req_id}"` và `turn_id = f"single_{req_id}"`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_repo_logs_write.py`
- Passed: `3/3` (`test_L1_repo_logs_write.py`) (`atom.py` 225` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
