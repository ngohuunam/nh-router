# spec.md — nh-button (Nút bấm) — mục A

**Tag:** `<nh-button>` · **Class:** `NhButton`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-button.test.ts` 8/8 PASS, `tsc && vite build` PASS, Visual QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §A · `design.svg` / `design-dark.svg` (snapshot từ `docs/design/mockups/05-components/components-sheet-{light,dark}-current.svg`)

## Mục đích & phạm vi

Nút bấm chuẩn hóa dùng chung cho mọi màn hình và dialog của NH Router. Hỗ trợ 5 biến thể ngữ nghĩa (`primary`, `secondary`, `ghost`, `danger`, `secondary-danger`), 2 kích thước (`md`, `sm`), trạng thái `disabled` / `loading`, nút chỉ có icon (`iconOnly`), và Invoker Commands (`commandfor` / `command`).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'primary' \| 'secondary' \| 'ghost' \| 'danger' \| 'secondary-danger'` | `'secondary'` | Biến thể màu sắc và độ nhấn theo `COMPONENTS.md` §A |
| `size` | `'md' \| 'sm'` | `'md'` | Kích thước nút (`md`: min-block-size 2rem; `sm`: 1.75rem) |
| `type` | `'button' \| 'submit' \| 'reset'` | `'button'` | Thuộc tính `type` của `<button>` gốc; mặc định `'button'` tránh submit nhầm |
| `label` | `string` | `''` | Nhãn văn bản của nút (nếu rỗng khi khởi tạo sẽ lấy `textContent` ban đầu trong Light DOM) |
| `disabled` | `boolean` | `false` | Vô hiệu hóa tương tác nhưng giữ viền/nhãn đọc được |
| `loading` | `boolean` | `false` | Hiện trạng thái đang xử lý (icon spinner `aria-hidden="true"`, set `aria-busy="true"`, chặn click) |
| `iconOnly` | `boolean` | `false` | Nút chỉ chứa icon (vuông, tối thiểu 24×24px; bắt buộc có `ariaLabel`) |
| `icon` | `TemplateResult \| null` | `null` | Icon Lit template (16px, bọc trong `.nh-button__icon` với `aria-hidden="true"`) |
| `ariaLabel` | `string` | `''` | Thuộc tính `aria-label` (bắt buộc khi `iconOnly` là `true`) |
| `commandfor` | `string` | `''` | Thuộc tính `commandfor` (Invoker Commands API) truyền thẳng xuống `<button>` |
| `command` | `string` | `''` | Thuộc tính `command` (Invoker Commands API) truyền thẳng xuống `<button>` |

## States nội bộ

- `_fallbackLabel`: chuỗi văn bản trích từ `this.textContent` trước lần render đầu tiên (dùng khi caller viết `<nh-button>Lưu</nh-button>` thay vì truyền prop `label`).

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-click` | `{ originalEvent: MouseEvent }` | Khi người dùng click vào nút ở trạng thái không `disabled` và không `loading` (bubbles: `true`) |

*(Lưu ý: click event gốc của `<button>` vẫn nổi tự nhiên trong Light DOM; `nh-click` chỉ phát khi không bị chặn bởi `loading`/`disabled`.)*

## Hành vi & Accessibility

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- Chứa 1 thẻ `<button>` gốc duy nhất mang class `.nh-button` cùng các modifier `.nh-button--<variant>`, `.nh-button--<size>`, `.nh-button--icon-only`, `.nh-button--loading`.
- Khi `loading === true`: nút đặt `aria-busy="true"` và `aria-disabled="true"` (KHÔNG đặt `disabled` thật để giữ nguyên focus theo `modern-web-guidance` `custom-button-actions`/`accessibility`), chặn click/Enter/Space trong JS; hiển thị spinner SVG 16px `aria-hidden="true"` trước nhãn và giữ nguyên màu nền của variant.
- Khi `disabled === true`: nút có thuộc tính `disabled` thật trên `<button>`, nền `--border`, chữ `--muted`, viền `transparent`, `cursor: default`, không phát `nh-click`.
- Viền nút `Secondary` và `Secondary-danger` bắt buộc giữ `--border-strong` (≥ 3:1 theo `modern-web-guidance` `color` / WCAG 1.4.11).
- Trạng thái `:active` dùng `color-mix(in oklab, ...)` (tránh `in oklch` theo cảnh báo Chromium của guide `color`).
- Trạng thái `:focus-visible` dùng `outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent)` kèm fallback `@media (forced-colors: active)` (`outline: 2px solid Highlight; outline-offset: 2px`).
- Icon đi kèm văn bản luôn bọc trong phần tử có `aria-hidden="true"`.
- Mọi màu sắc, bo góc, kích thước dùng CSS custom properties từ `tokens.css`; CSS đặt tại `nh-button.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`.
- Không dùng selector toàn cục (`button {}`, `* {}`) — mọi rule CSS bắt đầu bằng `.nh-button`.

## Sai lệch đã biết so với §A

- Đã nghiệm thu trực quan trên `showcase.html` (Light/Dark, Desktop/Mobile 390px, tương tác click & loading).
- Chưa kiểm thử thực tế trên thiết bị cảm ứng (`@media (pointer: coarse)`) và trình duyệt có/không hỗ trợ native Invoker Commands (`commandfor`/`command`).
