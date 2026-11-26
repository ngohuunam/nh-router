# ATOM: L4a_cli/cli_routing_draft_chains

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl draft hook|subchain | Tool: none
Test File: tests/atoms/test_L4a_cli_routing_draft_chains.py
Verified At: 2026-11-25 21:40

## 1. Trách Nhiệm Nguyên Tử
Đăng ký parser và handler CLI cho các thao tác chỉnh sửa chuỗi con (composable sub-chains) và nút hook trong bản nháp định tuyến:
- `nhctl draft hook add|update|move|remove <draft_id>`
- `nhctl draft subchain add|move|remove <draft_id>`

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_chain_commands(dr, common, pcls) -> None`
- `_cmd_hook_add`, `_cmd_hook_update`, `_cmd_hook_move`, `_cmd_hook_remove`
- `_cmd_subchain_add`, `_cmd_subchain_move`, `_cmd_subchain_remove`
- `_parse_opt_json(raw, flag) -> Any`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 250` dòng (`Rule B1`), `Tx: owner` (`Rule B6`).
- `_cmd_hook_update` chỉ truyền các tham số khác `None` cho `draft_ops_engine.update_hook` nhằm bảo toàn sentinel `_UNSET` cho trường bị bỏ qua.
- JSON sai ở `--headers-json` trả `CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", ...)` (exit `2`).
- Vòng lặp sub-chain / `to_index` ngoài biên trả exit `2`; hook/sub-template không tồn tại trả exit `3` hoặc `2`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_routing_draft_chains.py`
- Passed: `2/2` PASS (`atom.py`: `207` lines)
