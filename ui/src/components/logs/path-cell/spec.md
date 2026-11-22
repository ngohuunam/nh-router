# `<nh-path-cell>` — §V Đường đi request trong bảng logs

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Nén chuỗi leg qua mũi tên `→` (quá 3 leg thu gọn giữa bằng `…`), hiện trạng thái cổng chặn (`bị cổng chặn`), tô đỏ chặng lỗi và ô `finalError=true` kèm 1 dòng `errorSnippet` cắt dấu `…`.
