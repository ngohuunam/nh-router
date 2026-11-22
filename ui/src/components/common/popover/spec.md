# spec.md — nh-popover (Popover: Menu, Tooltip & Dropdown) — mục J

**Tag:** `<nh-popover>` · **Class:** `NhPopover`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §J · `design.svg` (snapshot từ `docs/design/components/popover/design.svg`)

## Mục đích & phạm vi

Lớp nổi ngữ cảnh dựa trên **Popover API gốc** (`popover="auto"` / `popover="hint"`), thay thế mọi div nổi tự chế. Phân tách 3 chế độ:
- `menu`: menu hành động (`popover="auto"`, Invoker Commands `commandfor` + `command="toggle-popover"`, `<div focusgroup="menu nomemory">`, `<hr>` phân nhóm).
- `tooltip`: giải thích ngắn (`popover="hint"`, `interestfor` + `--interest-delay-start: 0.3s`, không chứa nút bấm).
- `dropdown`: chọn nhanh mục 2 dòng (`popover="auto"`, tự bật `<search>` khi `items.length > 8` hoặc `searchable`, mục vô hiệu dùng `aria-disabled="true"` kèm lý do).

## Props & Public API

| Prop / Method | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `mode` | `'menu' \| 'tooltip' \| 'dropdown'` | `'menu'` | Chế độ hiển thị & ngữ nghĩa ARIA |
| `triggerLabel` | `string` | `''` | Nhãn nút kích hoạt (`trigger-label`) |
| `triggerVariant` | `'primary' \| 'secondary' \| 'ghost' \| 'danger' \| 'secondary-danger'` | `'secondary'` | Biến thể nút kích hoạt (`nh-button` styling) |
| `triggerSize` | `'md' \| 'sm'` | `'sm'` | Cỡ nút kích hoạt |
| `triggerIcon` | `TemplateResult \| null` | `null` | Icon trong nút kích hoạt |
| `iconOnly` | `boolean` | `false` | Nút chỉ icon (ví dụ `⋮`, bắt buộc có `ariaLabel`) |
| `ariaLabel` | `string` | `''` | Tên truy cập của trigger |
| `disabled` | `boolean` | `false` | Khóa nút kích hoạt |
| `items` | `NhPopoverItem[]` | `[]` | Danh sách mục cho `menu` / `dropdown` |
| `tooltipText` | `string` | `''` | Nội dung giải thích cho `mode="tooltip"` |
| `searchable` | `boolean` | `false` | Hiện `<search>` lọc ở đầu dropdown (tự bật khi `items.length > 8`) |
| `searchPlaceholder` | `string` | `'Tìm nhanh...'` | Placeholder ô tìm kiếm |
| `popoverId` | `string` | tự sinh | `id` gắn lên thẻ `[popover]` |
| `placement` | `'bottom-start' \| 'bottom-end'` | `'bottom-end'` | Căn lề ưu tiên với CSS Anchor Positioning |
| `body` | `TemplateResult \| null` | `null` | Nội dung tùy biến (nếu caller tự render thân dropdown) |
| `open()` / `close()` / `toggle()` | `() => void` | — | Điều khiển lập trình khi cần |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-popover-select` | `{ id: string, item: NhPopoverItem }` | Chọn một mục hợp lệ (không disabled) trong `menu` / `dropdown` |
| `nh-popover-toggle` | `{ open: boolean }` | Khi popover mở hoặc đóng |
| `nh-popover-search` | `{ query: string }` | Khi gõ vào ô tìm kiếm trong `dropdown` |

## Hành vi & Accessibility (`modern-web-guidance`: `menu`, `viewport-aware-dropdowns`, `interest-triggered-tooltips`, `animate-to-from-top-layer`)

- Light DOM (`createRenderRoot() { return this; }`), `shadowRoot === null`.
- Đặt `[popover]` **ngay sau trigger** để tránh trình duyệt tự sinh `aria-details`.
- Dùng `commandfor` + `command="toggle-popover"` (không dùng `popovertarget` chung với `commandfor`), kèm fallback click khi `!('commandForElement' in HTMLButtonElement.prototype)` và `[data-open]` fallback cho jsdom.
- Menu dùng `<div focusgroup="menu nomemory">` không gán sẵn `role="menu"`/`role="menuitem"` trừ khi `!('focusGroup' in HTMLElement.prototype)` (khi đó fallback tự gán role và xử lý `ArrowUp`/`ArrowDown`/`Home`/`End`, bỏ qua `<hr>` và mục `disabled`/`aria-disabled="true"`).
- Tooltip dùng `popover="hint"` + `interestfor` kèm fallback `beforetoggle` (`auto` khi thiếu `hint`) và listener hover/focus có trễ 300ms khi thiếu `interestForElement`.
- Anchor Positioning (`position-area`, `position-try-fallbacks`) bọc trong `@supports (position-area: block-end)`; trong `@supports not (position-area: block-end)` giữ `position: fixed; inset: auto; margin: 0` và định vị bằng `getBoundingClientRect()` kẹp trong viewport.
- Animation top-layer 150ms qua `@starting-style` + `display, overlay` + `transition-behavior: allow-discrete;` tách dòng, tắt trượt ở `prefers-reduced-motion: reduce`.
- Kích thước (`max-inline-size`, `max-block-size`) KHÔNG gate theo `:popover-open`.
