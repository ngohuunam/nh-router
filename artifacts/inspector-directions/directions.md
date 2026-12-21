# Định hướng thu gọn Inspector

## Spec chung

- Bối cảnh: panel Inspector hẹp bên Routing Studio, ban đầu chỉ cao một màn điện thoại.
- Người xem: người đang rà hoặc chỉnh một leg cùng dây.
- Thông tin chung trong cả ba bản: `dsh`, ID `OPENMINDHDS-1`, provider `OpenMinds`, model `gpt-6.1-sol`, trạng thái đang bật, một key `dsh-2201` đã tắt và năm cổng TEXT/TOOL/VISION/IMAGE/VIDEO. Ảnh cho thấy TEXT/TOOL/VISION Allow và IMAGE/VIDEO Block.
- Không tự điền các con số Context/Output chưa thấy trong ảnh; phần giới hạn liên kết sang Providers.
- Cả ba bản mẫu chỉ minh họa. Nút không ghi cấu hình.
- Kích thước so sánh thống nhất: panel rộng 317px ở viewport 341px (ảnh gốc rộng 340px); cao hiện tại đọc từ ảnh gốc khoảng 760px.

## Sáu ứng viên

### Nhà thiết kế / hướng 1 — đọc thẳng

- Cơ chế: thứ tự đọc từ trạng thái sang cảnh báo, cổng, giới hạn rồi hành động.
- Vật liệu chính: nhãn trạng thái và các hàng Allow/Block.
- Xương bố cục: một luồng dọc, không tab hay accordion.
- Form đến từ nội dung: người vận hành rà cổng tuần tự.
- Khác biệt: không có thao tác mở phụ.

### Nhà thiết kế / hướng 2 — chia việc

- Cơ chế: chuyển tab theo nhóm việc, giữ ngữ cảnh leg và trạng thái ở đầu panel.
- Vật liệu chính: bộ tab Cổng / Giới hạn / Chẩn đoán.
- Xương bố cục: đầu trang cố định trong panel, phần thân thay theo tab.
- Form đến từ nội dung: ba loại việc cấu hình khác nhau.
- Khác biệt: mỗi lần chỉ xem một nhóm.

### Tham chiếu giao diện hiện hữu

- Nguồn: ảnh Inspector người dùng gửi trong cuộc trò chuyện.
- Cơ chế mượn: giữ cấu trúc chọn dây, tên/provider/model, trạng thái và hai switch ở đầu.
- Lớp biểu đạt được vẽ theo token sáng hiện có của `ui/src/styles/tokens.css`; không mô phỏng lại pixel hoặc thêm thương hiệu.
- Vật liệu chính: chính các thông tin đang có trong ảnh.
- Khác biệt: giữ nhận diện hiện hữu rồi thay đổi cách tổ chức phần bên dưới.

### Tham chiếu hệ thống thành phần dự án

- Nguồn: `ui/src/screens/screen-studio.ts`, `ui/src/screens/screen-studio.css` và token Light DOM của UI.
- Cơ chế mượn: giữ ngữ nghĩa switch, trạng thái, nhóm tab và thông báo key.
- Không mượn nguyên văn bản hoặc các giá trị fixture của prototype cũ.
- Khác biệt: diễn giải lại cấu trúc panel, không đổi API hay hành vi routing.

### Luân phiên phong cách — bảng điều khiển một cột

- Mượn cơ chế: các hàng phân nhóm có đường ngăn mảnh; hành động nằm gần dữ liệu nó áp dụng.
- Vật liệu chính: các hàng thông tin và segmented control.
- Xương bố cục: mọi nhóm mở sẵn nhưng nén khoảng cách.
- Form đến từ nội dung: mỗi dòng cổng là một quyết định Allow/Block.
- Khác biệt: thiên về rà soát toàn bộ nhanh.

### Luân phiên phong cách — bản tóm tắt

- Mượn cơ chế: mỗi nhóm có một hàng tóm tắt; mở disclosure tại chỗ khi cần.
- Vật liệu chính: bộ đếm kết quả của cổng và báo trạng thái key.
- Xương bố cục: trạng thái + switch, rồi ba dòng disclosure.
- Form đến từ nội dung: đa số thời gian người dùng chỉ cần kiểm tra trạng thái.
- Khác biệt: giảm chiều cao mặc định mạnh nhất, nhưng thêm thao tác mở.

## Ba bản đầy đủ để chọn

### Hướng A — tất cả trong tầm mắt

- Lấy từ các ứng viên nhà thiết kế / hướng 1 và bảng điều khiển một cột.
- Mọi nhóm luôn mở; cảnh báo key nằm ngay dưới tên leg.
- Cao `678px` tại rộng 317px, khoảng `11%` thấp hơn ảnh hiện trạng khoảng `760px`.
- Form đến từ nội dung: từng cổng là một quyết định có thể rà theo hàng.

### Hướng B — chia tab theo nhiệm vụ

- Lấy từ các ứng viên nhà thiết kế / hướng 2 và hệ thống thành phần hiện hữu.
- Giữ trạng thái và hai switch luôn thấy; ba tab chia Cổng / Giới hạn / Chẩn đoán.
- Cao `457px` tại rộng 317px, khoảng `40%` thấp hơn ảnh hiện trạng.
- Form đến từ nội dung: giới hạn và chẩn đoán không cần chiếm chỗ lúc rà cổng.

### Hướng C — tóm tắt trước, mở khi cần

- Lấy từ ứng viên bản tóm tắt và ảnh Inspector hiện hữu.
- Giữ trạng thái và hai switch luôn thấy; cổng, giới hạn, key/chẩn đoán là các disclosure native.
- Cao `321px` tại rộng 317px, khoảng `58%` thấp hơn ảnh hiện trạng.
- Form đến từ nội dung: trạng thái gọn để biết leg đang bật; chi tiết chỉ mở khi cần.

## Vòng đánh bóng trước khi trình

- Vòng 1: đặt nội dung cạnh nhau, thay fixture cũ bằng thông tin đọc được từ ảnh, bỏ các giới hạn số tự bịa. Sửa văn bản và nhãn cho sát giao diện tiếng Việt hiện tại.
- Vòng 2: nhìn lại ảnh chụp; loại khung key bị lồng hai lớp, đưa nút khôi phục key về trạng thái màu của giao diện, sửa kịch bản xác minh theo tên disclosure mới.
- Xác minh: Chromium kiểm chiều rộng `320`, `341`, `360`, `375`, `1440px`; đo tràn ngang; kiểm tab bàn phím, disclosure, switch, cổng, dialog và Escape; viewport cảm ứng `390px` kiểm vùng chạm `44px`.

**Trạng thái:** đang chờ người dùng chọn A, B hoặc C. Chưa áp dụng lên UI sản phẩm.
