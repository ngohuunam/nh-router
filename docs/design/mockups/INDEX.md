# Design Mockups — Mục lục cho agent

Thư mục này chứa toàn bộ hình mockup UI của NH Router (định dạng SVG — mở bằng trình duyệt, và agent có thể grep chữ bên trong file).

**Quy ước trạng thái trong tên file:**
- `-current` = bản chuẩn hiện tại, dùng làm tham chiếu khi code UI.
- `-superseded` = bản cũ đã bị thay thế, chỉ để xem lịch sử tiến hóa — KHÔNG dùng làm chuẩn.
- `-rejected` = hướng đã bị user loại — KHÔNG đề xuất lại, KHÔNG dùng.

**Quy ước đặt tên:** `<màn hình>-<khái niệm>-<biến thể>-<trạng thái>.svg`, chữ thường, nối bằng gạch ngang, không dấu — để agent tìm bằng từ khóa là ra.

## 01-dashboard — Trang Dashboard

| File | Trạng thái | Mô tả |
|---|---|---|
| `dashboard-v1-overview-light-superseded.svg` | superseded | Dashboard v1 — bản phác đầu tiên. Bố cục bento đầu tiên: 4 KPI, biểu đồ lưu lượng & lỗi, ô Cần chú ý, Theo client/dây, Top leg, Hoạt động gần đây. |
| `dashboard-v2-cache-light-superseded.svg` | superseded | Dashboard v2 — đưa cache thành chỉ tiêu cấp 1. Thêm KPI Cache hit + tiền tiết kiệm, biểu đồ Chi phí & Cache (thực trả vs không cache), cột CACHE trong Top leg, cảnh báo cache tụt. |
| `dashboard-v3-request-error-light-superseded.svg` | superseded | Dashboard v3 — bổ sung họ Request và Lỗi. Biểu đồ Tổng hợp 2 tầng (Request & Lỗi trên, Chi phí & Cache dưới), KPI Lỗi 24h tách 5xx/4xx/timeout, cổng chặn không tính lỗi. |
| `dashboard-live-activity-light-current.svg` | current | Panel 'Hoạt động trực tiếp' của Dashboard (UI-SPEC §17): cột Request mới nhất (giờ · client · đường đi · badge · độ trễ · cache · chi phí, lỗi cuối chặng tô đỏ) + cột Lượt prompt mới nhất (chi phí lượt đậm, lượt đang chạy cập nhật tại chỗ); nút Tạm dừng/Dõi tiếp, bấm dòng nhảy sang Logs. |
| `dashboard-v4-light-superseded.svg` | superseded | Dashboard v4 LIGHT — đã thay bằng v5 (21/11/2026): còn vẽ khối tĩnh "Hoạt động gần đây" ở cuối trang thay vì panel realtime §17 ngay dưới KPI. Nội dung: + tab Tokens và token tuyệt đối (In/Out/Cache read/write), RPM/TPM trực tiếp, ô Theo provider kèm số dư ví. Tham khảo XingChi. |
| `dashboard-v4-dark-superseded.svg` | superseded | Dashboard v4 DARK — bản tối của v4, đã thay bằng v5. |
| `dashboard-v5-light-current.svg` | current | Dashboard v5 LIGHT — BẢN CHUẨN HIỆN TẠI (theme sáng). Vẽ lại theo UI-SPEC §17: TopBar 5 mục → PageHeader → KPI 4 thẻ → panel "Hoạt động trực tiếp" (Request mới nhất 8 dòng ~2/3 + Lượt prompt mới nhất 5 dòng ~1/3, SSE, Tạm dừng/Dõi tiếp) → ChartTile + Cần chú ý → 4 BottomTile. Bỏ khối tĩnh cuối trang của v4. |
| `dashboard-v5-dark-current.svg` | current | Dashboard v5 DARK — BẢN CHUẨN HIỆN TẠI (theme tối). Đúng bố cục v5 với bộ token tối. |
| `dashboard-v4-mobile-superseded.svg` | superseded | Dashboard v4 MOBILE — đã thay bằng v5. |
| `dashboard-v5-mobile-current.svg` | current | Dashboard v5 MOBILE — bản chuẩn khổ <640px (UI-SPEC §9 + §17): KPI 2×2 → panel trực tiếp chồng dọc (Request trên, Lượt dưới) → ChartTile → Cần chú ý (2 cảnh báo) → ô Provider → bottom nav. |
| `dashboard-live-activity-dark-current.svg` | current | Panel 'Hoạt động trực tiếp' — bản TỐI của bản current ở trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. |

## 02-routing-studio-canvas — Canvas Routing Studio

| File | Trạng thái | Mô tả |
|---|---|---|
| `template-create-dialog-current.svg` | current | Dialog '+ Template mới' của Routing Studio: tên template (chặn trùng), 'Bắt đầu từ' radio Dây trống / Sao chép dây template khác; Nhân bản mở cùng dialog chế độ sao chép; ⋮ có Đổi tên và Xóa (khóa khi đang được gán). |
| `canvas-drag-drop-sample-superseded.html` | superseded | Routing Studio — mẫu kéo thả đầu tiên. Phác thảo canvas kéo thả đầu tiên trước khi mô hình định tuyến được chốt. Chỉ còn giá trị lịch sử. |
| `canvas-condition-tree-rejected.svg` | rejected | Canvas cây điều kiện — ĐÃ LOẠI. Hướng cây điều kiện kiểu n8n: bị loại vì quá phức tạp (quyết định của user 19/11/2026). Không đề xuất lại. |
| `canvas-single-chain-global-error-law-superseded.svg` | superseded | Canvas dây đơn + Luật lỗi toàn cục. Một dây duy nhất + cổng theo thuộc tính + Luật lỗi TOÀN CỤC. Bị thay thế vì user yêu cầu kịch bản lỗi riêng từng leg và phân loại request ở đầu vào. |
| `canvas-four-chains-per-request-type-superseded.svg` | superseded | Canvas 4 dây theo loại request. Đã thay bởi mô hình template 1 dây duy nhất (user chốt lại 19/11/2026: không tách dây theo loại request, không gom cụm 4 dây). |
| `routing-studio-single-chain-light-superseded.svg` | superseded | Routing Studio bản template = 1 bộ dây cho mọi loại request (client bind 1 template). Đã thay vì user sửa lại: template = đúng 1 dây, gán theo ô client × loại request. |
| `routing-studio-lanes-light-current.svg` | current | Routing Studio — BẢN CHUẨN HIỆN TẠI: MỌI template hiện cùng lúc, mỗi template một LANE NGANG (leg xếp ngang, thẻ 158×64), các lane XẾP CHỒNG lên nhau dạng collapsible (dây 2 dưới dây 1); đầu lane có tên + số leg + badge lỗi/cache + 'Đang gán cho' + ⋮; inspector leg bên phải. |
| `routing-studio-vertical-stack-superseded.svg` | superseded | Routing Studio bản 1 dây, leg xếp chồng DỌC — thử tối 19/11/2026, bị loại (người dùng chốt lane ngang xếp chồng). |
| `routing-studio-3col-list-superseded.svg` | superseded | Routing Studio bản 3 cột danh sách template — thử tối 19/11/2026, bị loại cùng tối. |
| `routing-studio-template-light-superseded.svg` | superseded | Routing Studio bản dây NGANG một hàng + dropdown chọn template — đã thay bởi bản dây xếp dọc (2026-11-19). |
| `routing-studio-page-light-superseded.svg` | superseded | Trang Routing Studio bản 4 lane theo loại request — đã thay bởi bản 1 dây duy nhất. |
| `node-card-anatomy-current.svg` | current | Giải phẫu thẻ node (leg) trên canvas. Cấu trúc 3 lớp của một leg: chip năng lực, cổng điều kiện theo thuộc tính Allow/Block, kịch bản xử lý lỗi riêng. |
| `routing-studio-lanes-dark-current.svg` | current | Routing Studio — bản TỐI của bản lanes chuẩn ở trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. |
| `routing-studio-mobile-light-current.svg` / `routing-studio-mobile-dark-current.svg` | current | Routing Studio trên MOBILE (UI-SPEC §9): chế độ xem — lane thu gọn dạng danh sách, hàng leg ≥48px, xếp lại bằng ↑ ↓ (không kéo thả), thẻ duyệt commit của agent, inspector leg dạng dialog toàn màn hình, bottom nav 60px. Bổ sung 20/11/2026. |
| `node-card-anatomy-dark-current.svg` | current | Giải phẫu thẻ node — bản TỐI. Bổ sung 20/11/2026. |
| `template-create-dialog-dark-current.svg` | current | Dialog '+ Template mới' — bản TỐI. Bổ sung 20/11/2026. |

## 03-leg-editor — Khai báo & sửa leg

| File | Trạng thái | Mô tả |
|---|---|---|
| `error-script-editor-dialog-current.svg` | current | Dialog kịch bản xử lý lỗi riêng từng leg (UI-SPEC §11): một hàng mỗi lớp lỗi (5xx, 429, Timeout, Stream đứt, Key hết hạn mức, 4xx), chuỗi chip bước, preset, popover thêm bước, dòng trạng thái hợp lệ ở chân dialog. |
| `leg-attribute-declaration-form-current.svg` | current | Form khai báo leg — thuộc tính kèm Allow/Block. Dialog khai báo leg: mỗi thuộc tính (năng lực, max context, max output) có điều kiện Allow/Block riêng; mặc định lấy từ catalog. |
| `leg-attribute-time-pricing-window-current.svg` | current | Thuộc tính khung giờ giá (peak/sale). Khung giờ giá như một thuộc tính: giờ cao điểm ×2, giờ sale −10%, mỗi khung có Allow/Block riêng; hệ số chỉ vào hạch toán chi phí, không đổi thứ tự dây. |
| `error-script-editor-dialog-dark-current.svg` / `leg-attribute-declaration-form-dark-current.svg` / `leg-attribute-time-pricing-window-dark-current.svg` | current | Ba bản TỐI của các hình 03 (token tối UI-SPEC §3). Bổ sung 20/11/2026. |

## 04-theme — Theme

| File | Trạng thái | Mô tả |
|---|---|---|
| `theme-modern-clean-sample-current.svg` | current | Theme hiện đại sạch sáng/tối — mẫu token. Mẫu theme ĐÃ CHỐT (19/11/2026): hiện đại, sạch, sáng/tối bằng design tokens + color-scheme. |
| `theme-sakura-anime-rejected.svg` | rejected | Theme Sakura anime — ĐÃ LOẠI, KHÔNG DÙNG. Mẫu theme anime Sakura: user loại ngay ('cho bọn con gái'). Không dùng, không đề xuất lại. |

## 05-components — Component dùng chung (xem thêm `docs/design/COMPONENTS.md` và `UI-SPEC.md`)

| File | Trạng thái | Mô tả |
|---|---|---|
| `components-sheet-light-current.svg` / `components-sheet-dark-current.svg` | current | Bảng đặc tả trực quan: nút, badge, form, Allow/Block, bảng, toast, trạng thái rỗng, dialog — bản sáng và bản tối. |
| `components-popover-light-current.svg` / `components-popover-dark-current.svg` | current | Popover: menu hành động, tooltip, dropdown chọn nhanh — sáng và tối. |
| `components-collapsible-loading-light-current.svg` / `components-collapsible-loading-dark-current.svg` | current | Collapsible và Loading state — sáng và tối. |
| `components-scrollbar-light-dark-current.svg` | current | Scrollbar: một hình chứa cả panel sáng và panel tối. |
| `components-select-light-current.svg` | current | Component AC — Dropdown chọn (select): trạng thái đóng 36px/30px, danh sách mở (picker) với option đang chọn có ✓ + nền accent tint; customizable select `appearance: base-select`, fallback native. |
| `components-zaa-light-current.svg` | current | Component bổ sung từ trang Clients: Z ô gán template (select trong ô bảng, trạng thái "— chưa nối"), AA hộp ghi chú ngữ nghĩa (info/warning), pill "bắt buộc" của mục B. |
| `components-leg-card-light-current.svg` | current | Component O — Thẻ leg (node): giải phẫu thẻ + các trạng thái (đang chạy, tạm dừng, lỗi, được chọn). |
| `components-logs-vwx-light-current.svg` | current | Components V (ô đường đi), W (hàng tổng hợp lượt prompt), X (danh sách lần thử) của trang Logs. |
| `components-new-qrs-light-current.svg` | current | Components Q (nút liên kết ngoài), R (trường bí mật che — chỉ cho API key của provider), S (vùng nguy hiểm trong form sửa). |
| `components-adae-light-current.svg` / `components-adae-dark-current.svg` | current | Component AD — Thanh phân trang (Tổng dòng · select dòng/trang · cụm số trang rút gọn · ô Đi tới · pill "Có n dòng mới — về trang 1" khi LIVE) và Component AE — Thanh lọc nhanh (ô tìm + chip lọc + "Đang hiện n/m" + ✕ xóa lọc; ví dụ ở Studio và ở Clients). Bổ sung 20/11/2026. |
| `components-leg-card-dark-current.svg` / `components-logs-vwx-dark-current.svg` / `components-new-qrs-dark-current.svg` / `components-zaa-dark-current.svg` / `components-select-dark-current.svg` | current | Các bản TỐI của những component trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. |

## Tài liệu liên quan

- `docs/DESIGN.md` — toàn bộ quyết định thiết kế (mô hình định tuyến, cổng thuộc tính, kịch bản lỗi, agent surface, quy tắc UI).
- `skills/routing-studio-agent/SKILL.md` — skill cho agent thao tác Routing Studio.

## 06-providers-keys/
| File | Mô tả | Từ khóa |
|---|---|---|
| providers-keys-page-light-current.svg | Trang Providers & Keys: thẻ provider (topup + subscription), leg mở rộng ra key/tài khoản OAuth, ví lấy từ API, nút Nạp ví ↗ / Gói ↗ | providers, keys, oauth, wallet, subscription, quota |
| providers-keys-page-dark-current.svg | Bản TỐI của trang Providers & Keys (token tối UI-SPEC §3). Bổ sung 20/11/2026. | providers, keys, dark |

## 07-forms/
| File | Mô tả | Từ khóa |
|---|---|---|
| provider-form-dialog-current.svg | Dialog Thêm/Sửa provider: cách đăng nhập API key/OAuth, mô hình tính phí topup/subscription, URL nạp ví/quản lý gói | provider form, dialog, oauth, subscription |
| leg-model-form-dialog-current.svg | Dialog Thêm/Sửa model (leg): keys & tài khoản OAuth, thuộc tính & cổng, cửa sổ giá, preset kịch bản lỗi | leg form, model form, dialog, gates |
| provider-form-dialog-dark-current.svg / leg-model-form-dialog-dark-current.svg | Hai bản TỐI của các dialog trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. | forms, dark |

## 08-logs/
| File | Mô tả | Từ khóa |
|---|---|---|
| logs-page-light-current.svg | Trang Logs chế độ theo request: bộ lọc 2 hàng (ngày, client, provider, leg, key, lớp lỗi, đối soát), cột đường đi, chi tiết lần thử, giữ log 60 ngày | logs, request, filter, path |
| logs-turn-view-light-current.svg | Logs chế độ theo lượt prompt: mỗi lượt gồm nhiều request, cộng tokens/tiền/giá gốc/tiết kiệm | logs, turn, per-prompt cost |
| logs-error-tags-light-current.svg | Cách hiện hàng lỗi (nhuộm chỉ khi thất bại cuối cùng) + gắn tag cho request/lượt | logs, error rows, tags |
| logs-page-dark-current.svg / logs-turn-view-dark-current.svg / logs-error-tags-dark-current.svg | Ba bản TỐI của các hình Logs trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. | logs, dark |

## 09-clients/
| File | Mô tả | Từ khóa |
|---|---|---|
| clients-page-light-current.svg | Trang Clients: quản lý client (token hiện rút gọn cho gọn nhưng KHÔNG phải bí mật — xem/sao chép tự do bất cứ lúc nào, không che kiểu masked-secret; quy tắc che §R chỉ áp dụng cho API key của provider) + bật/tắt client + ma trận gán template theo ô client × loại request; TEXT_TOOL bắt buộc, 3 loại còn lại "— chưa nối" tự do; số req/chi phí khớp Dashboard | clients, assignment, token, mandatory |
| client-add-dialog-current.svg | Dialog Thêm client (560px): tên *, template TEXT_TOOL bắt buộc (pill đỏ), 3 dây tùy chọn, hộp ghi chú token; token tự sinh khi lưu, xem/sao chép lại tự do | add client, dialog, token |
| client-edit-dialog-current.svg | Dialog Sửa client (560px): tên *, 4 select gán, dòng Token client (Hiện/Sao chép/Đổi), vùng nguy hiểm — Xóa khóa khi client đang bật kèm lý do | edit client, dialog, danger zone, delete |
| clients-page-dark-current.svg / client-add-dialog-dark-current.svg / client-edit-dialog-dark-current.svg | Ba bản TỐI của các hình Clients trên (token tối UI-SPEC §3). Bổ sung 20/11/2026. | clients, dark |

## 10-command-box/

| File | Trạng thái | Mô tả |
|---|---|---|
| `command-box-light-current.svg` | current | Hộp lệnh ngôn ngữ tự nhiên trong palette ⌘K: gõ câu lệnh → thẻ xác nhận lệnh AI (component AB) với danh sách hành động + mô phỏng + Commit; hai biến thể hỏi lại bằng chip và trả lời tra cứu tại chỗ (UI-SPEC §16). |
| `command-box-dark-current.svg` | current | Hộp lệnh ⌘K — bản TỐI (token tối UI-SPEC §3). Bổ sung 20/11/2026. |
