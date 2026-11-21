# Audit Modern Web Guidance — NH Router (2026-11-21)

Phạm vi: **toàn dự án** — bộ tài liệu thiết kế (`docs/design/`: DESIGN, UI-SPEC, COMPONENTS, PAGE-DASHBOARD, tokens.css, animation.css, mockup) và code đang dev (`ui/`: Lit 3.2 + Vite 6 + TypeScript, 5 screen). Đối chiếu theo Chrome **Modern Web Guidance** (mục Motion, top-layer, View Transitions, container queries, theming, forms) và các chuẩn WCAG mà guidance viện dẫn. Phương pháp: đọc chéo tài liệu + đếm mẫu (grep) trong `ui/src` qua bridge ngày 21/11/2026 — đây là bằng chứng ở mức code tĩnh, chưa phải kiểm chứng runtime trên trình duyệt.

## Ma trận tuân thủ

| # | Chủ đề guidance | Spec | Code (ui/src) | Kết luận |
|---|---|---|---|---|
| 1 | Motion: chỉ transform + opacity, reduced-motion, cấm mẹo `0.01ms`, chuyển động tự chạy phải có nút dừng (WCAG 2.2.2), chớp ≤ 3 lần/giây | ✓ UI-SPEC §7 khối Chuyển động (bổ sung 21/11) | `@starting-style` ×3, `prefers-reduced-motion` ×8, `transition: all` ×0 | **Đạt** — `animation.css` đã tách riêng và import vào `ui/src/styles/` (21/11) |
| 2 | Top layer: `<dialog>`/`[popover]` native, `@starting-style`, `allow-discrete`, `overlay` | ✓ §7 + COMPONENTS H/J | `showModal` ×2, `popover` ×12, `inert` ×1 | **Đạt phần lớn** — CSS Anchor Positioning chưa dùng (×0); theo dõi khi popover cần neo phức tạp |
| 3 | View Transitions cho chuyển trang + đưa focus về tiêu đề đích | ✓ §7 | `startViewTransition` ×0 | **Chưa làm** — việc dev |
| 4 | Container queries thay media query theo trang cho component | ✓ DESIGN §7, UI-SPEC §9 | `@container` ×1 | **Mới bắt đầu** — áp tiếp cho inspector Studio + tile |
| 5 | `moveBefore()` khi sắp xếp lại DOM (kéo thả leg) | ✓ DESIGN, COMPONENTS | `draggable`/`insertBefore`/`moveBefore` ×0 | **Chưa triển khai** — kéo thả Studio chưa làm, đúng giai đoạn; không phải vi phạm |
| 6 | `field-sizing: content` cho ô nhập tự giãn (kèm min/max bắt buộc) | ✓ §7 | ×0 | **Chưa làm** — ô ⌘K + textarea ghi chú |
| 7 | Theme chống FOUC: meta `color-scheme` + inline script + `light-dark()` | ✓ §7 | `light-dark(` ×47, `color-scheme` ×13 ở CSS; **nhưng `index.html` chưa có meta color-scheme + inline script**, đang hardcode `data-theme="light"` | **Thiếu ở index.html** — việc dev theo đúng công thức §7 |
| 8 | Focus: `:focus-visible`, quản lý focus sau điều hướng | ✓ §7, §14 | `:focus-visible` ×22 | **Đạt nền** — phần focus sau chuyển trang gắn với mục 3 |
| 9 | Tiếp cận: ARIA, `forced-colors`, tương phản | ✓ token đã kiểm WCAG ở spec | `aria-` ×50, `role=` ×32, `forced-colors` ×13 | **Đạt nền tốt** — `autocomplete` ×0, bổ sung khi làm form đăng nhập/key (mức thấp) |
| 10 | Thanh cuộn mảnh theo chuẩn + fallback `@supports` | ✓ COMPONENTS M | `scrollbar` ×41 | **Đạt** |
| 11 | Skeleton giữ khung, CLS = 0 | ✓ COMPONENTS L, §AF | `@keyframes` ×1 trước đợt này | **Đạt sau khi import animation.css** — kiểm runtime sau |
| 12 | Chiến lược Baseline: chỉ Widely Available, tính năng mới phải có fallback | ✓ §7 + COMPONENTS | `@supports` ×3 | **Đạt một phần** — khi dùng anchor positioning / moveBefore / field-sizing phải kèm fallback theo spec |
| 13 | Bảo mật (passkey, CSP) | — | — | **N/A** — app vận hành nội bộ local, không có đăng nhập người dùng cuối |

## Rủi ro lệch nguồn cần chốt

- **Hai hệ tên token**: `docs/design/tokens.css` dùng `--bg / --text / --accent`, còn `ui/src/styles/tokens.css` dùng `--bg-canvas / --text-primary / --accent-primary` (có định nghĩa riêng nên app chạy đúng). Cần chốt một hệ tên chuẩn hoặc lập bảng ánh xạ, tránh tài liệu và code drift. `animation.css` dùng token riêng `--dur-* / --ease-*` nên không bị ảnh hưởng.

## Đã sửa trong đợt 21/11/2026

- Tách `animation.css` riêng ở `docs/design/` (token + keyframes + rule mặc định + khối reduced-motion), sao vào `ui/src/styles/animation.css` và thêm `@import` trong `app.css`.
- UI-SPEC §7: bổ sung khối Chuyển động đầy đủ; DESIGN §8 ghi nhận file animation riêng; CHANGELOG ghi lại.

## Việc dev tiếp (theo ưu tiên)

1. `index.html`: thêm meta `color-scheme` + inline script chống FOUC theo công thức UI-SPEC §7.
2. View Transitions cho chuyển screen + đưa focus về tiêu đề (mục 3 + 8).
3. `field-sizing` cho ô ⌘K và textarea ghi chú (mục 6).
4. Chốt hệ tên token docs ↔ ui (mục rủi ro).
5. Mở rộng container queries cho inspector Studio và các tile (mục 4).
