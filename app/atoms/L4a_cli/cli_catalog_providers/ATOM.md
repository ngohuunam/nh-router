# ATOM: L4a_cli/cli_catalog_providers

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl catalog|provider | Tool: list_catalog
Test File: tests/atoms/test_L4a_cli_catalog_providers.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Các helper phân tích cờ/JSON/HTTP (`_parse_bool`, `_parse_json`, `_collect`, `_http_get_json`) và handler lệnh CLI cho `catalog list` và `provider list|add|update|delete|probe`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_parse_bool`, `_parse_json`, `_collect`, `_http_get_json`
- `_cmd_catalog_list`, `_cmd_provider_list`, `_cmd_provider_add`, `_cmd_provider_update`, `_cmd_provider_delete`, `_cmd_provider_probe`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `with closing(open_cli_db()) as conn:` và `transaction(conn)` / `read_transaction(conn)`.
- `provider probe` giải phóng DB lock trước khi gọi HTTP SSRF-safe (`follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS`, `trust_env=False`), cập nhật `last_ping_status="error"` khi lỗi và gọi `notify_daemon_reload()` khi thành công.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_providers.py`
- Passed: `2/2` PASS (`atom.py`: `239` lines)
