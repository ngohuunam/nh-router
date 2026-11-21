# spec.md — nh-toast (Toast thông báo) — mục F

**Tag:** `<nh-toast>` · **Class:** `NhToast`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-toast.test.ts` 5/5 PASS, `tsc && vite build` PASS, Browser QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + Top Layer `:popover-open` + modal `<dialog>` deferral + tích hợp `<nh-table>` §E + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §F · `design.svg` (snapshot từ `docs/design/components/toast/design.svg`)

## Mục đích & phạm vi

Hiển thị thông báo trạng thái ngắn hạn không chặn thao tác (không giới hạn trần số toast chồng mặc định, đặt ở góc phải dưới màn hình) sau khi người dùng thực hiện hành động hoặc khi có sự kiện nền (lưu bản nháp, lỗi provider, cảnh báo quota, mô phỏng).

## Props & Public API

| Prop / Method | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `maxVisible` | `number` | `0` | Giới hạn số toast hiển thị đồng thời (`<= 0` = không giới hạn trần theo quyết định 2026-11-21; `> 0` = đẩy toast cũ nhất khi vượt ngưỡng) |
| `defaultDurationMs` | `number` | `8000` | Thời gian tự tắt (ms) cho `success` / `info` / `warning` (chốt `8000ms` ngày 2026-11-19) |
| `toasts` | `NhToastItem[]` | `[]` | Danh sách toast đang hiển thị (chỉ đọc / quản lý qua `push`, `dismiss`, `dismissAll`) |
| `push(input)` | `(input: NhToastInput) => string` | — | Đẩy toast mới; tự hoãn vào hàng đợi nếu đang có modal `<dialog>` mở; trả về `id` toast |
| `dismiss(id)` | `(id: string) => void` | — | Đóng 1 toast theo `id` (chuyển focus sang toast kế tiếp hoặc trả focus về phần tử trước đó nếu toast đang giữ focus) |
| `dismissAll()` | `() => void` | — | Dọn sạch toàn bộ chồng toast (kể cả `error`) và hàng đợi |

### Kiểu `NhToastInput`

- `id?: string`
- `variant?: 'success' | 'info' | 'warning' | 'error'` (mặc định `'info'`)
- `title: string`
- `description?: string`
- `actionLabel?: string` (nút hành động phụ tùy chọn — chỉ dùng cho thao tác đã có sẵn trên UI)
- `durationMs?: number` (mặc định `8000` cho `success`/`info`/`warning`; `error` luôn là `0`/vô hạn — không bao giờ tự tắt)
- `triggerEl?: HTMLElement | null` (phần tử kích hoạt để trả focus khi đóng thủ công)

## States nội bộ

- `_toasts`: mảng toast đang hiển thị (không giới hạn trần khi `maxVisible <= 0`).
- `_pendingQueue`: hàng đợi toast khi đang có modal `<dialog>` mở trên trang.
- `_timers`: map lưu trạng thái đếm ngược (`remainingMs`, `startedAt`, `timerId`, `pausedReasons: Set<'focus' | 'hover'>`) cho từng toast không phải `error`.
- `_lastFocusBeforeToast`: phần tử giữ focus trước khi người dùng đi vào vùng toast (hoặc `triggerEl`).

## Events phát (bubbles: true)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-toast-dismiss` | `{ id: string; reason: 'manual' \| 'timeout' \| 'overflow' }` | Khi một toast bị đóng bởi nút ✕, hết giờ hoặc bị đẩy ra do vượt quá `maxVisible` |
| `nh-toast-clear` | `{ count: number }` | Khi người dùng bấm nút `"Tắt hết"` |
| `nh-toast-action` | `{ id: string }` | Khi người dùng bấm nút hành động phụ trên toast |

## Hành vi & Accessibility (`modern-web-guidance`: `persistent-toast-notifications`, `animate-to-from-top-layer`)

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- **Top Layer `popover="manual"`:** Container chồng toast `<div class="nh-toast__stack" popover="manual" role="region" aria-label="Thông báo">` mở bằng `showPopover()` khi có ≥ 1 toast và đóng bằng `hidePopover()` khi rỗng (fallback an toàn `[data-open]` khi môi trường không có `showPopover`). Không dùng `popover="auto"` để tránh light-dismiss làm mất toast khi người dùng click vùng khác.
- **Modal suppression (`persistent-toast-notifications`):** Khi đang có `<dialog>` modal mở (`document.querySelector('dialog:modal, dialog[open]')`), mọi `push()` mới được giữ trong `_pendingQueue` (không bắn nền vì nền bị `inert`) và tự động xả ra ngay khi dialog đóng.
- **Thông báo cho Screen Reader (`ariaNotify()` + live region fallback):** Gọi `document.ariaNotify?.(text)` chỉ chứa văn bản thông báo (`title` + `description`, thêm `". Có hành động"` nếu có `actionLabel`, không đọc tên nút đóng); đồng thời cập nhật fallback `<div class="nh-toast__live" aria-live="polite" aria-atomic="true">` đặt sẵn trong DOM.
- **Thời gian & Tạm dừng khi focus (chốt 2026-11-19):**
  - `success` / `info` / `warning` tự tắt sau **8 giây** (`8000ms`), **tạm dừng đếm ngược** khi focus bàn phím nằm trong toast (`focusin`) hoặc con trỏ đang hover (`pointerenter`), và đếm tiếp phần thời gian còn lại khi focus rời khỏi toast (`focusout`) / chuột rời (`pointerleave`).
  - `error` **KHÔNG BAO GIỜ tự tắt** (bỏ qua mọi `durationMs`), chỉ mất khi người dùng bấm ✕ hoặc `"Tắt hết"`.
- **Nút đóng & quản lý focus:** Mọi toast có nút ✕ (`type="button"`, `aria-label="Đóng thông báo"`), vùng bấm tối thiểu `28px` (`1.75rem`) trên desktop và `44px` (`2.75rem`) trên `@media (pointer: coarse)`. Nếu người dùng bấm đóng toast đang giữ focus, chuyển focus sang toast kế tiếp (hoặc trước đó nếu là toast cuối), hoặc trả focus về phần tử kích hoạt/trước đó khi chồng rỗng.
- **Nút "Tắt hết":** Tự động hiện phía trên chồng toast khi có **từ 2 toast trở lên**; một bấm dọn sạch cả chồng (kể cả `error`).
- **Animation Top Layer & Reduced Motion:** Entry/exit dùng `@starting-style`, `transition-property: opacity, transform, display, overlay`, `transition-behavior: allow-discrete;` tách riêng sau `transition`, và `@media (prefers-reduced-motion: reduce)` bỏ transform chỉ giữ fade ngắn `0.1s`.
- **Reflow & Giới hạn chiều cao (`WCAG 1.4.4 / 1.4.10 / 1.4.12`):** Chiều rộng `min(20rem, calc(100vw - 2rem))`, giới hạn chiều cao `max-block-size: min(22rem, 45dvh)` (`overflow-y: auto; overscroll-behavior: contain`, `flex-shrink: 0` trên từng toast, nút `"Tắt hết"` sticky ở đỉnh), tự xuống dòng (`overflow-wrap: anywhere`), hỗ trợ `@media (forced-colors: active)`.
- CSS đặt tại `nh-toast.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`; mọi selector bắt đầu bằng `.nh-toast`.

## Sai lệch đã biết so với §F

- Mockup `design.svg` ghi chú cũ `"Tối đa 3 toast chồng"`, nhưng người dùng đã chốt **không giới hạn trần** (`maxVisible = 0`) ngày 2026-11-21; `COMPONENTS.md` §F đã được đồng bộ, giữ nguyên snapshot `design.svg` gốc.
- Môi trường test `jsdom` chưa hỗ trợ đầy đủ Top Layer `showPopover()` / `hidePopover()`, nên component đồng bộ song song `[data-open]` để test hành vi DOM; cần xác nhận Top Layer & animation thực tế trên Chromium trong Showcase.
- Chưa kiểm thử thực tế với trình đọc màn hình hỗ trợ `ariaNotify()` gốc; hiện kiểm tra qua mock `document.ariaNotify` và fallback `aria-live="polite"`.
