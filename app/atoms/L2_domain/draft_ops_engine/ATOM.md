# ATOM: L2_domain/draft_ops_engine

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl state show, nhctl catalog list, nhctl leg stats, nhctl draft create|template|assign|client-stage|leg|discard
Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft
Test File: tests/atoms/test_L2_draft_ops_engine.py
Verified At: 2026-11-23 00:25

## 1. Trách Nhiệm Nguyên Tử
Triển khai Control Plane đọc trạng thái (`get_route_state`, `list_catalog`, `get_leg_stats`) và 14 thao tác chỉnh sửa trên bản nháp (`create_draft`..`discard_draft` + `apply_draft_op`), hỗ trợ đầy đủ dual aliases giữa Web UI (`ui/src/`) và Agent CLI (`SKILL.md`), thực thi phân quyền `principal_auth`, và bọc mọi ghi SQLite trong `sqlite_tx.transaction()`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu tường minh trong `__init__.py` (`__all__`):
- **Exceptions:** Re-export `RoutingRepoError`, `RoutingNotFoundError`, `RoutingConflictError` (và `DraftOpsError = RoutingRepoError`).
- **Read Functions (3):**
  - `get_route_state(conn, template_id=None, *, template=None, ctx=None) -> dict[str, Any]`
  - `list_catalog(conn, ctx=None) -> dict[str, Any]`
  - `get_leg_stats(conn, leg_id, window_seconds=86400, *, window=None, ctx=None, now=None) -> dict[str, Any]`
- **Draft Functions (14 + 1 dispatcher):**
  - `create_draft`, `create_template`, `clone_template`, `rename_template`, `reorder_templates`, `delete_template`, `assign_template`, `stage_client_changes`, `add_leg`, `remove_leg`, `move_leg`, `set_attribute`, `set_error_script`, `discard_draft`, `apply_draft_op`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- **Bảo mật dữ liệu đọc:** `get_route_state` và `list_catalog` không bao giờ trả về plaintext token, `token_hash`, `token_ciphertext`, `secret_ciphertext`, hay `oauth_refresh_ciphertext`.
- **Auth & Draft Ownership:** Mọi thao tác đọc kiểm tra `Permission` nếu `ctx` khác `None`; mọi thao tác nháp kiểm tra `require_tool_permission` và `require_draft_access(..., mutate=True)`.
- **Dual Aliases:**
  - `clone_template`: `from_template`/`source`, `new_id`/`id`/`template_id` (tự sinh nếu bỏ trống), trả `{draft_id, draft_revision, template, template_id}`.
  - `assign_template`: `client_id`/`client`, `type`/`request_type`, `template`/`template_id` (chặn client tắt/đã xóa với `409`, chặn `TEXT_TOOL=None` với `400`, cho phép `VISION/IMAGE/VIDEO=None`, khởi tạo client mới từ DB).
  - `set_attribute`: `attr`/`attribute`, `value`/`mode`, `max_context`→`allow_context_up_to`, `max_output`→`allow_output_up_to`, `time_window`→`time_windows`, giữ `base_entity_revision`, cho phép stage giá trị vượt trần để `validate_draft()` bắt.
  - `set_error_script`: parse/normalize/validate `rules`/`rules_json` TRƯỚC khi tra cứu leg (lỗi cú pháp trên leg thiếu trả `RoutingRepoError` 400/exit 2), ghi cả `error_script_preset` lẫn `error_script` vào `fields`.
- **Tx Boundary (`Rule B6`):** Dùng `sqlite_tx.read_transaction` / `sqlite_tx.transaction` (hỗ trợ cả `Connection` và `DbPath`), không gọi `.commit()`/`.rollback()` trực tiếp.
- **`get_leg_stats` window validation:** `_parse_window` chỉ chấp nhận `int > 0` (không phải `bool`/`float`, tránh `Infinity`/`NaN` gây `500`) hoặc chuỗi `(\d+)([smhd]?)` có giá trị `> 0`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_draft_ops_engine.py tests/atoms/test_arch_guard.py`
- Passed: `6/6` (`test_L2_draft_ops_engine.py`) + `10/10` (`test_arch_guard.py`) = `16/16` PASS (`2026-11-23`, `atom.py` = 70 dòng)
- Chưa verify: Tích hợp CLI (`L4a_cli`) và HTTP (`L4b_http`).
