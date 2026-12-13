# ATOM: L4a_cli/cli_catalog

Status: APPROVED
Layer: L4a_cli
Tx: none
CLI: nhctl catalog|provider|leg|key | Tool: list_catalog, get_leg_stats
Test File: tests/atoms/test_L4a_cli_catalog.py
Verified At: 2026-12-11

## 1. Trách Nhiệm Nguyên Tử
Đăng ký parser CLI cho danh mục nhà cung cấp (`provider`), nút định tuyến (`leg`), và thông tin xác thực (`key`) cùng tra cứu `catalog list` & `leg stats`, ủy quyền handler cho `cli_catalog_providers` và `cli_catalog_legs_keys`:
- `catalog list`: ủy quyền `L2_domain/draft_ops_engine.list_catalog(conn, ctx=ctx)` (bí mật luôn masked).
- `provider list|add|update|delete|probe`: CRUD provider kèm pre-check SSRF `validate_provider_base_url`, kiểm chứng `protocol_capabilities_json` trực tiếp qua `make_catalog_caps_validator` gọi `protocol_bridge.validate_capability_layers(..., strict_config=True)` & `resolve_capabilities(..., strict_config=True)`, và probe `/models` + tùy chọn `balance_api_path`.
- `leg list|add|update|delete|stats`: CRUD leg kèm kiểm tra bounds & `protocol_capabilities_json`, và thống kê `draft_ops_engine.get_leg_stats`.
- `key add|test|reveal|delete`: thêm secret mã hóa AEAD, kiểm thử kết nối `/models` an toàn SSRF (`follow_redirects=False`), giải mã `reveal --confirmed` có audit log `key_reveal_logs`, và xóa credential.
- Kích hoạt Dual-Mode `notify_daemon_reload()` hậu commit trên mọi thao tác ghi DB.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `register_commands(subparsers, common_parser) -> None`
- Các subcommand (đăng ký qua `set_defaults(handler=..., command_name=...)`, nhận `(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult`):
  - `nhctl catalog list`: trả `list_catalog(conn, ctx=ctx)`.
  - `nhctl provider list|add|update|delete|probe`: quản lý provider và probe `/models` + tùy chọn `balance_api_path`.
  - `nhctl leg list|add|update|delete|stats`: quản lý leg và xem thống kê `get_leg_stats`.
  - `nhctl key add|test|reveal|delete`: quản lý credential, kiểm thử `/models` và giải mã `reveal --confirmed`.
- Tất cả dữ liệu trả về nằm trong `CliResult.data` cho `cli_runtime` đóng gói JSON envelope.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `with closing(open_cli_db()) as conn:` và `with transaction(conn) as tx:` (hoặc `read_transaction(conn)` cho thao tác đọc); không tự `.commit()`/`.rollback()`; giải phóng DB lock trước khi gọi HTTP probe hoặc `notify_daemon_reload()`.
- RBAC: `CATALOG_MUTATE` bắt buộc cho `provider add|update|delete|probe`, `leg add|update|delete`, `key add|delete`; `KEY_REVEAL` + `--confirm`/`--confirmed` bắt buộc cho `key reveal`; `CATALOG_READ`/`LEG_STATS_READ` cho các lệnh đọc và `key test` (vi phạm -> exit `5`).
- SSRF & Mạng: `provider add|update` pre-check `validate_provider_base_url(..., resolve_dns=False)` -> exit `6` nếu bị SSRF Guard chặn; `provider probe` & `key test` dùng `urlsplit`/`urlunsplit` giữ nguyên query string sau `/models` (`/v1/models` hoặc `/v1beta/models`), gọi `validate_outbound_url(..., resolve_dns=True)` + `httpx.Client(follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS)` -> SSRF, timeout, lỗi transport hoặc HTTP `>= 300` (bao gồm 3xx redirect và 4xx/5xx) trả exit `6`; khi `provider probe` gặp `(CliCommandError, SsrfBlockedError)` luôn cập nhật `last_ping_status="error"` trước khi re-raise; `protocol="other"` ưu tiên `protocol_capabilities.origin_protocol`; `balance_api_path` chỉ gửi auth headers khi cùng `(scheme, netloc)` với `base_url` và bỏ qua `bool` khi đọc số dư; toàn bộ lỗi được lọc qua `redact_secrets`.
- Validation (`--timeout <= 0`, `protocol_capabilities_json` sai khóa hoặc sai `origin_protocol`, JSON lỗi, bounds sai, thiếu flag update, thiếu `--confirmed`) -> exit `2`; không tìm thấy ID -> exit `3`; xung đột xóa provider còn leg / xóa leg nằm trong `template_legs` / trùng tên -> exit `4`.

- `provider add|create|update` đăng ký cặp cờ loại trừ nhau `--buffered-stream-recovery` / `--no-buffered-stream-recovery`; default `None` trên cả create/update. Không truyền cờ thì update giữ cấu hình, create giữ absent (false). Handler gộp vào `extra.buffered_stream_recovery` và vẫn hỗ trợ `--extra-json`.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command từ repo root `D:/Code/nh-router`: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog.py tests/atoms/test_L4a_cli_catalog_providers.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `10/10` (`test_L4a_cli_catalog.py`) và `9/9` (`test_L4a_cli_catalog_providers.py`, 2026-12-11); `atom.py`: `210` lines.
- RED trước sửa production: parser từ chối cờ recovery; GREEN phủ parser/handler create/update, cờ âm lưu false và omission giữ cấu hình.
- Chưa verify: Daemon/DB live; B10 loại khỏi lệnh vì UI do agent khác phụ trách.
