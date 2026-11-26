# ATOM: L4a_cli/cli_catalog_legs_keys

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl leg|key | Tool: get_leg_stats
Test File: tests/atoms/test_L4a_cli_catalog_legs_keys.py
Verified At: 2026-11-25 22:06

## 1. Trách Nhiệm Nguyên Tử
Handler lệnh CLI cho quản trị nút định tuyến (`leg list|add|update|delete|stats`) và thông tin xác thực (`key add|update|test|reveal|delete`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_cmd_leg_list`, `_cmd_leg_add`, `_cmd_leg_update`, `_cmd_leg_delete`, `_cmd_leg_stats`
- `_cmd_key_add`, `_cmd_key_update`, `_cmd_key_test`, `_cmd_key_reveal`, `_cmd_key_delete`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `transaction(conn)` / `read_transaction(conn)`; kiểm tra `protocol_capabilities` qua `make_catalog_caps_validator`; chuẩn hóa `--error-script-json` qua `normalize_cli_leg_error_script`.
- `leg update` đồng bộ `allow_context_up_to` / `allow_output_up_to` khi sửa `max_context` / `max_output` mà không truyền cờ `allow_*` tương ứng, và đồng bộ `supported: True` từ `capabilities_json` vào `catalog_capabilities` khi thiếu cờ `--catalog-capabilities-json` (parity với `PATCH /api/legs/{leg_id}`).
- `key test` và `key update` yêu cầu RBAC `CATALOG_MUTATE`; `key reveal` yêu cầu RBAC `KEY_REVEAL` và `--confirmed`; mọi lỗi bí mật đều đi qua `redact_secrets()`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_legs_keys.py`
- Passed: `6/6` PASS (`atom.py`: `243` lines)
