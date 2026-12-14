# ATOM: L2_domain/cache_hit_guard

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_cache_hit_guard.py
Verified At: 2026-12-14 00:26 +07:00
Passed: 7/7

## Hợp đồng

`CacheHitGuard` xác định bộ đếm trong RAM theo DB, client, template gốc, leg và nhóm ID hook. `reason()` chỉ đọc. `record_cache_usage` nhận một kết quả hoàn tất có số token hợp lệ, cập nhật một lần cho mỗi đích có hook trong đường định tuyến. Không giữ nội dung, secret hoặc dữ liệu session. Cô lập giữa các client và dây, đồng bộ bằng khóa, giới hạn 4096 đích.

Hai cửa sổ độc lập tính tổng cached trên tổng input của leg. Chặn nếu đủ 5 mẫu dưới 30% hoặc 8 mẫu dưới 40%. Mỗi quy tắc xóa cửa sổ và bộ đếm sau 8 hoặc 10 kết quả liên tiếp trên 50% của cùng client trên dây, kể cả fallback khi bị khóa. Không có usage hợp lệ thì bỏ qua. Không đọc log quá khứ vì cached không xác định có thể đã chuyển thành 0.

## Kiểm thử

Trước triển khai, thiếu `CacheHitGuard` và 3 ca tích hợp vẫn chọn A dù đủ mẫu. Sau triển khai, `python -m pytest -q tests/atoms/test_L2_cache_hit_guard.py tests/integration/test_cache_hit_guard.py` đạt 7 ca atom và 4 ca tích hợp với SQLite tạm, JSON và hai chế độ SSE qua MockTransport. Chưa thử trên upstream thật.
