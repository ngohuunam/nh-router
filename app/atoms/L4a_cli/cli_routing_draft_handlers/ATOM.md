# ATOM: L4a_cli/cli_routing_draft_handlers

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl state|draft|version | Tool: none
Test File: tests/atoms/test_L4a_cli_routing_draft_handlers.py
Verified At: 2026-12-17 09:05

## 1. Trách Nhiệm Nguyên Tử
Các handler thực thi cho `nhctl state show`, `draft create`, 13 thao tác nháp (`_cmd_draft_op`), `draft validate`, `draft simulate`, `draft diff`, `draft commit`, `draft apply -f`, `version undo`, cùng `_DRAFT_OP_KEYS`, `_parse_json_arg`, và helper `_add`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_DRAFT_OP_KEYS`, `_parse_json_arg`, `_add`
- `set_route_policy` lấy `client`, `request_type`, `policies`; handler parse `--policies-json` thành list trước khi chuyển cho domain, sau đó gợi ý `draft validate` và `draft diff`.
- `_cmd_state_show`, `_cmd_draft_create`, `_cmd_draft_op`, `_cmd_draft_validate`, `_cmd_draft_simulate`, `_cmd_draft_diff`, `_cmd_draft_commit`, `_cmd_draft_apply`, `_cmd_version_undo`
- `_cmd_draft_simulate` chuyển tiếp thời điểm `at_utc` từ CLI xuống `routing_selector.simulate`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `read_transaction(conn)` cho `draft simulate`, `transaction(conn)` nguyên tử cho `draft apply` (rollback toàn bộ nếu có bước fail).
- Chỉ gọi `notify_daemon_reload()` sau khi đóng `conn` trên `commit` / `undo` / `apply --commit`.

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L4a_cli_routing_draft_handlers.py`
- Passed: `2/2` PASS (`atom.py`: `250` lines); kiểm chứng luồng route-policy và at_utc qua `tests/atoms/test_L4a_cli_routing_draft.py` đạt `9/9`.
