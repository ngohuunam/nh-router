# ATOM: L4a_cli/cli_catalog_legs_keys

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl leg|key | Tool: get_leg_stats
Test File: tests/atoms/test_L4a_cli_catalog_legs_keys.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Handler lệnh CLI cho quản trị nút định tuyến (`leg list|add|update|delete|stats`) và thông tin xác thực (`key add|test|reveal|delete`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_cmd_leg_list`, `_cmd_leg_add`, `_cmd_leg_update`, `_cmd_leg_delete`, `_cmd_leg_stats`
- `_cmd_key_add`, `_cmd_key_test`, `_cmd_key_reveal`, `_cmd_key_delete`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `transaction(conn)` / `read_transaction(conn)`; kiểm tra `protocol_capabilities` qua `make_catalog_caps_validator`.
- `key reveal` yêu cầu RBAC `KEY_REVEAL` và `--confirmed`; mọi lỗi bí mật đều đi qua `redact_secrets()`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_legs_keys.py`
- Passed: `2/2` PASS (`atom.py`: `198` lines)
