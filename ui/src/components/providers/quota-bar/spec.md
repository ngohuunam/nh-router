# `<nh-quota-bar>` — §T Thanh đo hạn mức (native `<progress>`)

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hai biến thể: đã biết (dùng thẻ `<progress value max>` gốc, tách rule `::-webkit-progress-*` và `::-moz-progress-bar`, không `tabindex`, không chữ bên trong `<progress>`, đổi màu theo ngưỡng `<85%` / `85%–99%` / `>=100%`) và không rõ hạn mức (`unknown=true`: ẩn hoàn toàn `<progress>`, hiện giải thích chữ nhạt).
