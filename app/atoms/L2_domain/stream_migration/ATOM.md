# ATOM: L2_domain/stream_migration

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L2_stream_migration.py
Verified At: 2026-12-14 08:04 Asia/Saigon
Passed: 7/7 (P10, ngoại tuyến, chưa triển khai live)

P10 dùng chung phép tính từng tuyến cho `effective_streams` và `stream_preview`. `provider_stream_notice` bổ sung cảnh báo vào phản hồi ghi provider khi có trường cũ, giữ nguyên dữ liệu đầu vào.

`plan_migration` chỉ đề xuất chuyển hồ sơ bật riêng chưa có `stream` và có provider bật đệm. Giữ nguyên hồ sơ kế thừa, tắt, đã chuyển và các policy quản trị có thể áp dụng. `compare_streams` đối chiếu theo provider và leg, gồm nguồn, thời gian, lượt, byte và cách xử lý lỗi credential. Không truy vấn credential hoặc thay đổi dữ liệu.
