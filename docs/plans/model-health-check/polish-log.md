# Kiểm tra ba bản nháp

Ngày: 2026-12-22. Đây là prototype độc lập, không phải tính năng đã triển khai.

## Phạm vi chung

- Test model theo leg: danh sách model lấy từ provider; từng kết quả độc lập, không đổi model của leg.
- Test dây: chỉ test model hiệu lực của từng leg, giữ thứ tự dây, không thay thế bằng test mọi model.
- Mọi số liệu, tên và kết quả trong HTML là dữ liệu minh họa; các nút chỉ mô phỏng, không gọi upstream.

## Ba phương án

1. Inspector: giữ workflow Routing Studio, thêm danh sách kết quả model trong Inspector; kết quả test dây trên vùng dây. Đề xuất vì ít đổi IA nhất.
2. Báo cáo tuần tự: kết quả từng leg thành hàng, ưu tiên rà soát toàn dây và lỗi; mở rộng chi tiết theo leg.
3. Test Lab: hai chế độ riêng trong vùng làm việc rộng, phù hợp chạy nhiều lần và đọc bảng dài; thay đổi IA lớn hơn.

## Kiểm chứng đã làm

- Playwright 1.58.2 chụp desktop 1440×900 và mobile 375×900 cho cả ba bản.
- Cả sáu trường hợp không tràn ngang document và không có pageerror.
- Click thử nút test model hướng 1, mở chi tiết hướng 2, chuyển chế độ và chạy mô phỏng hướng 3 thành công.
- Sửa hai thông báo mô phỏng còn tiếng Trung ở hướng 3 sang tiếng Việt.
- Đã tham khảo Modern Web Guidance cho bảng, progress và accessibility. Chưa audit đầy đủ mọi điều khoản accessibility.

## Giới hạn

Cầu đọc ảnh modlens lỗi ở mọi provider được cấu hình, còn view_image không có execution environment. Vì vậy chưa hoàn tất vòng đánh giá hình ảnh bằng mắt; không khẳng định đã polish thị giác đầy đủ. Screenshot được giữ để người dùng xem và chọn hướng. Không gửi request thật, không đổi DB/catalog/routing và không sửa production source.

## Bước tiếp theo

Người dùng đã chọn **Hướng 1 — Inspector (Đề xuất)**. Quyết định nằm trong [direction-approved.md](direction-approved.md); hành vi, concurrency, timeout, credential selection, draft/live, hủy, giới hạn và pha triển khai nằm trong [IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md). Chưa triển khai production hoặc gọi upstream thật. Các mặc định kỹ thuật trong kế hoạch là đề xuất cho P0 xác minh.
