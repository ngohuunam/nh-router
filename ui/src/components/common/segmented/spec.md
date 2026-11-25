# spec.md — nh-segmented (Segmented Control) — mục D

**Tag:** `<nh-segmented>` · **Class:** `NhSegmented`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-segmented.test.ts` 5/5 PASS, `tsc && vite build` PASS, Visual QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + đo căn hàng `0px` + keyboard `ArrowRight` + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §D · `design.svg` (snapshot từ `docs/design/components/router-controls/design.svg`)

## Mục đích & phạm vi

Điều khiển chọn đơn (single-select) dạng thanh phân đoạn dùng chung cho NH Router:
1. **`variant="default"`**: chọn khoảng thời gian (`1H` / `24H` / `7D` / `30D`) hoặc bất kỳ nhóm tùy chọn đơn nào truyền qua `options`.
2. **`variant="allow-block"`**: cổng thuộc tính Allow / Block trong Routing Studio & Leg Editor (tự cung cấp 2 tùy chọn `allow` / `block` nếu không truyền `options`; hỗ trợ nhãn phụ `hint` bên phải như `"mặc định từ catalog"` hoặc `"đang chặn (khác mặc định)"`).

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'default' \| 'allow-block'` | `'default'` | Chế độ hiển thị và mặc định tùy chọn |
| `options` | `NhSegmentedOption[]` | `[]` | Danh sách `{ value, label, disabled?, tone? }`; nếu rỗng ở `allow-block` sẽ tự dùng `Allow` / `Block` |
| `value` | `string` | `''` | Giá trị đang chọn; nếu rỗng hoặc không khớp tùy chọn nào sẽ hiển thị mục đầu tiên để luôn có đúng 1 mục được chọn (trừ khi `allow-unmatched` bật) |
| `label` | `string` | `''` | Nhãn truy cập (`aria-label`) cho `role="radiogroup"` |
| `hint` | `string` | `''` | Nhãn phụ hiển thị bên phải cụm segmented (ví dụ: `"mặc định từ catalog"`, `"đang chặn (khác mặc định)"`) |
| `disabled` | `boolean` | `false` | Vô hiệu hóa tương tác toàn bộ cụm |
| `size` | `'md' \| 'sm'` | `'md'` | Kích thước khung (`md`: 30px / 28px cho `allow-block`; `sm`: 26px) |
| `allowUnmatched` (`allow-unmatched`) | `boolean` | `false` | Khi `true` và `value` không khớp tùy chọn nào, không tự chọn mục đầu tiên (`aria-checked="false"` toàn bộ) để cho phép người dùng bấm quay lại mục đầu tiên; giữ `tabindex="0"` trên mục hợp lệ đầu tiên |

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-change` | `{ value: string, previousValue: string, option: NhSegmentedOption }` | Khi người dùng chọn một mục khác với mục đang chọn và mục đó không bị `disabled` (`bubbles: true`) |

## Hành vi & Accessibility

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- Khung ngoài `.nh-segmented` chứa nhóm `role="radiogroup"` (`.nh-segmented__group`) và nhãn phụ tùy chọn `.nh-segmented__hint` đặt cùng hàng (`align-items: center`, `min-block-size: 1.875rem` để khóa chiều cao hàng khi đứng cạnh anh em có/không có `hint`).
- Mỗi mục là `<button type="button" role="radio" aria-checked="true|false">` với roving `tabindex` (`0` ở mục đang chọn, `-1` ở các mục khác).
- Điều hướng bàn phím theo WAI-ARIA Radio Group: `ArrowRight` / `ArrowDown` di chuyển focus và chọn mục kế tiếp (vòng tròn, bỏ qua mục `disabled`); `ArrowLeft` / `ArrowUp` chọn mục trước đó; `Home` / `End` chọn mục hợp lệ đầu/cuối.
- Ở `variant="allow-block"`: mục đang chọn luôn có nền đặc tương phản cao (`--success-fill` cho `allow`, `--error-fill` cho `block`), chữ trắng đậm và tiền tố ký hiệu `✓ ` / `✕ ` (`aria-hidden="true"`) để không phụ thuộc màu sắc đơn thuần.
- Target size: `min-block-size` ≥ `1.75rem` (`allow-block`) / `1.875rem` (`default`), và tự nâng lên `2.75rem` (44px) ở `@media (pointer: coarse)` theo `modern-web-guidance` (`form-factor-adaptation`).
- Chống tràn hàng trên viewport hẹp (320px–390px) & giữ cụm nút 1 hàng trong `<table>`: `.nh-segmented` dùng `flex-wrap: wrap` + `min-inline-size: 0` (cho phép `hint` xuống dòng khi chật), còn `.nh-segmented__group` dùng `flex-wrap: nowrap` kèm `overflow-x: auto` + `max-inline-size: 100%` (theo `modern-web-guidance` `css-layout`: `nowrap` phải có `overflow: auto` để không tràn khi viewport hẹp hoặc OS text scale lớn).
- Trạng thái `:focus-visible` dùng `outline: 3px solid color-mix(in srgb, var(--accent) 25%, transparent)` kèm `outline-offset: 2px` và fallback `@media (forced-colors: active)`.
- CSS đặt tại `nh-segmented.styles.ts`, mọi selector bắt đầu bằng `.nh-segmented`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`.

## Sai lệch đã biết so với §D & Ghi dấu theo dõi (`2026-11-21`)

- **Đã điều chỉnh khớp mockup `docs/design/components/router-controls/design.svg`:**
  - Chuyển nền khung ngoài `.nh-segmented__group` của `variant="default"` (segmented khoảng thời gian) từ `--surface-muted` sang `--surface` (đạt tương phản chữ `--muted` trên `--surface` = `7.58:1`); giữ `--surface-muted` riêng cho `variant="allow-block"`.
- **Cố ý giữ khác mockup để tuân thủ tối thượng `modern-web-guidance` & `UI-SPEC.md`:**
  - **Màu sắc & tương phản (`UI-SPEC §2`, `color`):** Giữ token `--success-fill` (`#047857`, `5.48:1` với chữ trắng), `--error-fill` (`#dc2626`), `--border-strong` (`#64748b`, `≥ 3:1`) thay cho các mã hex cũ (`#16a34a`, `#cbd5e1`) trong file SVG minh họa.
  - **Touch target & Scale (`form-factor-adaptation`, `respect-os-text-scale`):** Dùng `min-block-size` (không khóa `height`) và nâng lên `2.75rem` (44px) ở `@media (pointer: coarse)`.
- **Chưa bổ sung (theo dõi cho màn hình sau):** Biến thể `tab-pill` (cao `24px`, bo `12px`, `Tất cả` / `Đang chạy` / `Đã tắt`) trong `router-controls/design.svg` sẽ được bổ sung khi màn hình Logs/Studio/Clients cần dùng (và vẫn phải nâng touch target lên `44px` trên `pointer: coarse`).
- Đã nghiệm thu trực quan trên `showcase.html` (Light/Dark, Desktop/Mobile 390px, đo `getBoundingClientRect().top` chênh `0px` giữa cặp có/không `hint`, tương tác click & phím mũi tên, `0` console errors).
- Chưa kiểm thử thực tế trên thiết bị cảm ứng (`@media (pointer: coarse)`) và chế độ High Contrast (`@media (forced-colors: active)`).
