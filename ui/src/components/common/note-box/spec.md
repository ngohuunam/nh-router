# spec.md — nh-note-box (Hộp ghi chú ngữ nghĩa) — mục AA

**Tag:** `<nh-note-box>` · **Class:** `NhNoteBox`
**Trạng thái:** `APPROVED` — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration PASS)
**Nguồn hình thức:** `docs/design/COMPONENTS.md` §AA · `design.svg` (snapshot từ `docs/design/components/note-box/design.svg`)

## Mục đích & phạm vi

Hộp thông tin tĩnh cố định cho ngữ cảnh người dùng cần đọc trước khi hành động (ví dụ ghi chú token tự sinh trong dialog Thêm client, ghi chú loại request chưa nối dưới bảng Clients). Không thay thế Toast (§F) hay Process Bar (§N).

## Props & Public API

| Prop | Kiểu | Mặc định | Mô tả |
|---|---|---|---|
| `variant` | `'info' \| 'warning' \| 'error' \| 'cache'` | `'info'` | Họ màu tint + viền ngữ nghĩa |
| `heading` | `string` | `''` | Tiêu đề ngắn (tùy chọn) |
| `message` | `string` | `''` | Nội dung chữ đầy đủ, không cắt chữ |
| `content` | `TemplateResult \| null` | `null` | Nội dung giàu hơn nếu caller truyền template |

## Hành vi & Accessibility

- Light DOM, `shadowRoot === null`.
- `min-block-size: 1.875rem` (30px), bo `var(--radius-control)`, icon Lucide `aria-hidden="true"`, nội dung chữ đầy đủ nguyên văn để agent đọc trực tiếp.
