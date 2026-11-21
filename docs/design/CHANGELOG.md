# CHANGELOG — Tài liệu thiết kế NH Router

Nhật ký thay đổi của bộ tài liệu trong thư mục `docs/design/` (DESIGN.md, UI-SPEC.md, COMPONENTS.md, PAGE-*.md, mockup và file design theo component). **Quy ước từ 2026-11-21 (theo ý anh): mọi lần cập nhật tài liệu đều ghi một dòng vào đây** — ngày, file, thay đổi gì — để agent và người đọc theo dõi được lịch sử mà không phải dò diff. Ghi theo ngày giảm dần; trong ngày, mục mới nhất lên trên.

## 2026-11-21

- [Sửa] `COMPONENT-DEV-GUIDE.md` §7 — cập nhật hiện trạng sau khi triển khai `empty-state/` (§G): component chính thức `APPROVED` lên 7 (`button`, `badge`, `form-field`, `segmented`, `table`, `toast`, `empty-state`); mục "Chưa làm" còn 20 folder; atom kế tiếp mặc định `dialog/` (§H).

- [Thêm] `docs/MODERN-WEB-AUDIT-2026-11-21.md` — audit Modern Web Guidance cho **toàn dự án** (tài liệu + mockup + code `ui/`): ma trận 13 chủ đề kèm bằng chứng đếm mẫu trong `ui/src`; đã đưa `animation.css` vào `ui/src/styles/` + `@import` trong `app.css`; các việc dev còn lại (meta color-scheme + inline script ở index.html, View Transitions, field-sizing, chốt hệ tên token) liệt kê theo ưu tiên trong báo cáo.

- [Thêm] `animation.css` — tách toàn bộ chuyển động thành file CSS riêng (theo ý anh, vì dự án đã vào dev): token `--dur-*`/`--ease-*` (chuyển từ `tokens.css` sang), keyframes dùng chung, rule top-layer/skeleton/view-transition và khối `prefers-reduced-motion`; đã kiểm tra theo Modern Web Guidance mục Motion (chỉ transform + opacity, `@starting-style` + `allow-discrete`, gating bằng `no-preference`, không dùng mẹo `0.01ms`, chấm LIVE gắn với nút Tạm dừng theo WCAG 2.2.2). `UI-SPEC.md` §7 và `DESIGN.md` §8 cập nhật trỏ về file này.

- [Thêm] `UI-SPEC.md` §7 — khối **Chuyển động** đầy đủ: token thời lượng/easing (120/200/320ms), nguyên tắc chỉ animate transform + opacity, bảng kê chuyển động theo phần tử (dialog, popover, toast, thu gọn, tab/segmented, dòng LIVE, biểu đồ, kéo thả, hover), chấm LIVE nhấp 2.4s, và ma trận `prefers-reduced-motion`; `tokens.css` thêm `--dur-fast/base/slow` + `--ease-out/in/standard`. Trước đây spec chuyển động chỉ rải rác vài dòng ở §7, COMPONENTS mục H/K/L và §17.

- [Sửa] `COMPONENTS.md` — hợp nhất: bản trên máy anh là bản A–AE đầy đủ hơn bản mirror cũ của Muse (bản mirror đã đồng bộ lại theo máy anh), nên §AF Chart được ghi bổ sung vào cuối bản hiện hành này thay vì ghi đè.

- [Thêm] `mockups/01-dashboard/dashboard-v5-light-current.svg`, `dashboard-v5-dark-current.svg`, `dashboard-v5-mobile-current.svg` — vẽ lại Dashboard theo UI-SPEC §17: KPI → panel "Hoạt động trực tiếp" 2 bảng (Request mới nhất / Lượt prompt mới nhất) → ChartTile + Cần chú ý → 4 BottomTile; bản mobile xếp panel chồng dọc. Bộ số liệu mẫu khớp nhau trên toàn trang (412.600đ = 268.300đ + 144.300đ; 1.284 req = 214 lượt × 6,0).
- [Sửa] Dashboard v4 (light/dark/mobile) chuyển thành superseded; `mockups/INDEX.md` và `PAGE-DASHBOARD.md` cập nhật theo v5 (gồm bổ sung panel trực tiếp vào thứ tự mobile ở §7).

- [Sửa] `UI-SPEC.md` — đồng bộ bản mirror với bản trên máy anh: bổ sung **§17 Dashboard — Hoạt động trực tiếp** (panel realtime ngay dưới hàng KPI, 2 cột Request mới nhất / Lượt prompt mới nhất) mà bản mirror cũ còn thiếu. PAGE-DASHBOARD §4 và DESIGN §5 đã khớp §17; riêng mockup Dashboard v4 vẫn vẽ khối tĩnh "Hoạt động gần đây" ở cuối trang — là bản cũ, chưa vẽ lại theo §17.

- [Thêm] COMPONENTS.md §AF **Chart (nh-chart)** — spec biểu đồ cho ChartTile của Dashboard (2 panel chung trục thời gian, quy tắc màu + kiểu nét, tooltip, trạng thái); kèm file `components/chart/design.svg`. Bộ component đủ 32 mục (§A–§AF).
- [Sửa] `components/showcase.svg` và `components/showcase-4.svg` — cập nhật lên 32 component (thêm §AF Chart vào trang 4, §Y–§AF).
- [Thêm] `components/showcase-1.svg` … `showcase-4.svg` — bản chia trang của showcase theo nhóm (§A–§H · §I–§P · §Q–§X · §Y–§AE) để agent đọc từng cụm trong một lần gọi bridge.
- [Thêm] `components/showcase.svg` — file tổng hợp cả 31 component (§A–§AE) trong một trang 2 cột.
- [Thêm] 28 file design theo component §D–§AE trong `components/<slug>/design.svg` (trước đó mới có §A Button, §B Badge, §C Form); tải lên bridge và đối chiếu sha256 đủ bộ.
- [Sửa] `components/form/design.svg` và một số file §D–§AE — thay các ký tự font Inter không có (✕, ⋮, ▾) bằng ký tự/biểu tượng vẽ tương đương để render không lỗi ô vuông.

## 2026-11-20

- [Thêm] Bản dark cho các mockup còn thiếu (22 file SVG), mockup gộp §AD Pagination + §AE Quick filter, và mockup Routing Studio bản mobile (light + dark).
- [Sửa] `mockups/INDEX.md` — bổ sung 5 file còn thiếu trong danh mục, sửa mô tả token của trang Clients (token client không phải bí mật).
- [Thêm] `docs/BACKEND-AUDIT-2026-11-20.md` — bản audit backend smart-ai-router (giữ phần plumbing, làm lại phần routing) tải lên repo nh-router.
