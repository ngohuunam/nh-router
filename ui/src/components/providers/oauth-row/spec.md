# `<nh-oauth-row>` — §U Hàng tài khoản OAuth

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hiển thị tên provider/email tài khoản, `<nh-badge>` trạng thái (`connected` / `expiring` / `expired` / `disconnected`), thông tin hết hạn và nút Kết nối / Kết nối lại / Làm mới / Ngắt kết nối. Không chứa trường secret hay toggle hiện mật khẩu.
