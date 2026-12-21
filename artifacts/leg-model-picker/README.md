# Leg Inspector — chọn model (3 hướng thiết kế)

Ba bản nguyên mẫu HTML tương tác cho tính năng đổi model trong **Leg Inspector**. Chưa tích hợp vào `ui/`, chưa gọi API và chưa ghi catalog/draft thật.

## Mở nhanh

Mở trực tiếp các file sau bằng trình duyệt (không cần server):

- [A — Combobox tại header](huong-a-combobox.html)
- [B — Hộp thoại danh mục](huong-b-modal.html)
- [C — Gần đây + danh sách đầy đủ](huong-c-gan-day.html)

Thêm `?open=1` vào URL để mở sẵn trạng thái đang chọn (dùng cho ảnh chụp so sánh).

## So sánh nhanh

| | A — Combobox tại header | B — Hộp thoại danh mục | C — Gần đây + danh sách đầy đủ |
|---|---|---|---|
| Trọng tâm | Đổi nhanh tại chỗ, giữ mắt ở leg | Xem kỹ trước khi áp dụng | Lặp lại giữa vài model quen |
| Mở bằng | Bấm dòng model hoặc phím `/` | Nút **Đổi model** | Chip **Gần đây** hoặc **Xem tất cả** |
| Không gian | Popover ngay dưới trigger; mobile thành bottom sheet | `<dialog>` giữa màn hình, hai cột danh sách + chi tiết | Chip gọn trong Inspector; danh sách đầy đủ là panel nổi phụ |
| Áp dụng | Chọn một dòng là đổi ngay | Chỉ đổi khi bấm **Dùng model này** | Bấm chip là đổi ngay; chọn trong danh sách cũng vậy |
| Hợp khi | Catalog vừa, thao tác thường xuyên | Catalog lớn, cần so sánh model ID/thay đổi | Có vài model dùng lặp lại, muốn giảm số lần gõ |

## Hành vi có thể thử

- **A:** gõ để lọc không phân biệt hoa thường/dấu; `↑`/`↓`/`Home`/`End` di chuyển; `Enter` chọn; `Esc` đóng không đổi; focus trả về trigger. Bấm ngoài để đóng. Chọn model khác → thấy thông báo **“bản nháp mô phỏng”**, nút **Hoàn tác**; đổi ở bảng bên trái và thẻ Chẩn đoán cũng cập nhật.
- **B:** bấm một dòng chỉ xem trước ở cột phải, chưa đổi header; **Dùng model này** mới áp dụng, **Hủy**/`Esc` giữ nguyên. Mở lại luôn reset về model hiện tại. Tìm kiếm trong danh sách, điều hướng bằng phím mũi tên.
- **C:** chip **Gần đây** đổi ngay; model đang dùng không lặp lại trong chip. **Xem tất cả** mở panel nổi có tìm kiếm, nút đóng; `Esc` hoặc bấm ngoài để đóng. Sau khi đổi, chip gợi ý tự cập nhật.
- Cả ba: tab **Cổng / Giới hạn / Chẩn đoán** chuyển được bằng chuột và phím mũi tên; hai công tắc phạm vi bật/tắt được; nút **Hoàn tác** khôi phục model trước đó và ẩn thông báo nháp.

## Dữ liệu

- Dùng đúng leg **OPR-2 — OpenRouter GLM 5.3 free** của provider **OpenRouter Free**, model hiện tại `z-ai/glm-5.3:free`, lấy từ fixture `artifacts/studio-redesign/catalog.json`.
- Các model còn lại trong danh sách và các con số giới hạn là **dữ liệu mẫu**, đã ghi rõ trên giao diện. Bản nguyên mẫu không gọi catalog live, không gửi request và không ghi đè dữ liệu.
- Mọi thay đổi chỉ nằm trong bộ nhớ trang; tải lại trang là trở về trạng thái ban đầu.

## Cấu trúc

- `src/shell.html`, `src/base.css`, `src/base.js`: khung Routing Studio dùng chung, state model, tab, công tắc, toast.
- `src/dir-a.*`, `src/dir-b.*`, `src/dir-b.dialog.html`, `src/dir-c.*`: phần riêng của từng hướng.
- `build.mjs`: ghép thành ba file HTML tự chứa (inline CSS/JS), không cần cài dependency.
- `screens/`: ảnh chụp desktop/mobile của ba hướng.
- `qa-shots.cjs`, `qa-interact.cjs`, `qa-mobile.cjs`: kiểm thử Playwright Chromium.

## Đã kiểm chứng

- Chromium headless: desktop `1440×1000`, mobile `390×844` và `375×812` (cảm ứng, `pointer: coarse`).
- Không lỗi console/page error; không tràn ngang ở cả ba hướng.
- Vùng chạm mobile đo được: A `52px`, B `52px`, C `44px`.
- Kiểm thử tương tác A/B/C PASS: lọc, chọn, hủy/Esc, hoàn tác, focus trả về trigger, chip gợi ý, panel phụ, tab và công tắc.

## Chưa làm (chờ chọn hướng)

Chưa sửa `ui/src/**`, chưa nối API catalog/draft thật, chưa cập nhật `UI-SPEC.md`, chưa bump version, chưa rebuild `ui/dist/` và chưa commit.
