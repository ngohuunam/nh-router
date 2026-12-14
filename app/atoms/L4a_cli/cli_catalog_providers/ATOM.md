# ATOM: L4a_cli/cli_catalog_providers

Status: APPROVED
Layer: L4a_cli
Tx: owner
CLI: nhctl catalog|provider | Tool: list_catalog
Test File: tests/atoms/test_L4a_cli_catalog_providers.py
Verified At: 2026-12-14 08:04 Asia/Saigon

## 1. Trách Nhiệm Nguyên Tử
Các helper phân tích cờ/JSON/HTTP (`_parse_bool`, `_parse_json`, `_collect`, `_http_get_json`) và handler lệnh CLI cho `catalog list` và `provider list|add|update|delete|probe`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- P10 `provider add|create|update` trả `data.provider.legacy_stream_warning` khi còn cấu hình đệm cũ. Không lưu cảnh báo vào danh mục.
- `_parse_bool`, `_parse_json`, `_collect`, `_http_get_json`
- `_cmd_catalog_list`, `_cmd_provider_list`, `_cmd_provider_add`, `_cmd_provider_update`, `_cmd_provider_delete`, `_cmd_provider_probe`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: owner`: dùng `with closing(open_cli_db()) as conn:` và `transaction(conn)` / `read_transaction(conn)`.
- `provider add|update` trả `EXIT_VALIDATION` (`2`, `VALIDATION_ERROR`) cho lỗi validate catalog và lỗi scheme/host của `--base-url` (`blocked_scheme`, `missing_host`, hoặc `--base-url` rỗng/khoảng trắng), trong khi các chặn chính sách bảo mật SSRF (`blocked_ip`, `blocked_host`, `loopback_disabled`, `userinfo_forbidden`, các vector `invalid_url` như `#frag`/`:0`) giữ nguyên `SsrfBlockedError` để trả `EXIT_NETWORK` (`6`).
- `provider probe` giải phóng DB lock trước khi gọi HTTP SSRF-safe (`follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS`, `trust_env=False`), cập nhật `last_ping_status="error"` khi lỗi, trả `EXIT_NETWORK` (`6`) khi bị SSRF block hoặc lỗi mạng, và gọi `notify_daemon_reload()` khi thành công.

- `_collect` ánh xạ `--extra-json` sang `extra` rồi ghi cờ `buffered_stream_recovery` khi khác `None`. Cờ tường minh thắng khóa cùng tên trong JSON, giữ khóa khác; cờ âm lưu bool false. Extra không phải object bị từ chối khi đi cùng cờ; shared L1 kiểm tra bool cho giá trị JSON khi không có cờ.
- `provider add|create|update` không truyền cờ giữ nguyên absent/current; các update extra partial và update field khác không xóa toggle.

## 4. Kết Quả Kiểm Chứng
- Command từ repo root `D:/Code/nh-router`: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_catalog_providers.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `9/9` (P10), gồm cờ cũ, cảnh báo và kiểm tra danh mục sau cập nhật.
- RED trước sửa production: flags chưa đăng ký và JSON non-bool được chấp nhận. GREEN phủ absent/true/false khi create, update preserve/partial merge/explicit false, generic JSON và lỗi validation.
- Chưa kiểm tra daemon/DB live. Kiểm thử cờ dùng DB tạm và mô phỏng `notify_daemon_reload`. B10 chạy riêng.
