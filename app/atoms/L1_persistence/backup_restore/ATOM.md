# ATOM: L1_persistence/backup_restore

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L1_backup_restore.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử
Apply/rollback managed SQLite rows and atomically replace the two managed sidecars using a durable recovery archive and journal.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `replace_managed_rows(db_path, rows) -> None`
- `apply_managed_restore(db_path, data_dir, rows, sidecars) -> None`
- `recover_managed_restore(db_path, data_dir, journal_path) -> bool`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Restore exactly the 13 managed tables in trusted FK order; never touch log/audit tables.
- Recovery archive is a sibling file under data_dir with a bounded basename; journal is written before any target mutation.
- Sidecars use same-directory temp, fsync and atomic replace. Recovery is idempotent and must finish before serving.
- Invalid input or pre-commit failure raises without leaving managed state changed; uncertain recovery remains journaled and fails startup closed.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -q tests/atoms/test_L1_backup_restore.py tests/atoms/test_arch_guard.py`
- Passed: `6/6`; tests cover rollback after DB/sidecar/commit-boundary failures, durable committed-marker uncertainty, excluded log sentinel, recovery archive and idempotent recovery.
- Chưa verify: crash/process termination at every filesystem instruction and platform-specific durability beyond unit fault injection.
