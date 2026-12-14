# ATOM: L4a_cli/cli_routing_draft_chains

Status: APPROVED

Time-lock extension: hook add/update accepts `--mode allow|block` and `--time-windows-json` with unchanged JSON envelopes and validation exit `2`.
Layer: L4a_cli
Tx: owner
CLI: nhctl draft hook|subchain | Tool: none
Test File: tests/atoms/test_L4a_cli_routing_draft_chains.py
Verified At: 2026-12-14 00:22 +07:00
Passed: 4/4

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
- `nhctl draft hook add|update` hỗ trợ `--hook-type cache_hit_guard` mà không cần cờ cấu hình riêng. Có thể đặt tên bằng `--label` như các hook khác.
- `atom.py <= 250` dòng (`Rule B1`), `Tx: owner` (`Rule B6`).
- `_cmd_hook_update` chỉ truyền các tham số khác `None` cho `draft_ops_engine.update_hook` nhằm bảo toàn sentinel `_UNSET` cho trường bị bỏ qua.
- JSON sai ở `--headers-json` trả `CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", ...)` (exit `2`).
- Vòng lặp sub-chain / `to_index` ngoài biên trả exit `2`; hook/sub-template không tồn tại trả exit `3` hoặc `2`.

## 4. Kết Quả Kiểm Chứng
- `draft hook add --hook-type cache_hit_guard` từng trả exit `2`. Sau sửa, 4/4 ca đạt qua `run_cli`, gồm thêm hook, đổi sang `set_headers` rồi chuyển về và giữ nhãn. Không gọi daemon thật.

### Lịch sử `time_lock`
- RED: new CLI regression failed with unrecognized `--mode` / `--time-windows-json` before implementation.
- GREEN: focused five-file configuration suite `59 passed` in `34.97s`, including `3/3` CLI cases; `atom.py` 213 lines.
- Covers add/update flags, omitted update fields, overnight windows and invalid JSON/mode/empty/missing windows exit `2`. Final architecture integration is owned by the lead; no daemon restart or live mutation.
