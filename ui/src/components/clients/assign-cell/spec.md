# `<nh-assign-cell>` — §Z Ô gán template theo loại request

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Bọc `<nh-select size="sm">` với `aria-label="${requestType} của ${clientName}"`.
- CẤM tùy chọn `"— chưa nối"` khi `required=true` hoặc `requestType === "TEXT_TOOL"`; cho phép `"— chưa nối"` với các loại tùy chọn (`VISION`, `IMAGE`, `VIDEO`).
- Chấm cam báo thay đổi trên bản nháp khi `changed=true`; phát `nh-assign-change`.
