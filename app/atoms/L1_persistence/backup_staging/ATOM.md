# ATOM: L1_persistence/backup_staging

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L1_backup_staging.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Đọc archive đã kiểm checksum, validate rows bằng schema tin cậy trong SQLite tạm và cung cấp staged payload bất biến; luôn dọn tài nguyên tạm.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `stage_archive(source, key=None)` trả `StagedBackup` (context manager) gồm manifest, payload bytes, rows và digest.
- `StagedBackup.close()` đóng DB tạm và xóa thư mục tạm; context exit luôn cleanup.
- `StagingError.code` phân biệt archive/schema/FK/key errors.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Chỉ dùng `inspect_archive`, DDL và bảng allowlist tin cậy; không chạy SQL từ archive.
- INSERT vào DB tạm với FK/check bật; sai shape, PK, FK, CHECK hoặc ciphertext key bị từ chối.
- Không mở DB đích, không network/upstream, không mutate managed state.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -v tests/atoms/test_L1_backup_staging.py`
- Passed: `9/9` staging test cases; portable rekey, legacy wrong-key, FK, and semantic validation đều xanh.
- Portable plaintext entry bị loại khỏi staged payloads sau rekey.
- Chưa verify: restore/apply thuộc P06.
