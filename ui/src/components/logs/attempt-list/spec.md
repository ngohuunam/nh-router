# `<nh-attempt-list>` — §X Danh sách chặng thực thi (attempts)

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Liệt kê tuần tự từng attempt (`① ② ③`) kèm key ẩn, HTTP status, độ trễ (`tabular-nums`), hành động kịch bản lỗi, ghi chú cổng, `routeReason` fallback và nút Copy JSON (MWG `copy-button`), `"Lọc theo leg này"`, `"Mở leg trong Studio"`.
