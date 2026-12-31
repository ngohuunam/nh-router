# Chống trùng câu thay thế trong Provider

Mục tiêu: khi quy tắc có `deduplicate: true`, loại bỏ câu cũ và chỉ giữ một câu đích trong toàn bộ phạm vi đã chọn của một request. Không biến câu trích dẫn trong assistant, tool, reasoning hay ngoài scope thành chỉ dẫn.

## Approaches

- Bỏ qua khi thấy câu đích: còn chỉ dẫn cũ mâu thuẫn, không dùng.
- Thay tất cả như trước: tạo nhiều bản sao; vẫn dùng cho quy tắc cũ và `false` để không vô tình xóa từ khóa lặp hợp lệ.
- Chọn bật riêng theo quy tắc: ưu tiên vị trí câu đích đầu tiên đã có, kể cả khi nằm sau câu cũ ở message khác. Nếu chưa có thì thay lần đầu, xóa các lần còn lại. Chỉ có câu đích lặp cũng gộp; cả hai vắng mặt thì không chèn. Đích rỗng chỉ xóa câu cũ.

## Phạm vi

Giữ thứ tự rule và thứ tự duyệt giao thức hiện có. So khớp literal không chồng lấn trong từng text block, không nối ranh giới block. Với chuỗi lồng nhau ưu tiên khớp dài tại cùng vị trí. Giữ cache_control, giới hạn và payload gốc. Đếm các lần thay/xóa theo ID, không log văn bản. Không ghi catalog live, đổi định tuyến, thêm phụ thuộc hoặc tự kích hoạt trên cấu hình hiện hữu.
