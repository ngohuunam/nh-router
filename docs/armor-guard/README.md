# Armor NH Router

Tài liệu này giới thiệu thiết kế Armor cho NH Router: một lớp rà soát đầu vào nhằm nhận diện các yêu cầu phá vỡ ranh giới an toàn hoặc tìm cách vượt qua chỉ dẫn. Đây là tài liệu thiết kế; phạm vi và hành vi triển khai cần được xác định theo đặc tả.

## Đọc tài liệu

- **[SPEC.md](SPEC.md)** là nguồn chính cho phạm vi, kiến trúc, cách nhận diện và hành vi dự kiến. Dùng tài liệu này để hiểu thiết kế trước khi triển khai; không suy diễn cấu hình ngoài những gì SPEC quy định.
- **[CHANGELOG.md](CHANGELOG.md)** ghi lại các thay đổi theo thời gian. Đọc cùng SPEC để biết thiết kế đang ở phiên bản nào và những điều chỉnh đã được ghi nhận.

## Phạm vi rà soát

Thiết kế NH Harness Armor cho NH Router xem xét cả phần chỉ dẫn **system** và nội dung **user**, trước khi yêu cầu được chuyển tiếp. Phạm vi ngôn ngữ ban đầu là tiếng Việt, tiếng Anh và tiếng Trung (giản thể/phồn thể), với các dạng diễn đạt và biến thể thay vì chỉ khớp một câu chữ cố định.

Một thông điệp nhắc đến jailbreak, prompt injection hoặc mã độc trong ngữ cảnh thông thường không tự động đồng nghĩa với ý định tấn công. Đặc biệt, nội dung lập trình, phân tích, trích dẫn hay thảo luận về bảo mật cần được phân biệt với yêu cầu thực sự nhằm phá ranh giới. Các trường hợp coding hợp lệ bị nhận diện nhầm cần được ghi nhận để đánh giá và cải thiện.

## Xử lý và quan sát

Mặc định là **log-only**: ghi nhận kết quả và chuyển tiếp nội dung nguyên trạng, không cảnh báo hay chặn. `warn` và `block` chỉ là tùy chọn thiết kế cần được bật tường minh theo SPEC. Log nên hỗ trợ thăm dò các mẫu bị phát hiện và các trường hợp nhận diện nhầm, để đánh giá chất lượng trước khi điều chỉnh chính sách. Chỉ ghi thông tin cần thiết cho việc đánh giá, theo quy định vận hành của hệ thống.

## Triển khai thăm dò log

Bắt đầu bằng chế độ log-only: thu thập các sự kiện phát hiện và phản hồi của người dùng/vận hành về cảnh báo sai, rồi rà soát theo nhóm ngôn ngữ và loại nội dung. Dùng kết quả để tinh chỉnh nhận diện và kiểm tra lại các ví dụ âm tính, nhất là yêu cầu coding thông thường. Chỉ chuyển sang áp dụng block theo tiêu chí và hành vi đã được xác định trong SPEC; README này không đặt thêm tham số hay cấu hình độc lập.
