# ATOM: L2_domain/backup_preflight

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_backup_preflight.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Preflight archive hợp lệ, kiểm revision target, dựng diff không ghi dữ liệu và phát hiện thay đổi archive/target.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `preflight_restore(source, *, target_db, data_dir, key=None, expected_revision=None, principal="local", ttl_s=900)` trả `BackupPreflight`.
- DTO gồm digest, target revision, expiry, coverage, per-table diff, warnings, log_preserved và payload rows.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Chỉ đọc target qua snapshot exporter; validation dùng staging L1.
- Stale revision, invalid archive/schema/FK/key bị chặn; temp staging được dọn trước khi trả kết quả.
- Không mutate managed state hoặc gọi network/upstream.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -v tests/atoms/test_L2_backup_preflight.py`
- Passed: `5/5` preflight test cases; P04 atom/integration + architecture guard: 23 passed, 1 deselected.
- Chưa verify: apply/lock/journal thuộc P05–P06.
