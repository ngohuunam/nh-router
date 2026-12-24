# ATOM: L2_domain/backup_restore_flow

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_backup_restore_flow.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử
Revalidate a preflight binding under restore exclusivity, apply server state, and report durable and runtime outcomes separately.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `apply_restore(source, preflight, *, target_db, data_dir, principal, operation_id, coordinator, snapshot_store) -> BackupRestoreReceipt`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Reject principal, digest, target revision, or TTL mismatch before mutation.
- Persisted commit and runtime refresh are independent receipt flags; failed rollback leaves recovery required.
- Keep destination log tables/files untouched and report browser state pending when absent or not applied here.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -q tests/atoms/test_L2_backup_restore_flow.py tests/atoms/test_arch_guard.py`
- Passed: `3/3`; receipt keeps persisted true and runtime_synced false on refresh error.
- Chưa verify: browser restore and runtime consumer notifications beyond snapshot refresh.
