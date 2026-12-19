# ATOM: L4a_cli/cli_routing_draft

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl state|draft|version | Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Test File: tests/atoms/test_L4a_cli_routing_draft.py
Verified At: 2026-12-17 09:05

## 1. Trách Nhiệm Nguyên Tử
Nhóm lệnh CLI Agent-First (`nhctl state|draft|version`) phục vụ đọc trạng thái định tuyến, thao tác 14 công cụ trên bản nháp (`draft_*`), kiểm chứng/mô phỏng/so sánh/commit/undo và thực thi hàng loạt (`draft apply -f`), bảo đảm `22/22` tool parity (`Rule B7`) với `skills/routing-studio-agent/SKILL.md`:
- `state show [--template <tid>]`: ủy quyền `get_route_state`.
- `draft create [--base-version <v>]` + 13 thao tác trên nháp (`template create|clone|rename|reorder|delete`, `assign`, `client-stage`, `leg add|remove|move|attr|error-script`, `discard`): ủy quyền `draft_ops_engine`.
- `draft validate`, `draft diff`, `draft commit`, `version undo`: ủy quyền `draft_verify_commit`.
- `draft simulate`: kiểm tra `Permission.DRAFT_READ` (`simulate`), quyền sở hữu draft (`require_draft_access(..., mutate=False)`), trạng thái `open`, rồi gọi `routing_selector.simulate`.
- `draft route-policy`: chuyển danh sách JSON sang `set_route_policy` trong draft; `[]` xóa policy của client và request type. Dùng quyền tương đương `assign_template`, không mở rộng bản đồ 22 tool.
- `draft apply -f <plan.json> [--commit] [--summary ...] [--base-version ...]`: thực thi nguyên tử chuỗi `ops` trong một `transaction(conn)` (rollback toàn bộ nếu bất kỳ bước/validate/commit nào lỗi).
- `SKILL_TOOL_CLI_MAP`: ánh xạ đủ `22/22` tool IDs (`get_route_state`, `list_catalog`, `get_leg_stats`, 14 draft tools, 5 verify/commit/undo tools) mà không đăng ký trùng top-level parser `catalog`/`leg` của `cli_catalog`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common_parser) -> None` (re-export qua `__init__.py` với `__all__ = ["register_commands"]`).
- Các subcommand:
  - `nhctl state show [--template/--template-id <tid>]`
  - `nhctl draft create [--base-version <int>]`
  - `nhctl draft template create <draft_id> --name <str> [--id/--template-id <tid>]`
  - `nhctl draft template clone <draft_id> --source/--from-template <src> --name <str> [--new-id/--id/--template-id <id>]`
  - `nhctl draft template rename <draft_id> --id/--template-id/--template <tid> --name <str>`
  - `nhctl draft template reorder <draft_id> --order/--template-ids <t1,t2,...>`
  - `nhctl draft template delete <draft_id> --id/--template-id/--template <tid>`
  - `nhctl draft assign <draft_id> --client/--client-id <cid> --type/--request-type <rt> --template/--template-id <tid|null>`
  - `nhctl draft route-policy <draft_id> --client/--client-id <cid> --type/--request-type <rt> --policies-json '<json-array>'`
  - `nhctl draft client-stage <draft_id> --client/--client-id <cid> [--name/--new-name <str>] [--delete]`
  - `nhctl draft leg add <draft_id> --template/--template-id <tid> --leg/--leg-id <lid> [--pos/--position <int>]`
  - `nhctl draft leg remove <draft_id> --template/--template-id <tid> --leg/--leg-id <lid>`
  - `nhctl draft leg move <draft_id> --template/--template-id <tid> --leg/--leg-id <lid> --pos/--position/--to-index <int>`
  - `nhctl draft leg attr <draft_id> --leg/--leg-id <lid> --attr/--attribute <name> --value/--mode <val> [--expected-revision <int>]`
  - `nhctl draft leg error-script <draft_id> --leg/--leg-id <lid> [--preset <p>] [--rules-json/--rules <json>] [--expected-revision <int>]`
  - `nhctl draft discard <draft_id>`
  - `nhctl draft validate <draft_id>`
  - `nhctl draft simulate <draft_id> [--client/--client-id <cid>] [--template/--template-id <tid>] [--type/--request-type <rt>] [--has-tool] [--context-tokens <int>] [--max-output <int>] [--at-utc <epoch-seconds>] [--failures-json <json>]`
  - `nhctl draft diff <draft_id>`
  - `nhctl draft commit <draft_id> --base-version <int> [--revision/--draft-revision <int>] [--summary <str>]`
  - `nhctl draft apply -f/--file <plan.json> [--commit] [--summary <str>] [--base-version <int>]`
  - `nhctl version undo [--target-version <int>]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `with closing(open_cli_db()) as conn:`, `read_transaction(conn)` cho `draft simulate`, và `transaction(conn)` cho `draft apply`; không gọi `.commit()`/`.rollback()` trực tiếp (`Rule B6`).
- Dual-Mode Reload: chỉ gọi `notify_daemon_reload()` **sau khi đóng `conn`** trên `draft commit`, `draft apply --commit`, và `version undo` (tuyệt đối không gọi trên dry-run hoặc khi transaction thất bại).
- `--policies-json` bắt buộc là JSON array; policy chi tiết do domain kiểm tra. `--at-utc` phải là số giây UTC hữu hạn, chuyển được bằng `datetime.fromtimestamp`; bỏ trống dùng thời điểm hiện tại.
- Exit Codes:
  - `0`: thành công (bao gồm `draft validate` khi `valid=False` và `draft simulate` khi kết quả routing là 403/422/503).
  - `2`: lỗi validation/JSON (`plan.json` sai cấu trúc/JSON, `--rules-json` lỗi, `--failures-json` lỗi, `TEXT_TOOL` gán `null`, `commit` sai rule).
  - `3`: không tìm thấy (`draft_id`, `template`, `leg`, `client`, `version`, hoặc file `-f <plan.json>` không tồn tại).
  - `4`: conflict (`base_version` lệch, `draft_revision` thiếu/lệch ở `external_agent`/`internal_assistant`, `entity_revision` lệch, draft không ở trạng thái `open`, xóa template đang được gán).
  - `5`: RBAC (`proxy_client` bị chặn toàn bộ; `internal_assistant` bị chặn `draft commit`, `draft apply --commit`, `version undo`; `external_agent` bị chặn sửa/xem draft của chủ sở hữu khác).

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `python -m pytest -q tests/atoms/test_L4a_cli_routing_draft.py tests/atoms/test_L4a_cli_routing_draft_handlers.py tests/atoms/test_L4b_http_routing_sim.py tests/atoms/test_L4b_http_routing_drafts.py`
- Passed: `9/9` (`test_L4a_cli_routing_draft.py`) PASS (`atom.py`: `233` lines); nhóm CLI/HTTP trên đạt `15/15`.
- Phủ thêm: parse JSON/list, xóa bằng `[]`, quyền sở hữu draft, revision, lệnh gợi ý validate/diff, không reload khi chỉ staging, schema giữ 22 tool, giờ mô phỏng tại biên cửa sổ và timestamp không hợp lệ.
- Guard: `python -m pytest -q tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'` đạt `9 passed, 1 deselected` (2026-12-17); B10 loại khỏi lần kiểm do phiên tích hợp đang sửa UI.
- Chưa verify: Tương tác với Daemon live `L4b_http` (kiểm bằng `httpx.MockTransport`).
