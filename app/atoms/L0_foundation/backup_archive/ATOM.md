# ATOM: L0_foundation/backup_archive

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_backup_archive.py
Verified At: 2026-12-23 00:30

## 1. Trách Nhiệm Nguyên Tử
Encode/decode ZIP JSON backup v1 với giới hạn, allowlist và kiểm tra integrity; không truy cập DB hay giải nén ra filesystem.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `ArchiveLimits`: immutable limits cho entries, compressed/uncompressed bytes, per-entry bytes, ratio, rows, nesting.
- `encode_archive(payloads, producer_version, schema_fingerprint, coverage, created_at=None, limits=DEFAULT_LIMITS) -> bytes`
- `inspect_archive(source, limits=DEFAULT_LIMITS) -> BackupInspection`
- `BackupInspection` chứa manifest, payloads bytes đã verify và SHA-256 archive.
- `ArchiveError(ValueError)` có thuộc tính `code` ổn định.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ nhận entry `db/<table>.json`, `sidecars/ui_users.json`, `sidecars/tray_config.json`, `browser/state.json`.
- JSON strict UTF-8, duplicate object keys/non-finite values bị từ chối; DB entry phải là array.
- Từ chối path nguy hiểm/alias, duplicate ZIP name, symlink, ZIP special type, checksum/length mismatch, ratio và mọi giới hạn vượt trần.
- Không dùng `extractall`, SQL, pickle, eval, filesystem source, hoặc raw database.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -q tests/atoms/test_L0_backup_archive.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"`
- Passed: `10/10` atom tests; scoped architecture + design/version run `34 passed, 1 deselected` (B10 is intentionally deselected because the mandatory `0.9.24` package/version bump changes tracked `ui/` files).
- Chưa verify: tích hợp exporter/persistence và crash durability (P03+).
