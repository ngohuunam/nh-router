# Routing Studio — ba hướng thiết kế để chọn

Ngày: 2026-12-19 · Dữ liệu chụp từ API local `r240`: **10 dây · 109 leg · 49 provider · 3 leg tắt**.

## Hiện trạng đo được

Ở 1440×1000, trang Studio cao **2.150 px**. Cả 10 dây cùng mở; thẻ leg đầu tiên rộng **269,5 px**, cao **83 px**. Chuỗi dây đầu rộng 2.704 px nhưng khung nhìn chỉ 1.012 px. Inspector là một cột trống bên phải, còn nút nổi “Template mới” che nội dung ở đáy. Nguyên nhân chính là **mật độ thấp** và **không có cách tìm leg xuyên các dây**, chứ không chỉ là kích thước chữ.

Ảnh: [before-1440.png](before-1440.png) · [before-1440-full.png](before-1440-full.png)

## Ba hướng

| | A · Xếp lớp | B · Điều hướng dây | C · Bảng thứ tự |
|---|---|---|---|
| Câu một dòng | Chỉ mở dây đang chỉnh; tìm xuyên dây sẽ tự mở dây khớp | Chọn một tuyến trong mục lục, rồi chỉnh chuỗi khác biệt rõ ràng | Đặt cả 109 leg lên một bảng; sửa và đổi thứ tự ngay trên hàng |
| Xương sống | Danh sách dây accordion (một dây mở) + thanh tìm + Inspector cố định | Cột mục lục 10 tuyến + vùng “Chuỗi fallback” + Inspector kép | Bảng 5 cột, mỗi hàng là một dây, các bước là chip trong ô cuộn ngang |
| Giải quyết “tìm leg” | Tìm theo tên dây, tên leg, provider, model; kết quả tự mở đúng dây và giữ số vị trí gốc | Danh mục dây gọn; chuyển tuyến 1 click; thanh “stage” tóm tắt cả chuỗi phía trên | Nhìn toàn bộ dây & leg cùng lúc; tìm/lọc tô sáng theo hàng |
| Giải quyết “xếp thứ tự” | Thẻ leg tự xuống hàng; tay nắm ⋮⋮ kéo thả, nút ↑ ↓ đổi leg và đổi thứ tự dây; ☆ ghim dây ưa dùng lên đầu | Chuỗi ngang có số bước; bàn phím ← →; giữ logic kéo ngang | Nút ← → trên ô, ↑ ↓ trên hàng dây, kéo; phù hợp sắp lại nhiều bước |
| Điểm mạnh | Tương thích nhất với mental model & đặc tả hiện hành; chiều cao ~919 px, giảm 57% | Tập trung cao nhất khi một dây có tới 35 leg; hiển thị đủ tên model và năng lực trong Inspector rộng | Quét nhanh nhất toàn cụm; thấy ngay mỗi dây có gì và đang tắt ở đâu |
| Đánh đổi | Dây dài làm cao lane đang mở; mỗi thẻ hẹp nên tên dài hiện dấu ba chấm, Inspector hiển thị đủ | Bớt “toàn cảnh”: phải chuyển dây bằng mục lục; khác xa đặc tả lane-hiển-thị-đồng-thời | Dày thông tin, chip nhỏ; trên mobile phải chọn hàng rồi cuộn ngang; dễ quá tải nếu nhìn lần đầu |
| Phù hợp nếu | Muốn nâng cấp nhanh, ít xáo trộn thói quen & spec | Muốn ưu tiên thao tác trên từng dây dài, chấp nhận học lại bố cục | Muốn một màn hình “tổng cục” để rà soát và sắp thứ tự hàng loạt |

### A · Xếp lớp — dễ chọn nhất nếu muốn cải thiện ngay

![A · Xếp lớp](prototypes/proto-a-1440.png)

- Accordion một dây mở; 9 dây còn lại thành hàng 46 px có tên, tổng số leg, số leg tắt và dải chấm trạng thái.
- Tìm kiếm toàn cục (`/`): gõ `muse` → 1 dây khớp, 1 leg khớp, dây tự mở; hiển thị `1 dây khớp · 1 leg`.
- Leg tự xếp thành lưới nhiều cột và xuống hàng; không cuộn ngang. Dây `Free Text` 35 leg xếp thành 6 cột desktop (165 px/thẻ), 2 cột mobile 390 px (165 px/thẻ).
- Tay nắm 6 chấm rõ ràng ở cạnh mỗi thẻ; giữ và kéo leg để đổi thứ tự. Nút ↑ ↓ trên thẻ là phương án thao tác chính xác/bàn phím.
- Mỗi dây có tay nắm ⋮⋮ để kéo thả lên/xuống; nút ↑ ↓ là lối sắp xếp chính xác bằng chuột/bàn phím.
- Icon ☆ đánh dấu yêu thích và ghim dây lên đầu; có thể ghim nhiều dây và kéo sắp xếp trong nhóm yêu thích. Bỏ ghim trả dây về vị trí trước đó.
- Khuyến nghị ưu tiên: ghim thủ công cho dây dùng thường xuyên để thứ tự luôn ổn định; nếu cần gợi nhớ, hiển thị lần chỉnh gần nhất như nhãn/lọc riêng, không tự đẩy dây lên xuống theo từng lần mở hoặc sửa.
- Inspector cố định 312 px vẫn giữ đúng vị trí và chức năng quen thuộc; bấm chọn leg để sửa.
- Đã kiểm prototype: `Free Text` 35 leg hiển thị 6×6 thẻ desktop và 2×18 mobile; kéo thả leg/dây, ghim và bỏ ghim giữ vị trí, sắp xếp dây yêu thích, nút đổi thứ tự, tìm `muse`, 390 px không tràn ngang, không lỗi console.

Mở prototype: [proto-a.html](prototypes/proto-a.html) · [35 leg xuống hàng](prototypes/proto-a-35-legs.png) · [Dây yêu thích được ghim](prototypes/proto-a-favorite.png) · Ảnh tìm kiếm: [proto-a-search.png](prototypes/proto-a-search.png) · Mobile: [proto-a-390.png](prototypes/proto-a-390.png)

### B · Điều hướng dây — dành cho chuỗi rất dài

![B · Điều hướng dây](prototypes/proto-b-1440.png)

- Mục lục dây bên trái có số thứ tự, tên, badge số leg; lọc tên dây ngay trong mục lục.
- Vùng chính chỉ hiển thị một dây: thanh tóm tắt thứ tự (stage) ở trên, “Chuỗi fallback” mang phong cách khác, mỗi leg có provider, model, khóa và năng lực.
- Inspector nằm ngay dưới chuỗi nên rộng hơn (756 px), đủ chỗ xem model, năng lực, trạng thái, ngữ cảnh; bên phải là tóm tắt thứ tự.
- Chụp trạng thái dây `Free Text` (35 leg, 1 dây con) để kiểm tra trường hợp xấu nhất.
- Đã kiểm prototype: chọn dây, đổi thứ tự, 390 px thành tab cuộn ngang và không tràn trang.

Mở prototype: [proto-b.html](prototypes/proto-b.html) · Mobile: [proto-b-390.png](prototypes/proto-b-390.png)

### C · Bảng thứ tự — nhìn cùng một lượt

![C · Bảng thứ tự](prototypes/proto-c-1440.png)

- 4 thẻ số liệu đầu trang: 10 dây, 109 leg, 3 leg tắt, 1 leg chọn.
- Bảng mỗi hàng một dây; cột “Thứ tự fallback” là dải chip số thứ tự, có dây con viền đứt; bấm chip để chọn, xem chi tiết ngay bên dưới.
- Lọc theo tên dây/leg/provider/model; nút “Có leg tắt” còn 2 dây; “Xóa lọc” trả lại toàn bộ.
- Nút ↑ ↓ đổi thứ tự dây; nút ← → đổi thứ tự leg trong dây; trên mobile hàng co thành 2 tầng, không tràn ngang toàn trang.
- Đã kiểm prototype: lọc, xóa lọc, click chip, responsive 390 px; không lỗi console.

Mở prototype: [proto-c.html](prototypes/proto-c.html) · Mobile: [proto-c-390.png](prototypes/proto-c-390.png)

## So sánh nhanh về mật độ (đo trên prototype)

| | Trước | A | B | C |
|---|---:|---:|---:|---:|
| Chiều cao trang @1440 | 2.150 px | 1.329 px (mở dây dài 35 leg) | 862 px | 1.190 px |
| Dây hiển thị đồng thời | 10 (đều mở) | 10 (1 mở) | 10 trong mục lục, 1 mở | 10 |
| Kích thước thẻ leg | 269,5 × 83 px | lưới tự co: 165 × 76 px (6 cột, desktop); 165 × 76 px (2 cột, mobile) | 178 × ~102 px | chip 9,5 px |
| Tìm xuyên dây | Không | Có | Lọc tên dây | Có |
| Inspector | Cột phải 336 px | Cột phải 312 px | Dưới chuỗi, 756 px | Dưới bảng |

Lưu ý: đây là số đo prototype HTML, chưa phải UI production. Hướng B/C cần điều chỉnh đặc tả UI (B thay mô hình lane-đồng-thời bằng master-detail; C thêm bảng/chip) và cần người dùng chốt trước khi triển khai vì `UI-SPEC.md §10` đang khoá mô hình lane ngang + Inspector bên phải.

## Khuyến nghị

- Nếu muốn cải thiện trải nghiệm hiện tại với **ít rủi ro và nhanh nhất**: chọn **A**. A giải quyết “leg quá lớn / tìm lâu” bằng tìm kiếm xuyên dây, tự mở đúng dây và lưới thẻ xuống nhiều hàng; dây và leg đều sắp xếp được bằng kéo hoặc nút mũi tên.
- Nếu dây 20–35 leg là ca sử dụng chính hằng ngày và sẵn sàng chấp nhận mô hình master-detail: chọn **B**.
- Nếu muốn xem/sắp xếp nhiều dây như bảng điều khiển: chọn **C**.

Chưa sửa mã nguồn production, chưa nâng version, chưa commit. Sau khi chọn hướng, bước tiếp theo là triển khai vào `ui/src/screens/screen-studio.ts` (+ CSS/spec/tests), nâng version và chạy bộ kiểm chứng UI.

## Tệp trong bộ prototype

- `prototypes/proto-a.html`, `proto-b.html`, `proto-c.html`: bản tương tác chạy cục bộ, dùng `fixture.js` (dữ liệu thật rút gọn từ API `state` + `catalog`). Có thể mở trực tiếp bằng trình duyệt; cần giữ `fixture.js` cùng thư mục.
- `state.json`, `catalog.json`: snapshot dữ liệu lúc chụp để đối chiếu.
- Ảnh 1440 (full page) & 390 (mobile) cho từng hướng trong `prototypes/`.
- `prototypes/three-directions.png`: ảnh ghép nhanh 3 hướng (không dùng font tiếng Việt cho nhãn; xem từng ảnh để đọc rõ hơn).
