# spec.md — nh-quick-filter (Thanh lọc nhanh) — mục AE

**Tag:** `<nh-quick-filter>` · **Class:** `NhQuickFilter`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §AE · `design.svg` (snapshot từ `docs/design/components/quick-filter/design.svg`)

## Mục đích & phạm vi

Thanh lọc hiển thị tức thì (không qua bản nháp) đặt trên danh sách/bảng cỡ vừa như trang Clients và chồng lane Routing Studio.

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `query` | `string` | `''` | Từ khóa đang lọc |
| `placeholder` | `string` | `'Tìm nhanh...'` | Placeholder mô tả phạm vi tìm |
| `chips` | `NhFilterChip[]` | `[]` | `{ value, label, count? }` |
| `activeChip` | `string` | `''` | Chip đang chọn (mặc định mục đầu tiên khi rỗng) |
| `shownCount` | `number` | `0` | Số mục đang hiển thị sau lọc |
| `totalCount` | `number` | `0` | Tổng số mục |
| `unit` | `string` | `'mục'` | Đơn vị đếm (`'dây'`, `'client'`) |
| `ariaLabel` | `string` | `'Lọc nhanh'` | Nhãn `<search>` |

## Events phát (`bubbles: true`)

| Event | Detail | Khi nào |
|---|---|---|
| `nh-filter-change` | `{ query: string, chip: string }` | Ngay khi gõ vào ô tìm hoặc bấm chip |
| `nh-filter-reset` | `{}` | Bấm nút `✕ Xóa lọc` |

## Hành vi & Accessibility (§AE, MWG `search`)

- Light DOM, `shadowRoot === null`.
- Bọc toàn bộ trong thẻ `<search>` gốc.
- Ô `<input type="search">` tắt `autocorrect="off" autocapitalize="none" spellcheck="false"`, mobile `font-size: max(1rem, 1em)`.
- Chip chọn dùng `aria-pressed="true"`, nền `--accent-fill`, chữ trắng đậm + `✓`.
- Hiện `"Đang hiện n/m <unit>"` + nút `"✕ Xóa lọc"` ngay khi có từ khóa hoặc chọn chip khác mặc định.
