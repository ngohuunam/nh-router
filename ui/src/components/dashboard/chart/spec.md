# `<nh-chart>` — §AF Biểu đồ 2 tầng đồng bộ trục X (SVG)

## Trạng thái
APPROVED — 2026-11-22 (Vitest + tsc/build + Playwright Chromium Light/Dark & Mobile 390px + Showcase <nh-table> integration & 5-screen E2E PASS)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`).
- Chuyển chuỗi bằng `focusgroup="tablist nomemory"` (fallback `role="tablist"`/`role="tab"` + phím mũi tên khi trình duyệt chưa hỗ trợ).
- Hai SVG xếp dọc chung trục X: tầng trên (Requests / Lỗi nét đứt / Cache % trục phải nét chấm), tầng dưới (p50 / p95 độ trễ hoặc Input / Cache Read tokens). Crosshair dọc đồng bộ + tooltip tối (`#0f172a` Light / `#1e293b` Dark theo ngoại lệ UI-SPEC).
- Có câu tóm tắt văn bản cho agent & screen reader, kèm trạng thái `loading` và rỗng.
