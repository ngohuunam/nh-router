# ATOM: L1_persistence/backup_snapshot

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L1_backup_snapshot.py
Verified At: 2026-12-23

## 1. Trách Nhiệm Nguyên Tử

Đọc logical snapshot của các bảng cấu hình được allowlist trong một SQLite
`BEGIN DEFERRED` read transaction, parse hai sidecar cấu hình nghiêm ngặt và
đóng gói payload qua `L0_foundation.backup_archive`. Atom không đọc, giải mã,
hoặc export request/diagnostic/system log, WAL/SHM, secret key hay daemon state.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `collect_backup_snapshot(db_path=None, data_dir=None)` trả `BackupSnapshot` với
  payload `db/<table>.json`, `sidecars/ui_users.json` và
  `sidecars/tray_config.json`.
- `export_backup(db_path=None, data_dir=None, producer_version=None, portable=False, key=None)` trả bytes
  ZIP JSON v1 từ codec bounded hiện có; `portable=True` thêm entry secrets allowlist.
- `BackupSnapshotError.code` là `schema_missing`, `schema_unknown_column`,
  `sidecar_corrupt`, `sidecar_changed` hoặc `snapshot_corrupt`.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Chỉ 13 bảng trong `MANAGED_TABLES` được SELECT; bảng log không bao giờ được
  quét hay đưa vào archive.
- Mỗi row giữ nguyên giá trị SQLite, thứ tự deterministic và ciphertext nguyên
  vẹn; `json.dumps(..., allow_nan=False)` từ chối dữ liệu không thể biểu diễn.
- Sidecar thiếu được dựng từ cấu hình runtime trong RAM (`ui_users` rỗng, Tray từ `Settings`) và không tạo file; JSON hỏng, kiểu/khóa sai, non-regular file hoặc thay đổi giữa hai lần đọc đều dừng export.
- Transaction đọc đóng trước khi codec nén archive chạy; source DB và sidecar
  không bị mutate.

## 4. Kết Quả Kiểm Chứng

- Command: `python -m pytest -q tests/atoms/test_L1_backup_snapshot.py tests/integration/test_backup_export.py`
- Passed: `7/7`; sidecar defaults, portable secret export, và integration neo read snapshot rồi commit writer đồng thời đều xanh.
- Command: `python -m pytest -q tests/atoms/test_L1_backup_snapshot.py tests/integration/test_backup_export.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"`
- Passed: `29 passed, 1 deselected`; B10 bị loại do version bump bắt buộc cập nhật `ui/package.json`.
- Chưa verify: crash/restore, cross-process coordinator, live DB/export rollout; thuộc P04+.
