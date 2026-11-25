# `<nh-quota-bar>` — §T Thanh đo hạn mức (native `<progress>`)

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Hai biến thể: đã biết (dùng thẻ `<progress value max>` gốc, tách rule `::-webkit-progress-*` và `::-moz-progress-bar`, không `tabindex`, không chữ bên trong `<progress>`, gộp `reset-text` inline trong `.nh-quota-bar__head` cạnh nhãn, đổi màu theo ngưỡng `<85%` / `85%–99%` / `>=100%`) và không rõ hạn mức (`unknown=true`: ẩn hoàn toàn `<progress>`, hiển thị gọn trên một hàng `.nh-quota-bar--unknown` gồm nhãn · `unknown-label` · `reset-text`).
