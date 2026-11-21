# Bộ file thiết kế theo component (từ 2026-11-21)

Mỗi component một thư mục `docs/design/components/<tên>/`, gồm **đủ 4 file**:

| File | Nội dung |
|---|---|
| `design.svg` | Desktop · light |
| `design-dark.svg` | Desktop · dark |
| `design-mobile.svg` | Mobile (khổ 390) · light |
| `design-mobile-dark.svg` | Mobile · dark |

- Nguồn sự thật hình ảnh của component (theo Component Development Guide v1.1); `spec.md` của component đặt cùng thư mục khi bắt đầu code.
- Bản mobile: cùng biến thể/trạng thái, xếp dọc; ghi rõ khác biệt mobile (vd vùng chạm tối thiểu 44px).
- PNG render chỉ để xem nhanh trên điện thoại, không phải nguồn sự thật.

**Thay đổi 2026-11-21 (theo ý anh trong chat): từ §B trở đi chỉ gửi 1 bản light desktop cho mỗi component** — dark/mobile chỉ làm khi anh yêu cầu riêng. Button (§A) vẫn giữ đủ bộ 4 file như đã làm.

Đã có đủ 32 component (§A–AF): `button/` (§A, đủ 4 file) · `badge/` (§B) · `form/` (§C) · `router-controls/` (§D) · `data-table/` (§E) · `toast/` (§F) · `empty-state/` (§G) · `dialog/` (§H) · `misc/` (§I) · `popover/` (§J) · `collapsible/` (§K) · `loading-state/` (§L) · `scrollbar/` (§M) · `process-bar/` (§N) · `leg-card/` (§O) · `step-chain-editor/` (§P) · `external-link-button/` (§Q) · `masked-secret/` (§R) · `danger-zone/` (§S) · `quota-bar/` (§T) · `oauth-account-row/` (§U) · `path-cell/` (§V) · `aggregate-row/` (§W) · `attempt-list/` (§X) · `tag/` (§Y) · `assignment-cell/` (§Z) · `note-box/` (§AA) · `ai-command-card/` (§AB) · `select/` (§AC) · `pagination/` (§AD) · `quick-filter/` (§AE) · `chart/` (§AF). Từ §B trở đi mỗi component chỉ 1 bản light desktop.

File `showcase.svg` ở thư mục này là bản tổng hợp cả 32 component trong 1 file (2 cột, kích thước thật) để xem nhanh toàn cảnh. Bản chia trang cho agent đọc theo cụm: `showcase-1.svg` (§A–§H, nhóm nền tảng) · `showcase-2.svg` (§I–§P, nhóm tương tác & Studio) · `showcase-3.svg` (§Q–§X, nhóm Providers, Keys & Logs) · `showcase-4.svg` (§Y–§AF, nhóm nhãn, gán, lọc & biểu đồ).
