# spec.md — nh-process-bar (Thanh trạng thái quy trình) — mục N

**Tag:** `<nh-process-bar>` · **Class:** `NhProcessBar`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §N · `design.svg` (snapshot từ `docs/design/components/process-bar/design.svg`)

## Mục đích & phạm vi

Thanh ngang `min-block-size: 2.875rem` (46px), bo `var(--radius-inner)`, mang ngữ cảnh DOM đầy đủ chữ để cả người dùng và agent đọc được tiến trình bản nháp hoặc kết quả mô phỏng.

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'draft' \| 'simulation' \| 'warning' \| 'error'` | `'draft'` | Họ màu ngữ nghĩa (`info`/`cache`/`warning`/`error`) |
| `label` | `string` | `''` | Tiêu đề ngắn (vd `"Bản nháp #4 — 2 thay đổi chưa commit"`) |
| `summary` | `string` | `''` | Dòng tóm tắt thay đổi / kết quả đường đi |
| `timestamp` | `string` | `''` | Mốc giờ (`HH:MM`) |
| `actions` | `TemplateResult \| null` | `null` | Cụm hành động bên phải (Hủy / Xem diff / Mô phỏng / Commit) |
| `ariaLabel` | `string` | `'Thanh trạng thái quy trình'` | Tên vùng `role="region"` |

## Hành vi & Accessibility

- Light DOM, `shadowRoot === null`, không phải banner trang trí — toàn bộ chữ đọc được trực tiếp trong DOM.
- Bọc `role="region"` + `aria-label`; tự xuống dòng sạch trên mobile 390px.
