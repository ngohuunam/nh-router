# `<nh-masked-secret>` — §R Hiển thị & sao chép bí mật / token

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Ba chế độ `kind`: `secret` (xác nhận qua `<nh-dialog>` + tự che lại sau `30s`), `token` (ẩn/hiện tức thì), `input` (ô nhập che mật khẩu kèm nút mắt).
- Nút sao chép theo MWG `copy-button`: `command="--copy" commandfor` + fallback `click`, thông báo `<span role="status">` đặt ngay sau nút, ẩn bằng `opacity: 0` (không `display: none`), luân phiên `\u00A0` để VoiceOver luôn đọc lại, không disable nút khi đang hiện phản hồi.
