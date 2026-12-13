# ATOM: L1_persistence/snapshot_records

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_snapshot_records.py
Verified At: 2026-12-13 18:23

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa các dataclass bất biến sâu (`SnapshotCredential`, `SnapshotProvider`, `SnapshotLeg`, `SnapshotTemplate`, `SnapshotClient`, `RoutingSnapshot`) cùng bộ đóng băng JSON (`_freeze_value`, `_parse_json_frozen`, `freeze_template_item`, `_empty_snapshot`). Được gọi bởi `L1_persistence/snapshot_ram_cache`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `_EMPTY_MAP`, `SnapshotCredential`, `SnapshotProvider`, `SnapshotLeg` (`error_script: Mapping[str, Any]`), `SnapshotTemplate`, `SnapshotClient`, `RoutingSnapshot`, `_freeze_value`, `_parse_json_frozen`, `_empty_snapshot`, `freeze_template_item`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `SnapshotClient` bổ sung `continuity_override` (`Mapping` bất biến hoặc `None` khi kế thừa) và `continuity_revision` (chuỗi). Hai trường có mặc định để giữ tương thích với caller khởi tạo trực tiếp.
- Mọi `dict` lồng nhau được bọc `MappingProxyType`, mọi `list` thành `tuple`, JSON hỏng fallback an toàn về `{}`/`()`.
- `freeze_template_item` đặt `"type": "hook"` sau `**cfg` (`{**cfg, "type": "hook"}`) để `config_json` lỗi không thể ghi đè `"type"`.
- `secret_ciphertext`, `oauth_refresh_ciphertext`, `token_ciphertext` gắn `repr=False`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_snapshot_records.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `5/5` (`test_L1_snapshot_records.py`)
