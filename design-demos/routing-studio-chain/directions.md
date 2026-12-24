# Ba hướng thiết kế — Routing Studio chain card

## Sáu ứng viên ban đầu

1. Best designer / Dieter Rams: thanh hành động tối giản, mọi thứ không phục vụ quyết định hiện tại bị loại.
2. Best designer / Otl Aicher: nhịp trạng thái dạng nhãn ngắn, mỗi trạng thái có vị trí cố định.
3. Reality reference / GitHub Actions run header: hành động chính nằm cạnh trạng thái run, tùy chọn nâng cao mở theo nhu cầu.
4. Reality reference / Linear command surface: hành động phụ là menu ngữ cảnh nhỏ thay vì thêm một control luôn hiện.
5. Seconds roulette / compact utility toolbar: một hàng công cụ phẳng, không tạo thêm panel lồng panel.
6. Seconds roulette / editorial index: số lượng và tình trạng là nhịp đọc chính, hành động nằm ở cuối hàng.

## Ba hướng được dựng thành prototype

### Direction 1 — Thanh lệnh một dòng (`dir-1.html`)

- **Cơ chế mượn:** utility toolbar gom hành động cùng ngữ cảnh vào một hàng, nguồn là trạng thái tĩnh.
- **Không mượn biểu đạt:** không dùng icon-only toolbar hoặc màu cảnh báo dày đặc; dùng nhãn tiếng Việt rõ ràng.
- **Chủ thể:** chính vùng header và bốn thẻ leg bên dưới.
- **Bố cục:** tên + meta bên trái; badge `Bản nháp` + nút `Kiểm tra dây` bên phải; tùy chọn leg tắt là checkbox compact ngay dưới.
- **Điểm nhấn:** ít nhất một quyết định có thể làm ngay trong 3 giây.
- **Form đến từ nội dung:** dây là một tuyến thao tác, nên các điều khiển nằm trên cùng một trục với tên dây.

### Direction 2 — Dải trạng thái theo ngữ cảnh (`dir-2.html`)

- **Cơ chế mượn:** status rail tách “đang kiểm gì” khỏi “làm gì”, giúp không nhầm nguồn với tùy chọn.
- **Không mượn biểu đạt:** không dùng dashboard nhiều ô; chỉ một dải trạng thái nông.
- **Chủ thể:** con số leg tắt được đưa lên dải trạng thái để giải thích vì sao có tùy chọn phụ.
- **Bố cục:** header sạch; dải `Nguồn hiện tại / Leg tắt / Hành động` nằm dưới; grid leg giữ nguyên.
- **Điểm nhấn:** trạng thái `1 leg tắt` biến thành lý do trực tiếp cho checkbox.
- **Form đến từ nội dung:** nguồn kiểm tra là bối cảnh của route, nên được đọc như metadata chứ không phải form field.

### Direction 3 — Menu hành động theo nhu cầu (`dir-3.html`)

- **Cơ chế mượn:** command surface chỉ mở các lựa chọn khi người dùng yêu cầu.
- **Không mượn biểu đạt:** không dùng menu dày đặc phím tắt; menu có hai lựa chọn có ngữ nghĩa.
- **Chủ thể:** nút `Kiểm tra` và menu nhỏ đang mở, cho thấy trạng thái nâng cao mà không chiếm chỗ thường trực.
- **Bố cục:** header chỉ có meta + nút hành động; menu mở tại chỗ gồm `Kiểm tra dây` và `Kiểm tra cả leg tắt`.
- **Điểm nhấn:** tùy chọn hiếm dùng biến mất khỏi bố cục khi không cần.
- **Form đến từ nội dung:** hành động kiểm tra là một lệnh, không phải cấu hình cần lưu.

Ba prototype dùng cùng nội dung và palette để so sánh cấu trúc, không phải so màu.
