# `<nh-logs-filter-bar>` — Thanh lọc nhật ký đầy đủ (Logs Filter Bar)

## Trạng thái
**Trạng thái:** `APPROVED` — 2026-11-28 (`v0.5.11`, Vitest `179/179` + tsc/build PASS · Light DOM · tokens.css & animation.css)

## Phạm vi
- Light DOM component (`createRenderRoot() { return this; }`), không đụng `<nh-quick-filter>` (§AE dành cho Clients/Studio).
- **Hàng thời gian & Preset:** `<nh-segmented size="sm">` (`1H · 24H · 7N · 30N · 60N · Tất cả`, mặc định `DEFAULT_LOGS_FILTER.since = "1h"` từ `v0.5.11`) + `<nh-popover mode="dropdown">` gồm 6 Triage Preset có sẵn (`Lỗi thật 24h`, `Failover đã cứu`, `Wire Drift`, `Hết lượt prompt`, `Chậm >10s`, `Cache Miss`) và lưu/xóa preset cá nhân trong `localStorage`.
- **Thanh tìm kiếm & Outcome multi-select:** `<search>` với ô tìm `q` debounce `250ms` (`Enter` gửi ngay, `Esc` xóa/blur, phím tắt `/`), chip outcome chọn nhiều hiển thị live facet counts `(N)` từ `/api/logs/facets` ở chế độ `requests` (ở `turns`/`sessions` chỉ hiện tổng khớp đơn vị trên chip `Tất cả`, tránh lệch số đếm request).
- **Cờ triage miền:** `Có Failover`, `Có Drift`, `Có Cảnh báo`, `Hết lượt`, `RC11 Cứu`, `Dịch giao thức`, `Ẩn 499` kèm bộ đếm facet.
- **Active Filter Pills & Đặt lại tất cả:** Hiển thị mọi điều kiện lọc/loại trừ/ngưỡng số/sort đang bật kèm nút `×` gỡ từng cái và nút cố định `Đặt lại tất cả` (khắc phục Silent Filter Trap).
- **Bộ lọc nâng cao (`<nh-collapsible>`):** Live `badge-text` (`N đang lọc`), dropdown động nạp từ `/api/logs/facets` + catalog (Client, Loại trừ Client, Provider, Leg, Model, Tag, Lớp lỗi, Mã HTTP, Loại request, Cache, Giao thức vào/đích, Mã cảnh báo, Config version, thời gian 2 đầu `since`/`until`, Session/Turn/Trace/Key, ngưỡng latency/cost/tokens, Attempt filters, Turn scope).

## Props & Events
- Props: `filter`, `facets`, `catalog`, `viewMode` (`"requests" | "turns"`), `shownCount`, `totalCount`, `advancedOpen`, `debounceMs`.
- Methods: `focusSearch()`.
- Events (`bubbles: true`): `nh-logs-filter-change` (`{ filter, immediate }`), `nh-logs-filter-reset` (`{ filter }`).

## Modern Web Guidance & A11y
- Thẻ ngữ nghĩa `<search>`, `aria-pressed` trên chip & toggle, `aria-label` đầy đủ trên nút gỡ pill và nút xóa preset.
- Touch target ≥ `2.75rem` trên `@media (pointer: coarse)`, `font-size: max(1rem, 1em)` trên `<640px`, hỗ trợ `prefers-reduced-motion: reduce` và `forced-colors: active`.
