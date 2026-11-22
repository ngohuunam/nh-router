# `<nh-pagination>` — §AD Thanh phân trang đầy đủ

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Tổng số dòng (`tabular-nums`), `<nh-select size="sm">` chọn kích thước trang (25/50/100), `<nav aria-label="Phân trang">` giới hạn tối đa 7 nút + `…`, ô nhảy trang, pill `"Có n dòng mới — về trang 1"`, mobile `<640px` xuống 2 hàng.
