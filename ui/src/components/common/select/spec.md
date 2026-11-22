# spec.md — nh-select (Select dropdown) — mục AC

**Tag:** `<nh-select>` · **Class:** `NhSelect`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §AC · `design.svg` (snapshot từ `docs/design/components/select/design.svg`)

## Mục đích & phạm vi

Ô chọn một giá trị dùng thẻ `<select>` gốc:
- Trạng thái đóng được style theo design tokens (`min-block-size: 2.25rem`, bản gọn `sm` trong ô bảng `1.875rem`, `pointer: coarse` `2.75rem`, mobile `font-size: max(1rem, 1em)`).
- Danh sách mở giữ nguyên native picker của hệ điều hành (không dùng `appearance: base-select` theo §AC).
- Danh sách > 8 mục hoặc cần tìm nhanh dùng `<nh-popover mode="dropdown">` (§J).

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `label` | `string` | `''` | Nhãn `<label for="...">` phía trên |
| `name` | `string` | `''` | Tên trường form |
| `value` | `string` | `''` | Giá trị đang chọn |
| `options` | `NhSelectOption[]` | `[]` | `{ value, label, disabled? }` |
| `emptyLabel` | `string` | `''` | Option trống có thể chọn (`""`, vd `"— chưa nối"`); rỗng = KHÔNG render option trống |
| `placeholder` | `string` | `''` | Option placeholder `disabled` khi `required` |
| `size` | `'md' \| 'sm'` | `'md'` | Cỡ control (`sm` cho ô bảng `§Z` / phân trang `§AD`) |
| `required` | `boolean` | `false` | Bắt buộc chọn |
| `requiredBadge` | `boolean` | `false` | Hiện pill `"bắt buộc"` cạnh nhãn |
| `disabled` | `boolean` | `false` | Khóa select |
| `hint` | `string` | `''` | Gợi ý dưới ô |
| `error` | `string` | `''` | Thông báo lỗi từ caller |
| `ariaLabel` | `string` | `''` | Nhãn truy cập khi ẩn label thị giác |
| `fieldId` | `string` | tự sinh | `id` gắn lên `<select>` |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-change` | `{ value: string, option: NhSelectOption \| null }` | Khi người dùng đổi lựa chọn |

## Hành vi & Accessibility (`modern-web-guidance`: `select-menu-interaction`, §AC)

- Light DOM, `shadowRoot === null`.
- Khởi tạo `aria-invalid="false"`, chỉ bật `aria-invalid="true"` và thêm `errorId` vào `aria-describedby` khi `:user-invalid` khớp (qua `change`, `blur`, `invalid`) hoặc khi prop `error` có nội dung.
- Đồng bộ thông báo qua polite live region chung trang.
