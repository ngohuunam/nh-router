# `<nh-command-palette>` — §AB Bảng điều khiển & Hộp lệnh nhanh ⌘K

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`), bọc trong `<nh-dialog size="wide" closedby="any">`.
- Thẻ `<search>` chứa ô nhập có guard IME (`if (e.isComposing) return;`).
- Lọc tức thì lệnh điều hướng & thao tác cục bộ + mục `"Xử lý lệnh bằng AI"` gọi `POST /api/assistant/ask`.
- Trạng thái nạp qua `<nh-loading>`; kết quả AI hiển thị thẻ xác nhận đánh số từng thay đổi, kết quả mô phỏng (`simulate`), tổng hợp diff, và nút Áp dụng (`commit`) / Hủy nháp (`DELETE`).
