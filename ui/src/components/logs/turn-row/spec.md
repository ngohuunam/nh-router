# `<nh-turn-row>` — §W Hàng tổng hợp lượt prompt & con theo lô 10

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hàng tổng hợp một turn (số request, token, % cache, tổng độ trễ, trạng thái, tags) kèm nút mở rộng (`aria-expanded`) và nút sao chép nhanh `turnId` (`.nh-turn-row__copy-btn`, phát `nh-turn-id-copy`).
- Danh sách request con bung trực tiếp trong luồng trang (KHÔNG `max-height`, KHÔNG thanh cuộn con), tải theo lô 10 qua nút `"Hiện thêm 10 (còn n)"`.
