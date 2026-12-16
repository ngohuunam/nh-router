# ATOM: L2_domain/stream_migration

Status: IMPLEMENTED
Layer: L2_domain
Tx: none
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L2_stream_migration.py
Verified At: 2026-12-16 Asia/Saigon
Passed: `119/119` trong cụm 7 file byte-policy/migration/buffered/bridge/telemetry (tập con của 174 ca PASS ở lần chạy tích hợp). Preview khớp runtime; policy tường minh4096 giữ nguyên. Chờ B10 trên cây tích hợp sạch sau đồng bộ version UI; chưa rollout.

P10 dùng chung phép tính từng tuyến cho `effective_streams` và `stream_preview`. `provider_stream_notice` bổ sung cảnh báo vào phản hồi ghi provider khi có trường cũ, giữ nguyên dữ liệu đầu vào.

Từ 0.8.36, preview hồ sơ đệm và cờ provider cùng mặc định `DEFAULT_BUFFER_MAX_BYTES` (256 MiB). Policy quản trị có byte cap tường minh giữ giá trị đã khai báo; direct vẫn `max_bytes=None`.

`plan_migration` chỉ đề xuất chuyển hồ sơ bật riêng chưa có `stream` và có provider bật đệm. Giữ nguyên hồ sơ kế thừa, tắt, đã chuyển và các policy quản trị có thể áp dụng. `compare_streams` đối chiếu theo provider và leg, gồm nguồn, thời gian, lượt, byte và cách xử lý lỗi credential. Không truy vấn credential hoặc thay đổi dữ liệu.
