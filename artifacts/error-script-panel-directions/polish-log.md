# Nhật ký kiểm tra bản mẫu

## Vòng 1
- A/C vượt viewport 12px: chỉnh trần chiều cao trừ đủ padding, cho phần thân co lại, giữ header/footer không co.
- Thanh thư viện nhiều control: giới hạn ô tên, cho wrap khi hẹp; footer cho ghi chú xuống dòng riêng.
- B/C dùng hai kiến trúc khác A: B chỉ hiện lớp đang chọn, C giữ Rule Tester bên cạnh. Mobile chuyển về một cột.

## Vòng 2 — theo góp ý về chọn kịch bản
- Gỡ segmented `Chuẩn / Kiên trì / Dừng ngay` khỏi toolbar.
- Gộp ba lựa chọn dựng sẵn, bản đang chỉnh và các kịch bản người dùng lưu vào một `<select>` có nhóm. Nút mặc định vẫn là lệnh riêng vì nó đặt hành vi cho leg tạo sau này.
- Trạng thái “đang dùng/đang chỉnh sửa” hiển thị cạnh select; lưu tên sẽ đưa cấu hình hiện tại vào đúng nhóm trong bộ chọn.
- A/B/C đều kế thừa cùng selector; khác biệt chỉ ở cách trình bày lớp lỗi, inspector và tester.

Ảnh desktop và mobile được tạo bằng Playwright + Chrome cài sẵn. Script kiểm JS, tràn ngang và tương tác chip/tham số/custom rule/chọn preset/lưu rồi nạp kịch bản giả lập; `qa.json` ghi kết quả. Chưa kiểm screen reader hay nghiệm thu sản phẩm thật. Tất cả thao tác lưu chỉ tồn tại trong trang mẫu, không ghi production.