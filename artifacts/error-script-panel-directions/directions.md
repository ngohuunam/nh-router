# Thiết kế lại panel Error Script

Trạng thái: bản mẫu, chưa chỉnh component production. Dữ liệu và phản hồi tương tác chỉ minh họa, không ghi catalog/draft/local storage thực. Cả ba bản dùng chung một bộ chọn kịch bản gồm `Chuẩn`, `Kiên trì`, `Dừng ngay`, bản đang chỉnh sửa và các kịch bản người dùng lưu; phần tên/lưu và đặt mặc định nằm cạnh bộ chọn. Khung so sánh 1200×1000; thích ứng mobile. Chủ thể là chuỗi hành động thật, không cần ảnh trang trí hay logo bên ngoài. Màu gốc lấy từ tokens NH Router. Theo Modern Web Guidance: native controls có label, focus-visible, vùng chạm coarse 44px và status cho phản hồi.

## Sáu hướng cân nhắc

1. **A — Bảng gọn.** Chuỗi đọc ngang, bấm chip mới mở inspector. Bộ chọn kịch bản chung nằm phía trên bảng. Được dựng đầy đủ.
2. **B — Master/detail.** Danh mục lỗi bên trái, một lớp được sửa mỗi lần bên phải; bộ chọn kịch bản vẫn ở vùng đầu, dùng chung cho toàn bộ editor. Được dựng đầy đủ.
3. **C — Cấu hình cạnh kiểm thử.** Tách nguyên nhân/hành động và bằng chứng khớp thành hai cột; bộ chọn kịch bản giữ nguyên phía trên. Được dựng đầy đủ.
4. **Ma trận policy.** Mỗi lỗi một hàng, mỗi action một cột; dễ đối chiếu nhưng khó biểu diễn thứ tự và bước lặp. Không chọn.
5. **Luồng theo bước.** Mỗi hành động là node nối; thấy đường đi rõ nhưng tốn diện tích và khó dùng trên mobile. Không chọn.
6. **Danh sách disclosure.** Chỉ bung một hàng với toàn bộ tham số; ít nhiễu nhưng tăng số lần mở/đóng khi so sánh. Không chọn.

Ba hướng khác nhau ở cách bố trí nội dung lỗi và inspector; thao tác chọn kịch bản thống nhất theo góp ý của người dùng. Bộ chọn phân nhóm lựa chọn dựng sẵn và kịch bản của tôi để giữ chung một điểm chọn mà vẫn nhận biết nguồn.

## Phạm vi sau khi chọn

Chỉ sửa component Error Script trong nh-ui và tích hợp artifact vào nh-router; giữ hợp đồng save-script, presetLibrary, chính sách và ranh giới catalog/draft. Khi triển khai sẽ đối chiếu lại source hiện hành, test, build, tăng version theo AGENTS. Không nâng version cho ba HTML khảo sát độc lập này.
