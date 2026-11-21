# spec.md — nh-table (Data Table) — mục E

**Tag:** `<nh-table>` · **Class:** `NhTable`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-table.test.ts` 4/4 PASS, `tsc && vite build` PASS, Visual QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + đo căn hàng `.sc-grid-2` `0px` + tương tác `nh-row-click`/`nh-sort-change` + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §E · `design.svg` (snapshot từ `docs/design/components/data-table/design.svg`)

## Mục đích & phạm vi

Bảng dữ liệu chuẩn dùng chung cho NH Router (Dashboard Top Templates, Logs, Clients, Dialog chi tiết), hỗ trợ hai mật độ hiển thị (`default` 40px và `compact` 34px), căn phải cột số với `tabular-nums`, cột tên nhấn mạnh (`emphasis`), hàng bấm được mở chi tiết và sắp xếp cột tùy chọn.

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `columns` | `NhTableColumn<T>[]` | `[]` | Cấu hình cột: `{ key, label, align?, emphasis?, numeric?, rowHeader?, width?, sortable?, render? }` |
| `rows` | `T[]` | `[]` | Mảng dữ liệu từng hàng |
| `caption` | `string` | `''` | Tên truy cập của bảng (`<caption>`) — luôn gán để screen reader đọc được ngữ cảnh bảng |
| `showCaption` | `boolean` | `false` | Hiện `<caption>` trực quan phía trên bảng (mặc định ẩn `.nh-table__caption--sr`) |
| `compact` | `boolean` | `false` | Bản gọn (hàng `min-block-size: 2.125rem` / 34px) dùng cho bảng phụ hoặc trong dialog |
| `clickable` | `boolean` | `false` | Hàng bấm được (`cursor: pointer`, hover `--surface-muted`, phát `nh-row-click`) |
| `rowKey` | `string \| ((row: T, index: number) => string)` | `'id'` | Khóa định danh hàng để render ổn định |
| `sortKey` | `string` | `''` | Key cột đang sắp xếp |
| `sortDirection` | `'asc' \| 'desc' \| 'none'` | `'none'` | Hướng sắp xếp hiện tại (gắn `aria-sort` lên `<th>`) |
| `emptyText` | `string` | `'Chưa có dữ liệu.'` | Văn bản hiển thị khi `rows` rỗng |

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-row-click` | `{ row: T, index: number }` | Khi `clickable=true` và người dùng bấm vào hàng (hoặc kích hoạt nút hàng bằng `Enter`/`Space`), bỏ qua nếu click trúng phần tử tương tác con (`button`, `a`, `input`, `select`, `textarea`) (`bubbles: true`) |
| `nh-sort-change` | `{ key: string, direction: 'asc' \| 'desc' }` | Khi người dùng bấm tiêu đề cột có `sortable=true` (`bubbles: true`) |

## Hành vi & Accessibility

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- Tuân thủ semantic HTML bảng dữ liệu (`modern-web-guidance` `accessibility`): dùng thẻ gốc `<table>`, `<caption>`, `<thead>`, `<tbody>`, `<tr>`, `<th scope="col">` (hoặc `<th scope="row">` khi `column.rowHeader=true`), `<td>`. Không dùng `<div>`/`role="grid"` thay thế bảng dữ liệu.
- Bảng bọc trong `.nh-table__scroll` (`overflow-x: auto; max-inline-size: 100%;`) với `role="region"` và `aria-label` (lấy từ `caption` hoặc mặc định `"Bảng dữ liệu"`) để không tràn ngang trên viewport 390px và giữ thanh cuộn mảnh chuẩn mục M.
- Khi `clickable=true`: click chuột trên `<tr>` phát `nh-row-click`; cột đầu tiên bọc nội dung trong `<button type="button" class="nh-table__row-btn">` để người dùng bàn phím `Tab` vào và bấm `Enter`/`Space` kích hoạt hàng đúng chuẩn semantic mà không làm mất vai trò `<tr>` của bảng.
- Cột có `numeric=true` hoặc `align='right'` tự căn phải (`text-align: end`) và bật `font-variant-numeric: tabular-nums`.
- Cột `sortable=true`: render `<button type="button" class="nh-table__sort-btn">` trong `<th scope="col" aria-sort="ascending|descending|none">` kèm ký hiệu hướng (`↑`/`↓`/`↕`, `aria-hidden="true"`).
- Chiều cao hàng dùng `min-block-size` (`2.5rem` mặc định, `2.125rem` bản `compact`, tự nâng lên `3rem` / 48px ở `@media (pointer: coarse)` theo `modern-web-guidance` `form-factor-adaptation`).
- CSS đặt tại `nh-table.styles.ts`, mọi selector bắt đầu bằng `.nh-table`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`. Dùng tên class `.nh-table__el` thay cho `.nh-table` trần trên `<table>` để tránh xung đột với class `.nh-table` tạm thời trong `app.css`.

## Sai lệch đã biết so với §E & Ghi dấu theo dõi (`2026-11-21`)

- **Cố ý giữ khác mockup `design.svg` để tuân thủ tối thượng `modern-web-guidance` & `UI-SPEC.md`:**
  - **Đường kẻ dưới header & hàng (`UI-SPEC §2`, `COMPONENTS.md §E`):** Dùng `var(--border)` thay cho `#cbd5e1` / `#f1f5f9` cố định trong SVG minh họa để đồng bộ cả Light và Dark theme.
  - **Màu chữ header (`tokens.css`):** Dùng `var(--faint)` (`#526077` trên nền `#ffffff` đạt `6.24:1` WCAG AA) thay cho `#94a3b8` trong SVG minh họa (chỉ đạt ~`2.56:1`).
  - **Touch target & Scale (`form-factor-adaptation`, `respect-os-text-scale`):** Dùng `min-block-size` đơn vị `rem` và nâng hàng lên `3rem` (48px) ở `@media (pointer: coarse)`.
- **Trạng thái nghiệm thu:** Đã nghiệm thu trực quan trên `showcase.html` (Light/Dark, Desktop/Mobile 390px, đo `getBoundingClientRect().top` cặp `.sc-grid-2` chênh `0px`, chiều cao hàng chuẩn `40.5–41px`, đã điều chỉnh `.nh-table--compact .nh-table__cell-inner` lên `min-block-size: 1.5rem` để đảm bảo mọi hàng bản gọn đạt `>= 34px`, tương tác `nh-row-click` & `nh-sort-change`, `0` console errors). Chưa kiểm thử thực tế trên thiết bị cảm ứng (`@media (pointer: coarse)`) và chế độ High Contrast (`@media (forced-colors: active)`).
