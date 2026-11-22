# spec.md — nh-loading (Trạng thái tải & Mất kết nối) — mục L

**Tag:** `<nh-loading>` · **Class:** `NhLoading`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §L · `design.svg` (snapshot từ `docs/design/components/loading-state/design.svg`)

## Mục đích & phạm vi

Thể hiện đầy đủ các trạng thái tải bất đồng bộ theo §L:
- `skeleton`: giữ đúng khung kích thước thật (`kpi`, `chart`, `table-row`, `leg-card`, `text`) tránh CLS = 0; mặc định trì hoãn `delayMs = 300`ms chống chớp khi mạng nhanh.
- `progress`: thanh tiến trình `<progress>` gốc (determinate khi có `value`, indeterminate khi `value === null`).
- `error`: khối báo lỗi tải dữ liệu kèm nút `"Thử lại"`.
- `live-lost`: badge warning trạng thái mất kết nối LIVE (`"Đang kết nối lại… (lần n)"` + mốc dữ liệu).

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'skeleton' \| 'progress' \| 'error' \| 'live-lost'` | `'skeleton'` | Biến thể hiển thị |
| `preset` | `'kpi' \| 'chart' \| 'table-row' \| 'leg-card' \| 'text'` | `'text'` | Khung skeleton giữ đúng kích thước |
| `rows` | `number` | `3` | Số dòng skeleton |
| `value` | `number \| null` | `null` | Giá trị progress (`null` = indeterminate) |
| `max` | `number` | `100` | Giá trị tối đa progress |
| `label` | `string` | `'Đang tải dữ liệu'` | Nhãn truy cập cho `<progress>` / vùng tải |
| `errorMessage` | `string` | `''` | Thông báo lỗi khi `variant="error"` |
| `retryLabel` | `string` | `'Thử lại'` | Nhãn nút thử lại |
| `attempt` | `number` | `1` | Số lần thử kết nối lại LIVE |
| `lastUpdated` | `string` | `''` | Mốc giờ dữ liệu gần nhất (`HH:MM:SS`) |
| `delayMs` | `number` | `300` | Độ trễ trước khi lộ skeleton (0 = hiện ngay) |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-retry` | `{}` | Bấm nút Thử lại ở biến thể `error` |

## Hành vi & Accessibility (`modern-web-guidance`: `progress`, §L)

- Light DOM, `shadowRoot === null`.
- `<progress>` gốc không đặt `tabindex`, tách riêng 2 rule `::-webkit-progress-value` và `::-moz-progress-bar`, không gộp chung; không đặt text fallback bên trong `<progress>`.
- Dưới `@media (prefers-reduced-motion: reduce)`: `.nh-skeleton` đứng yên; `progress:indeterminate` **giảm tốc xuống 8s** (tuyệt đối KHÔNG `animation: none` để tránh rộng `0px` trên Chromium).
- Dùng `aria-hidden="true"` cho khối skeleton trang trí và kèm `<span class="nh-loading__sr" role="status">` thông báo trạng thái.
