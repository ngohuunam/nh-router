# `<nh-external-link>` — §Q Liên kết ngoài an toàn

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Kiểm tra scheme URL an toàn (chỉ cho phép `http:` và `https:`); URL rỗng hoặc scheme nguy hiểm (`javascript:`, `data:`) render `nothing`.
- Luôn dùng `<a target="_blank" rel="noopener noreferrer">` kiểu nút Secondary chữ `--accent`, kèm icon `external-link` và `<span class="sr-only"> (mở tab mới)</span>`.
