# Cửa sổ log nổi Windows — NH Router 0.7.0

Ngày: 2026-12-03. Phạm vi: desktop native, tích hợp System Tray/CLI; không thay đổi logic routing hoặc nội dung request.

> **ĐÃ RETIRED từ `0.9.10`.** Đây là hồ sơ lịch sử của tính năng flying-logs đã bị gỡ khỏi `nh-router`. Router không còn đóng gói cửa sổ Tk/Rust/Slint, launcher riêng, các atom Tk hoặc benchmark/verification script. NH Logs được cài riêng và được mở tại `%APPDATA%\nh-logs\nh-logs.exe` bởi `nhctl flying-logs` hoặc menu Tray.

> **Baseline đã triển khai 0.7.0 (Tkinter/SQLite).** Hướng phát triển kế tiếp đã chốt: [Log nổi live — Rust + Slint và SSE đủ dữ liệu](FLYING-LOGS-LIVE-RUST-SPEC.md), trạng thái `SPECIFIED`, chưa triển khai. Bản mới dùng cửa sổ không thanh tiêu đề, SSE sau commit và bộ đếm req/sess hoặc req/prompt; tài liệu này giữ nguyên bằng chứng baseline.

## Hợp đồng người dùng

- Mở bằng menu tray **Mở cửa sổ Log nổi**, `nhctl flying-logs`, `pythonw -m app.cli.flying_logs`, hoặc double-click `scripts/nh-router-flying-logs.pyw`.
- Sau khi cài lại entrypoint: `nh-router-flying-logs`.
- Có thể chỉ định DB: `nhctl flying-logs --db "D:\path with spaces\nh_router.db"`.
- Cửa sổ mặc định ở góc phải, bên trong workarea ngay trên taskbar. Khi thu/mở giữ cạnh dưới, mở rộng lên trên. Workarea Windows loại trừ taskbar ở cả các cạnh khác và được kiểm tra khi thay đổi màn hình/taskbar.
- Ba tab **Req**, **Prompt**, **Session** tương ứng request đơn, lượt prompt tổng hợp và phiên tổng hợp; log mới nhất trước.
- **Expand · 15** mở rộng tối đa 15 bản ghi; **Collapse · 5** trở về tối đa 5 bản ghi. Khi có ít bản ghi hơn, giữ khoảng trống thay vì bịa dữ liệu.
- **Always on top** mặc định bật, có thể tắt/bật ngay. Tắt chỉ bỏ cờ topmost của cửa sổ.
- Dòng log dùng thời gian địa phương + tóm tắt metadata, màu trạng thái. Chọn dòng để xem thêm metadata ngắn ở footer.
- Làm mới tự động khoảng 2 giây sau mỗi kết quả. Có trạng thái Loading / Empty / lỗi nguồn / timeout. Đổi tab không hiển thị kết quả đến muộn của tab cũ.
- Nút đóng Windows hoặc Escape đóng cửa sổ; mở lại từ tray. Thoát tray đóng cửa sổ con do tray sở hữu. Cửa sổ mở riêng bằng CLI có vòng đời riêng.

## Kiến trúc

| Atom L4a_cli | Trách nhiệm |
|---|---|
| cli_flying_logs | Adapter DB chỉ đọc, whitelist metadata và định dạng dòng |
| cli_flying_platform | Workarea/DPI Windows, geometry, một worker tải dữ liệu với queue |
| cli_flying_window | Tkinter/ttk, tabs, 5/15, topmost, timers và trạng thái |
| cli_flying_app | Singleton theo DB, subprocess GUI và đăng ký CLI |

`app/cli/flying_logs.py` là GUI entrypoint không phụ thuộc console; `scripts/nh-router-flying-logs.pyw` thêm repo vào import path như launcher tray hiện có. Không thêm dependency: Tkinter thuộc Python Windows chuẩn; pystray/Pillow chỉ cần cho System Tray như trước.

## Dữ liệu và an toàn

Đọc bằng kết nối SQLite URI `mode=ro`, không tạo/migrate DB và không ghi cấu hình routing. Truy vấn dùng repository hiện có, giới hạn 1..15 bản ghi. Không truy cập secret credential, không hiển thị nội dung prompt/body; tab Prompt chỉ là thống kê lượt. DB chưa tồn tại hoặc chưa khởi tạo hiện lỗi nguồn và thử lại. Không cần server đang chạy để đọc dữ liệu lịch sử.

Toàn bộ Tk chạy ở main thread của child process; callback DB chạy trong một daemon worker. Tab/limit đổi liên tục được coalesce thành yêu cầu mới nhất. Cửa sổ đóng hủy timers, ngừng nhận kết quả và join worker có giới hạn; Python không hủy cưỡng bức một callback tùy biến bị kẹt. Adapter thực tế có timeout SQLite và đóng connection sau mỗi truy vấn.

## Kiểm chứng và giới hạn

Final targeted integration đạt `89 passed, 1 deselected` (B10 do version/UI build), Web UI `213/213` PASS và build artifact `0.7.0`. Chi tiết lệnh được ghi ở CHANGELOG 0.7.0 và ATOM.md của từng atom. Test dùng DB tạm, fake process và Tk native để kiểm tra behavior. Không dùng số liệu full-suite 0.6.1 làm kết quả 0.7.0.

Nghiệm thu cửa sổ thật trên Windows (2026-12-03, dữ liệu demo): workarea `(0, 0, 1920, 1032)`, outer rect thu gọn `(1348, 640, 1908, 1020)` và mở rộng `(1348, 370, 1908, 1020)`. Hai chế độ cùng cạnh dưới `1020`, cách taskbar `12px`; cả hàng thứ 5 và thứ 15 nằm trọn trong bảng. Toggle Always on top đã được đo bằng native extended style: `0x108 → 0x100 → 0x108` (cờ `WS_EX_TOPMOST = 0x8`). Ảnh: [thu gọn](../../reports/flying-logs-compact.png) / [mở rộng](../../reports/flying-logs-expanded.png).

Chưa mặc định tự mở khi Windows khởi động: người dùng mở từ tray/CLI. Không sửa autostart registry trong phiên này. Trên workarea quá thấp, chiều cao cửa sổ được giới hạn theo màn hình và danh sách vẫn cuộn. Các tổ hợp nhiều màn hình, đổi DPI nóng và screen reader cần nghiệm thu thủ công trên phần cứng tương ứng.
