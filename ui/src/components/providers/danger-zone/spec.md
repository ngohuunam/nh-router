# `<nh-danger-zone>` — §S Vùng thao tác nguy hiểm

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Khung viền `--error-bg` / `--error-border` (`role="region"`), tiêu đề + mô tả + nút `<nh-button variant="danger">`.
- Trạng thái khóa (`locked=true` + `lockReason`): khóa nút và gắn `aria-describedby` trỏ tới giải thích nguyên nhân bị khóa.
- Bấm nút mở `<nh-dialog>` xác nhận bản địa (nút Hủy đứng trước, nút xác nhận Danger đứng sau nêu rõ hậu quả), phát `nh-danger-confirm`.
