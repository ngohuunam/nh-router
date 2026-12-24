# ATOM: L1_persistence/backup_journal

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_backup_journal.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Lưu journal restore có giới hạn bằng replace nguyên tử cùng volume và fsync, đọc trạng thái an toàn khi startup.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `write_journal(path, record)` ghi JSON version 1, giới hạn 64 KiB, state `prepared`, `applying`, `committed` hoặc `recovery_required`.
- `read_journal(path)` trả record đã validate hoặc `None` khi chưa có journal.
- `mark_recovery_required(path, reason)` chỉ lưu mã lý do an toàn, không nhận payload.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Temp file cùng thư mục, flush/fsync trước `os.replace`, fsync thư mục trên POSIX; cleanup khi lỗi.
- Malformed/oversized/unknown journal fail closed bằng `JournalError`; không tự xóa recovery state.
- Journal không chứa DB rows, logs, ciphertext hoặc secret.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -v tests/atoms/test_L1_backup_journal.py`
- Passed: 5/5 journal test cases, including duplicate-key/non-finite rejection and atomic replace failure preservation.
- Chưa verify: recovery rollback/apply thuộc P06.
