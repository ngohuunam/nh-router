# Nhật ký đánh bóng Inspector

## Vòng 1 — sửa nội dung và nguồn hiển thị

- Hướng A/B/C: ba bộ khung khác nhau và tương tác hoạt động trong trình duyệt; bố cục ban đầu dùng dữ liệu WorkBuddy, ID key khác ảnh và số Context/Output không có nguồn.
- Đã đổi cùng một bộ nội dung sang `dsh` / `OPENMINDHDS-1` / `OpenMinds` / `gpt-6.1-sol` / `dsh-2201` cho cả ba hướng.
- Đã đổi trạng thái cổng thành TEXT/TOOL/VISION Allow, IMAGE/VIDEO Block; bỏ số Context/Output tự điền và chỉ dẫn sang Providers.
- Đã đưa palette mẫu về màu sáng từ token dự án.

## Vòng 2 — nhìn lại ảnh trình bày

- Hướng A: cảnh báo key bị lồng thành hai khung viền. Đã bỏ wrapper thừa.
- Hướng B: phần Chẩn đoán phải đọc được cảnh báo key cùng hành động; giữ nguyên trong tab đó.
- Hướng C: mở toàn bộ disclosure tạo trang cuộn dài, nhưng chỉ nhóm đang mở mới chiếm chỗ; đây là đánh đổi chủ đích của hướng C.
- Đã thay logic xác minh disclosure khớp nhãn `Key & chẩn đoán` và thêm viewport 320px cùng viewport chạm 390px.

## Kết quả xem trước

- `overview.png` tổng hợp ba bản ở cùng kích thước.
- `dir-a.png`, `dir-b.png`, `dir-c.png` là ảnh chụp riêng.
- `dir-c-open.png` cho thấy disclosure khi mở đầy đủ; `dir-b-diag.png` cho thấy tab Chẩn đoán.
- Đã chạy lại `verify.cjs` sau vòng 2: cả ba hướng không tràn ngang, không có lỗi JavaScript trong các ca kiểm tra; đạt kiểm tra tương tác tab bằng bàn phím, disclosure, switch toàn hệ thống/dây, cổng, dialog Escape. Ở viewport cảm ứng 390px, các nút switch/select/segmented đều cao ít nhất 44px.
- Kiểm tra lint tự động bỏ qua vì thiếu Python Playwright; kiểm tra trình duyệt dùng Chromium local qua Node Playwright.
