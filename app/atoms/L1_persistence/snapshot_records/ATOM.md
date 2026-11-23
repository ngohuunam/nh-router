# ATOM: L1_persistence/snapshot_records

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_snapshot_records.py
Verified At: 2026-11-23 06:22

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa các dataclass bất biến sâu (`SnapshotCredential`, `SnapshotProvider`, `SnapshotLeg`, `SnapshotTemplate`, `SnapshotClient`, `RoutingSnapshot`) cùng bộ đóng băng JSON (`_freeze_value`, `_parse_json_frozen`, `_empty_snapshot`). Được gọi bởi `L1_persistence/snapshot_ram_cache`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_EMPTY_MAP`, `SnapshotCredential`, `SnapshotProvider`, `SnapshotLeg`, `SnapshotTemplate`, `SnapshotClient`, `RoutingSnapshot`, `_freeze_value`, `_parse_json_frozen`, `_empty_snapshot`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Mọi `dict` lồng nhau được bọc `MappingProxyType`, mọi `list` thành `tuple`, JSON hỏng fallback an toàn về `{}`/`()`.
- `secret_ciphertext`, `oauth_refresh_ciphertext`, `token_ciphertext` gắn `repr=False`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_snapshot_records.py`
- Passed: `2/2` (`test_L1_snapshot_records.py`) (`atom.py` 182` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
