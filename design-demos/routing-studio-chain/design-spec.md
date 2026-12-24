# Design spec — Routing Studio chain card

## Mục tiêu

Làm gọn vùng đầu của một dây trong Routing Studio để người dùng thấy ngay tên dây,
trạng thái leg và hành động chính. Việc kiểm tra dùng nguồn cấu hình đang hiển thị
(draft nếu đang có draft, ngược lại live), nên không cần một select nguồn riêng.

## Nội dung thật phải giữ

- Tên dây: `hermes`
- Tóm tắt: `8 leg · 1 dây con · 1 leg tắt`
- Hành động chính: kiểm tra dây
- Tùy chọn phụ: chỉ khi cần mới gọi leg/provider đang tắt
- Các thẻ leg vẫn hiển thị đúng thứ tự và trạng thái hiện có

## Ràng buộc

- Không hiển thị câu hướng dẫn về thứ tự đọc/fallback.
- Không dùng select kéo dài toàn vùng cho nguồn kiểm tra.
- Nguồn được thể hiện như trạng thái ngữ cảnh, không phải một lựa chọn phải suy nghĩ.
- Tất cả control có vùng chạm tối thiểu 44px; label tối thiểu 12px, nội dung tối thiểu 14px.
- Dùng palette/tokens hiện có của `ui`, không tạo API mới trong bản prototype.
