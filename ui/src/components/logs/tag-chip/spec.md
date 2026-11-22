# `<nh-tag-chip>` — §Y Thẻ phân loại log & trình chỉnh tag

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hai chế độ: `mode="chip"` (1 tag + hash ổn định 8 màu WCAG + nút `✕` tùy chọn) và `mode="bar"` (dãy tag + nút `"+ Tag"` mở `<nh-popover mode="dropdown">` checklist & tạo tag mới).
