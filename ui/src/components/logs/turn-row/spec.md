# `<nh-turn-row>` — §W Hàng tổng hợp lượt prompt & con theo lô 10

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hàng tổng hợp một turn (số request, token, % cache, tổng độ trễ, trạng thái, tags) kèm nút mở rộng (`aria-expanded`) và nút sao chép nhanh `turnId` (`.nh-turn-row__copy-btn`, phát `nh-turn-id-copy`).
- Danh sách request con bung trực tiếp trong luồng trang (KHÔNG `max-height`, KHÔNG thanh cuộn con), dùng `<div role="button" tabindex="0" class="nh-turn-row__child-btn">` (hỗ trợ `Enter`/`Space`, không lồng `<button>` bên ngoài `<nh-path-cell>`), tải theo lô 10 qua nút `"Hiện thêm 10 (còn n)"`.
- Trạng thái tải ban đầu (`loading && requests.length === 0`): phát `nh-turn-toggle` trước khi cập nhật `expanded` và render số dòng skeleton inline khớp `min(10, max(1, totalExpected))` với chiều cao đúng từng dòng (`1.875rem` cho request con, `2.25rem` cho turn con ở session), ẩn footer `"Hiện thêm 10"` thật (chỉ giữ placeholder `.nh-turn-row__more-skeleton` khi `totalExpected > 10`) để tránh nhảy giật layout lần mở đầu.
