# spec.md — nh-empty-state (Trạng thái rỗng) — mục G

**Tag:** `<nh-empty-state>` · **Class:** `NhEmptyState`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-empty-state.test.ts` 5/5 PASS, `tsc && vite build` PASS ~1.2s, Browser QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + cặp đối lập cùng hàng chênh `top` 0px + tích hợp ô `<nh-table>` §E (click nút không bắn `nh-row-click`, event log xác nhận) + đối chiếu `modern-web-guidance` guide `icons` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §G · `design.svg` (snapshot từ `docs/design/components/empty-state/design.svg`)

## Mục đích & phạm vi

Khối trạng thái rỗng đặt giữa ô/danh sách/bảng khi chưa có dữ liệu hoặc bộ lọc không trả kết quả:
icon + tiêu đề + mô tả + nút hành động. Văn án bắt buộc nói rõ **"chưa có gì + cách tạo/khắc phục"**
(§G quy tắc — không để ô trống trơn không lời giải thích). Dùng trong mọi screen có danh sách
(Dashboard, Routing Studio, Providers & Keys, Logs, Clients); bên trong `<nh-table>` §E đã có
`empty-text` riêng cho hàng trống — `<nh-empty-state>` dùng cho khối lớn hơn (card, panel,
kết quả lọc ngoài bảng).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `heading` | `string` | `''` | Tiêu đề "chưa có gì" (0.8125rem/600, màu `--text`) — ví dụ "Chưa có template nào" |
| `description` | `string` | `''` | Mô tả cách tạo/khắc phục (0.6875rem, màu `--muted`); rỗng → không render dòng này |
| `icon` | `TemplateResult \| null` | `null` | Icon Lucide lưới 24, stroke 2, hiển thị 32px (`2rem`), màu `--faint`, `aria-hidden="true"`; `null` → không render vùng icon |
| `actionLabel` | `string` | `''` | Nhãn nút hành động Primary bản nhỏ; rỗng → không render nút. Nút tái dùng `<nh-button variant="primary" size="sm">` (§A đã APPROVED) |

## Events phát (bubbles: true)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-empty-state-action` | `{}` (chưa cần payload) | Khi người dùng bấm nút hành động (`actionLabel` không rỗng) |

## States nội bộ

Không có — component thuần hiển thị (presentational), mọi nội dung đến từ props.

## Hành vi & Accessibility (đối chiếu `modern-web-guidance` guide `icons`)

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- Cấu trúc DOM: `<div class="nh-empty-state" role="status">` → `[icon]` → `<p class="nh-empty-state__heading">` → `<p class="nh-empty-state__description">` → `<nh-button>` (tùy props).
- **`role="status"`** (implicit `aria-live="polite"`, `aria-atomic="true"`): khi khối rỗng xuất hiện sau khi nạp dữ liệu/bộ lọc trả về 0 kết quả, screen reader tự đọc trọn tiêu đề + mô tả; khi hiển thị tĩnh từ lúc tải trang thì không bị đọc thừa.
- **Icon trang trí (`guide icons`):** inline SVG được bọc `<span class="nh-empty-state__icon" aria-hidden="true">` — tiêu đề đã mang toàn bộ thông tin; icon cần tương phản ≥ 3:1 với nền (token `--faint` trên `--surface`: light `#526077`/`#ffffff` ≈ 6.3:1, dark `#8496ae`/`#111c33` ≈ 5.6:1 — đạt cả 2 scheme).
- **Nút hành động** tái dùng `nh-button` (§A): touch target, focus ring, `nh-click` đã chuẩn hóa; click nút không lan thành hành vi khác (bên trong `<nh-table>`, `handleRowClick` đã lọc `button`).
- **Bố cục:** flex cột căn giữa, `text-align: center`; mô tả giới hạn `max-inline-size: 30rem` + `overflow-wrap: anywhere` (WCAG 1.4.10 reflow, không tràn mobile 390px); padding ≥ 1.5rem mỗi phía.
- **Không animation riêng** — khối tĩnh, chỉ đổi layout theo viewport; không vi phạm `prefers-reduced-motion`.
- **Forced Colors Mode:** toàn bộ màu qua token `tokens.css`; icon dùng `currentColor` nên tự theo màu chữ hệ thống.
- CSS đặt tại `nh-empty-state.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`; mọi selector bắt đầu bằng `.nh-empty-state`.

## Sai lệch đã biết so với §G

- Mockup vẽ icon là vòng tròn + dấu cộng tách riêng; triển khai nhận **bất kỳ** icon Lucide nào qua prop `icon` (caller tự chọn icon ngữ cảnh, ví dụ `circle-plus` cho "tạo template", `search` cho "lọc không ra kết quả") — đúng tinh thần §G, không khóa icon cứng.
- Mockup ghi màu icon `#94a3b8` (hex cũ trước WCAG audit) → dùng token `--faint` đã audit (nguyên tắc ưu tiên tối thượng guide §3: MWG + `tokens.css` > mockup).
- Chưa verify trên screen reader thực tế (chỉ kiểm tra cấu trúc DOM + `role="status"`); sẽ ghi nhận thêm khi QA trình duyệt nếu phát hiện sai lệch.
