# ATOM: L4a_cli/cli_clients

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl client | Tool: none
Test File: tests/atoms/test_L4a_cli_clients.py
Verified At: 2026-12-13 18:30

## 1. Trách Nhiệm Nguyên Tử
Nhóm lệnh CLI quản trị vòng đời client (`list`, `add`, `toggle`, `rotate-token`, `delete`), phân giải `--template` theo ID hoặc tên, bảo vệ RBAC và che token mặc định trong `list`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common_parser) -> None`
- Nhóm `nhctl client continuity` được đăng ký qua [cli_client_continuity](../cli_client_continuity/ATOM.md).
- Các subcommand:
  - `nhctl client list`: trả `{"clients": [...]}` với `token: ""` và `token_masked` đầy đủ (kể cả `ui_admin`).
  - `nhctl client add --name <str> --template <tpl_id_or_name> [--id <cid>]`: trả `{**created_client, daemon_synced, daemon_status}` kèm `token` plaintext một lần.
  - `nhctl client toggle <client_id> --enabled true|false`: trả `{**updated_client, daemon_synced, daemon_status}`.
  - `nhctl client rotate-token <client_id>`: trả `{**rotated_client, daemon_synced, daemon_status}` kèm `token` mới một lần.
  - `nhctl client delete <client_id>`: trả `{"deleted": True, "client_id": <id>, daemon_synced, daemon_status}`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: sử dụng `with closing(open_cli_db()) as conn:` và `transaction(conn)` / `read_transaction(conn)` từ `L1_persistence/sqlite_tx`; không gọi `.commit()`/`.rollback()` trực tiếp (`B6`).
- RBAC: `client list` yêu cầu `CLIENTS_READ_MASKED | CLIENTS_READ_TOKENS` (chặn `proxy_client` -> exit `5`) và luôn gọi `list_clients(rx, None)` để không bao giờ lộ plaintext token trong `list`. Các lệnh ghi (`add`, `toggle`, `rotate-token`, `delete`) yêu cầu `Permission.CLIENT_MUTATE` (non-`ui_admin` -> exit `5`).
- Phân giải `--template`: tra theo `id` trước, sau đó `name` qua `repo_routing_drafts.list_templates(tx)`; không tìm thấy -> `CatalogNotFoundError` (exit `3`).
- `client delete` trên client đang `enabled` hoặc `is_internal` (`cli-assistant`) -> exit `4`; không tìm thấy -> exit `3`.
- Sau khi xóa client và commit SQLite thành công, gỡ `client_owners[client_id]` qua `prune_client_owner(get_settings().ui_users_path, client_id)` trước khi notify Daemon. Tôn trọng `NH_ROUTER_UI_USERS_FILE` / `NH_ROUTER_DATA_DIR`, không suy ra JSON path từ DB path. Xóa bị từ chối không sửa ownership; lỗi `OSError` khi cleanup không làm thất bại thao tác DB đã commit (parity HTTP).
- Dual-Mode: chỉ gọi `notify_daemon_reload()` hậu commit trên `add`/`toggle`/`rotate-token`/`delete`; không gọi trên `list` hoặc khi transaction thất bại.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `python -m pytest -v tests/atoms/test_L4a_cli_clients.py tests/atoms/test_arch_guard.py`
- Passed: `5/5` (`test_L4a_cli_clients.py`) PASS (`atom.py` 154 dòng). B1–B9 PASS. B10 loại vì phiên này có thay đổi UI. Kiểm thử riêng `continuity` tại [cli_client_continuity](../cli_client_continuity/ATOM.md).
- Chưa verify: Tương tác với Daemon live `L4b_http` (kiểm bằng `httpx.MockTransport`).
