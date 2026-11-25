# ATOM: L2_domain/error_script_classifier

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L2_error_script_classifier.py
Verified At: 2026-11-25 13:35

## 1. Trách Nhiệm Nguyên Tử
Phân loại lỗi upstream thành các lớp (`5xx`, `429`, `turn_limit`, `4xx`, `timeout`, `stream_error`, `key_exhausted`), nhận diện hết số dư/subscription quota/turn limit (`turn_limit_reached`), khử bí mật trong thông điệp lỗi (`sanitize_error_message`), đọc `key_generation` hiện hành và lưu đột biến credential/provider xuống SQLite (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `is_insufficient_funds`, `next_reset_ts`, `classify_upstream_failure`, `sanitize_error_message`, `read_live_key_generation`, `persist_script_mutations`, `persist_credential_success`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: sử dụng `sqlite_tx.transaction(db_path)` và `read_transaction(db_path)`.
- Chỉ cập nhật credential khớp `expected_key_generation`; xóa `known_secrets` trước khi lưu `last_error`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_error_script_classifier.py`
- Passed: `3/3` (`test_L2_error_script_classifier.py`) (`atom.py` `189` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
