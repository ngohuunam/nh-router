# spec.md — nh-form-field (Trường nhập liệu, Switch & Checkbox) — mục C

**Tag:** `<nh-form-field>` · **Class:** `NhFormField`
**Trạng thái:** `APPROVED` — 2026-11-21 (`nh-form-field.test.ts` 6/6 PASS, `tsc && vite build` PASS, Visual QA trên `showcase.html` Light/Dark + Desktop/Mobile 390px + `:user-invalid`/switch/input + đối chiếu `modern-web-guidance` PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §C · `design.svg` (snapshot từ `docs/design/components/form/design.svg`)

## Mục đích & phạm vi

Thành phần trường biểu mẫu chuẩn hóa cho NH Router, bao gồm ô nhập một dòng (`input`), ô nhập nhiều dòng (`textarea`), công tắc bật/tắt (`switch`), và hộp kiểm (`checkbox`). (Riêng `select` tách ở mục §AC `common/select/`.)

## Props (công khai)

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `kind` | `'input' \| 'textarea' \| 'switch' \| 'checkbox'` | `'input'` | Loại điều khiển hiển thị |
| `type` | `'text' \| 'number' \| 'url' \| 'password' \| 'email' \| 'search'` | `'text'` | Kiểu input (chỉ áp dụng khi `kind="input"`) |
| `label` | `string` | `''` | Nhãn `<label for="...">` nằm trên ô (hoặc cạnh control với `switch`/`checkbox`) |
| `name` | `string` | `''` | Thuộc tính `name` của control gốc |
| `value` | `string` | `''` | Giá trị văn bản của `input` / `textarea` |
| `checked` | `boolean` | `false` | Trạng thái bật/tắt của `switch` / `checkbox` |
| `placeholder` | `string` | `''` | Gợi ý ngắn trong ô (không thay thế `<label>`) |
| `hint` | `string` | `''` | Dòng gợi ý bên dưới ô, gắn vào `aria-describedby` |
| `error` | `string` | `''` | Thông báo lỗi tùy chỉnh/từ server; khi rỗng sẽ dùng `validationMessage` gốc khi `:user-invalid` |
| `required` | `boolean` | `false` | Đánh dấu bắt buộc (`required`) |
| `requiredBadge` | `boolean` | `false` | Hiện pill `"bắt buộc"` (`<nh-badge variant="error" size="xs">`) cạnh nhãn |
| `disabled` | `boolean` | `false` | Vô hiệu hóa control |
| `readonly` | `boolean` | `false` | Chỉ đọc (`readonly` trên `input`/`textarea`) |
| `pattern` | `string` | `''` | Regex ràng buộc HTML5 (`pattern`) |
| `rows` | `number` | `3` | Số dòng cho `textarea` |
| `monospace` | `boolean` | `false` | Dùng `--font-mono` cho slug, URL, Model ID, key/token |
| `disableAutocorrect` | `boolean` | `false` | Tắt tự sửa (`autocorrect="off" autocapitalize="none" spellcheck="false"`; tự bật khi `type="url"` hoặc `monospace=true`) |
| `fieldId` | `string` | `''` | ID tùy chỉnh cho control; tự sinh `nh-ff-<n>` nếu để trống |

## States nội bộ

- `_isInvalid`: trạng thái lỗi đang hiển thị (đồng bộ từ `:user-invalid` / fallback interaction + `error` prop bên ngoài).
- `_hasInteracted`, `_hasBlurred`: cờ fallback cho trình duyệt chưa hỗ trợ `:user-invalid`.
- `_liveErrorText`: nội dung lỗi đang gắn vào khối `.nh-form-field__error`.

## Events phát (bubbles)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-input` | `{ value: string, originalEvent: Event }` | Khi người dùng gõ vào `input` / `textarea` (`bubbles: true`) |
| `nh-change` | `{ value: string, checked: boolean, valid: boolean, originalEvent: Event }` | Khi giá trị hoặc trạng thái `checked` thay đổi (`bubbles: true`) |

## Hành vi & Accessibility

- Render trực tiếp vào **Light DOM** (`createRenderRoot() { return this; }`), `element.shadowRoot === null`.
- **Đồng bộ lỗi & ARIA (`modern-web-guidance` `accessible-error-announcement`, `required-field-feedback`):**
  - Mọi control khởi tạo với `aria-invalid="false"` (tránh Firefox/Safari đọc lỗi trường `required` rỗng ngay khi tải trang).
  - Khối lỗi dùng `data-error="<errorId>"`; **không** đưa `errorId` vào `aria-describedby` khi lỗi đang ẩn. Chỉ khi control ở trạng thái lỗi mới đặt `aria-invalid="true"` và thêm `errorId` vào `aria-describedby`.
  - Lắng nghe `blur`, `input`, `change`, `invalid`, `reset` để cập nhật trạng thái lỗi sau tương tác.
  - Thông báo lỗi qua **một** live region `aria-live="polite"` dùng chung toàn trang (trì hoãn 500ms để không đè lên thông báo focus của trường kế tiếp, tự xóa khi trường được sửa hợp lệ).
  - Thông báo lỗi luôn có icon SVG (`aria-hidden="true"`) + chữ `--error-strong` (không chỉ dùng màu).
- **Switch (`modern-web-guidance` `switch`):** dùng `<input type="checkbox" switch>` kèm `accent-color: var(--accent)`, bọc trong `<label>` có vùng chạm ≥ `--target-size`. Khi `!('switch' in HTMLInputElement.prototype)`, tự gắn `role="switch"` và class fallback CSS (không cài thêm npm polyfill).
- **Mobile & Touch:** `@media (pointer: coarse)` nâng chiều cao tối thiểu lên `2.75rem` (44px); `@media (max-width: 640px)` đặt `font-size: max(1rem, 1em)` tránh iOS tự zoom.
- CSS đặt tại `nh-form-field.styles.ts`, đăng ký 1 lần qua `document.adoptedStyleSheets` trong `index.ts`; mọi selector bắt đầu bằng `.nh-form-field`.

## Sai lệch đã biết so với §C & Ghi dấu theo dõi (`2026-11-21`)

- **Đã điều chỉnh khớp mockup `docs/design/components/form/design.svg`:**
  - Nâng kích thước fallback switch CSS (`.nh-form-field__switch--fallback`) từ `38×22px` (`2.375rem`) lên `40×22px` (`2.5rem`, `translateX(1.125rem)`).
  - Thêm `margin-block-end: 0.125rem` ở `.nh-form-field__label-row` để khoảng cách nhãn ↔ ô là `8px` (`0.5rem`), trong khi khoảng cách ô ↔ hint giữ `6px` (`0.375rem`).
- **Cố ý giữ khác mockup để tuân thủ tối thượng `modern-web-guidance` & `UI-SPEC.md`:**
  - **Màu sắc & tương phản (`UI-SPEC §2`, `color`):** Giữ token `--border-strong` (`#64748b`), `--faint` (`#526077`), `--error-strong` (`#b91c1c`) đạt WCAG AA thay vì mã hex cũ (`#cbd5e1`, `#94a3b8`) trong file SVG minh họa.
  - **Vòng `:focus-visible`:** Giữ opacity `25%` (`color-mix(in srgb, var(--accent) 25%, transparent)`) đồng bộ với `nh-button` / `nh-segmented` cho độ rõ focus (WCAG 2.4.7) thay vì giảm xuống `20%` như SVG.
  - **Touch target & Mobile (`form-factor-adaptation`, `respect-os-text-scale`):** Dùng `min-block-size` (không khóa `height`), nâng lên `2.75rem` (44px) ở `@media (pointer: coarse)` và `max(1rem, 1em)` ở mobile.
- Không cài thêm dependency `input-switch-polyfill` (tuân thủ `ui/AGENTS.md` §3 cấm tự ý thêm polyfill/dependency); thay bằng fallback CSS nhẹ + `role="switch"` khi `!('switch' in HTMLInputElement.prototype)`.
- Chưa kiểm thử thực tế trên Safari/iOS (nơi hỗ trợ `<input type="checkbox" switch>` gốc) và screen reader.
