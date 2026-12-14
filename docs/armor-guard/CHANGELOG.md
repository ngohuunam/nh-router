# Nhật ký thay đổi

## Unreleased

- Bổ sung tài liệu thiết kế NH Harness Armor cho NH Router: kiến trúc, rà soát prompt system/user bằng tiếng Việt, tiếng Anh và tiếng Trung (giản thể/phồn thể), cùng biến thể pattern. Mặc định vận hành được chốt là log-only; warn/block chỉ bật tường minh theo cấu hình. Xem [SPEC.md](SPEC.md) và [README.md](README.md).
- Trạng thái: mới ở mức thiết kế/tài liệu; chưa triển khai code và chưa chạy kiểm thử runtime.
- Kế hoạch kiểm thử trong SPEC bao gồm mẫu jailbreak/armor-breaking dương tính trên prompt system và user bằng tiếng Việt, tiếng Anh, tiếng Trung giản thể/phồn thể và nhiều biến thể; kiểm tra mẫu âm gồm yêu cầu lập trình thông thường để đánh giá false positive; xác nhận hành vi block/log/warn theo cấu hình.
