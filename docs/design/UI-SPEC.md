# UI SPEC — Thông số giao diện NH Router

Bảng thông số chuẩn cho mọi màn hình (Dashboard, Routing Studio, Providers & Keys, Logs).
Giá trị trích từ các mockup đã duyệt trong `docs/design/mockups/` (bản current). Khi code, dùng
file `tokens.css` đi kèm — không hard-code màu/size rải rác trong component.

## 1. Font, cỡ chữ & mở rộng chữ hệ điều hành

- Hỗ trợ phóng chữ cấp hệ điều hành (Dynamic Type / OS Text Scale): đặt `<meta name="text-scale" content="scale">` trong `<head>` và **KHÔNG đặt `font-size` cố định trên `:root` hoặc `html`** để `1rem` luôn theo cỡ chữ gốc của trình duyệt/OS.
- Font chính: **Inter**, fallback `system-ui, sans-serif` (biến `--font` trong `tokens.css`). Số liệu dùng cùng font, không font mono (trừ log/code/mã kỹ thuật dùng `--font-mono`). `line-height` dùng số không đơn vị (`1.5` cho nội dung chính, `1.25` cho tiêu đề/ô số liệu).
- Mọi phần tử chứa chữ (nút, badge, tab, thẻ, hàng bảng) dùng `min-block-size` thay vì `height` cố định để không tràn/cắt chữ khi người dùng phóng to chữ 200% hoặc bật text spacing theo WCAG 1.4.12.
- Thang cỡ chữ (`rem` chuẩn, ghi kèm quy đổi `px` ở mặc định 16px):
  | Vai trò | Size | Weight |
  |---|---|---|
  | Tiêu đề trang (`h1`) | `1.25rem` (20px) | 700 |
  | Tiêu đề ô (`h2` / tile) | `0.8125–0.875rem` (13–14px) | 700 |
  | Số KPI lớn | `1.5rem` (24px) | 700 |
  | Nội dung chính | `0.75–0.8125rem` (12–13px) | 400/600 |
  | Nhãn KPI (viết hoa) | `0.6875rem` (11px) | 400 |
  | Chú thích / meta | `0.6875rem` (11px) | 400 |
  | Chú giải biểu đồ, header bảng | `0.625–0.6875rem` (10–11px) | 400 |
- Số tiền/token: phân cách hàng nghìn bằng dấu chấm (12.483 · 412.600đ · 5,4M).

## 2. Màu — Light theme (WCAG AA đã kiểm chứng)

| Token | Giá trị | Dùng cho |
|---|---|---|
| `--bg` | `#eef2f7` | nền trang |
| `--surface` | `#ffffff` | mặt thẻ/ô |
| `--surface-topbar` | `#ffffff` | nền topbar |
| `--surface-muted` | `#f1f5f9` | nền phụ, tab chưa chọn, thanh điều khiển |
| `--border` | `#e2e8f0` | viền thẻ, đường kẻ bảng trang trí |
| `--border-strong` | `#64748b` | viền form control, nút Secondary, ranh giới UI (≥ 3:1) |
| `--text` | `#0f172a` | chữ chính |
| `--text-secondary` | `#334155` | chữ mô tả phụ trợ cấp 2 |
| `--muted` | `#475569` | chữ phụ (6,92:1 trên `--surface-muted`, 7,58:1 trên `--surface`) |
| `--faint` | `#526077` | chú thích mờ, header bảng, `"— chưa nối"` (6,37:1 trên `--surface`) |
| `--accent` / `--accent-fill` | `#2563eb` / `#2563eb` | màu chính, link, nền nút Primary & chip chọn (5,17:1) |
| `--accent-strong` / `--accent-text` | `#1d4ed8` / `#1d4ed8` | chữ trên nền accent nhạt, hover |
| `--accent-soft` | `#eff6ff` | nền mục đang chọn |
| `--success` / `--success-fill` | `#047857` / `#047857` | thành công, trạng thái active, nền nút Allow (5,48:1) |
| `--error` / `--error-fill` | `#dc2626` / `#dc2626` | lỗi, nền nút Danger & Block (4,83:1); chữ đậm trên error-bg dùng `--error-strong` (`#b91c1c`, 5,91:1) |
| `--error-bg` / `--error-border` | `#fef2f2` / `#fecaca` | nền ô lỗi |
| `--warning` | `#b45309` (tiêu đề `#92400e`) | cảnh báo |
| `--warning-bg` / `--warning-border` | `#fffbeb` / `#fde68a` | nền ô cảnh báo |
| `--cache` | `#0f766e` (đường biểu đồ `#0d9488`) | mọi thứ liên quan cache |
| `--cache-bg` / `--cache-border` | `#f0fdfa` / `#99f6e4` | nền ô cache |
| `--info-bg` / `--info-border` / `--info-text` | `#eff6ff` / `#bfdbfe` / `#1e40af` | ô thông tin (agent commit…) |
| `--scrollbar-thumb` / `-hover` | `#64748b` / `#475569` | con trượt thanh cuộn trên rãnh `transparent` (≥ 4,34:1) |

## 3. Màu — Dark theme (WCAG AA đã kiểm chứng)

| Token | Giá trị | Dùng cho / Ghi chú |
|---|---|---|
| `--bg` | `#0b1120` | nền trang |
| `--surface-topbar` | `#0f172a` | nền topbar |
| `--surface` | `#111c33` | mặt thẻ/ô |
| `--surface-muted` | `#1e293b` | nền phụ, tab chưa chọn, hover bảng |
| `--border` | `#1e293b` | viền thẻ/bảng trang trí (đường lưới biểu đồ `#16233c`) |
| `--border-strong` | `#64748b` | viền form control, nút Secondary (3,57:1 trên `--surface`) |
| `--text` | `#f1f5f9` | chữ chính |
| `--text-secondary` | `#cbd5e1` | chữ mô tả phụ trợ cấp 2 |
| `--muted` | `#94a3b8` | chữ phụ |
| `--faint` | `#8496ae` | chú thích mờ (5,62:1 trên `--surface`, 4,84:1 trên `--surface-muted`) |
| `--accent` / `--accent-fill` | `#60a5fa` / `#2563eb` | chữ/link/đường nét (`#60a5fa`, 6,67:1) tách khỏi nền nút Primary/chip chữ trắng (`#2563eb`, 5,17:1) |
| `--accent-strong` / `--accent-text` | `#93c5fd` / `#93c5fd` | chữ trên `--accent-soft` (`#172554`, 8,15:1) |
| `--accent-soft` | `#172554` | nền mục đang chọn |
| `--success` / `--success-fill` | `#34d399` / `#047857` | chữ/chấm active (`#34d399`, 8,83:1) · nền nút Allow đặc chữ trắng (`#047857`, 5,48:1) |
| `--error` / `--error-fill` | `#f87171` / `#dc2626` | chữ/icon lỗi (`#f87171`, 6,13:1; chữ phụ `#fca5a5`) · nền nút Danger/Block chữ trắng (`#dc2626`, 4,83:1) |
| `--error-bg` / `--error-border` | `#2a1215` / `#7f1d1d` | nền ô lỗi |
| `--warning` | `#fcd34d` | cảnh báo |
| `--warning-bg` / `--warning-border` | `#2a1f08` / `#713f12` | nền ô cảnh báo |
| `--cache` | `#2dd4bf` (chữ phụ `#5eead4`) | mọi thứ liên quan cache |
| `--cache-bg` / `--cache-border` | `#0b2422` / `#134e4a` | nền ô cache |
| `--info-bg` / `--info-border` / `--info-text` | `#0b1e3a` / `#1e3a8a` / `#93c5fd` | ô thông tin |
| `--scrollbar-thumb` / `-hover` | `#64748b` / `#94a3b8` | con trượt thanh cuộn trên rãnh `transparent` (3,57:1 trên `--surface`, 3,96:1 trên `--bg`) |

Nguyên tắc: phân lớp bằng **độ sáng + viền**, không đổ bóng nặng. Màu ngữ nghĩa giữ nguyên "họ"
ở cả hai theme, chỉ tăng sáng ở dark. Trạng thái không bao giờ chỉ bằng màu — luôn kèm icon/chữ
(✓ ❌ ⚠ 💾 ●).

## 4. Màu theo loại dây (chain) & client

| Loại | Light: nền / chữ | Dark: nền / chữ |
|---|---|---|
| TEXT + TOOL | `#dbeafe` / `#1d4ed8` | `#172554` / `#93c5fd` |
| VISION | `#ede9fe` / `#6d28d9` | `#2e1065` / `#c4b5fd` |
| SINH ẢNH | `#fce7f3` / `#be185d` | `#500724` / `#f9a8d4` |
| SINH VIDEO | `#fef3c7` / `#b45309` | `#451a03` / `#fcd34d` |

Thanh bar Theo client: `#2563eb` · `#38bdf8` · `#a78bfa` · `#cbd5e1` (dark: màu cuối `#475569`).

## 5. Màu biểu đồ

| Đường | Light | Dark |
|---|---|---|
| Request (diện tích + nét) | `#2563eb` (fill 12%) | `#60a5fa` (fill 18%) |
| Lỗi % (nét đứt) | `#dc2626` | `#f87171` |
| Chi phí thực trả | `#2563eb` | `#60a5fa` |
| Chi phí không cache (nét đứt) | `#94a3b8` | `#64748b` |
| Cache hit % (nét chấm) | `#0d9488` | `#2dd4bf` |
| Vùng tiết kiệm nhờ cache | `#0d9488` fill 13% | `#2dd4bf` fill 15% |
| Tooltip | nền `#0f172a`, chữ `#e2e8f0` | nền `#1e293b` viền `#334155` |

## 6. Kích thước & khoảng cách

- Thanh top: `min-block-size: var(--topbar-h)` (**52px**). Nội dung: padding trang **24px**, khổ tối đa theo lưới 1200px của mockup.
- Bo góc: thẻ lớn **14px** · ô con/cảnh báo **10px** · nút & ô nhập **8px** · pill/tab bo tròn **12px** (pill loại dây 11px).
- Ô KPI: `min-block-size: 6rem` (**96px**). Khoảng cách giữa các ô: **12px** trong hàng, **14–16px** giữa các hàng.
- Nút chuyển khoảng thời gian / tab: `min-block-size: 1.5–1.875rem` (24–30px trên desktop; `2.75rem`/44px trên touch).
- Công tắc Sáng/Tối/Auto: `min-block-size: 1.75rem` (28px), bo 14px, mục đang chọn là ô con nền `--surface` + viền `--border-strong`.
- Thanh cuộn: mảnh 10px, token màu riêng (`--scrollbar-thumb`) — chi tiết ở `COMPONENTS.md` mục M.

## 7. Chuyển động & quy tắc kèm theo

- Chuyển động dùng **token thời lượng/easing khai trong `animation.css`** — file CSS riêng cho toàn bộ chuyển động (token + keyframes + rule mặc định + khối reduced-motion), nạp sau `tokens.css` vì dự án đã vào dev; cấm hardcode thời lượng/easing trong component, tôn trọng `prefers-reduced-motion` — xem khối **Chuyển động** ngay dưới đây.
- **Chuyển động — token**: `--dur-fast: 120ms` (hover/focus/đổi màu) · `--dur-base: 200ms` (mở/đóng, trượt, mở rộng) · `--dur-slow: 320ms` (chuyển cảnh lớn) · `--ease-out: cubic-bezier(0.2, 0, 0, 1)` (vào) · `--ease-in: cubic-bezier(0.4, 0, 1, 1)` (ra) · `--ease-standard: cubic-bezier(0.2, 0, 0, 1)` (đổi trạng thái tại chỗ). Mọi chuyển động UI nằm trong 120–320ms.
- **Chuyển động — nguyên tắc**: chỉ animate `transform` và `opacity`; cấm animate thuộc tính layout (`width`/`height`/`top`/`left`/margin) — ngoại lệ duy nhất đã chốt là khối `<details>` mở bằng `block-size` (COMPONENTS mục K). Quãng trượt ≤ 8px. Chuyển động không bao giờ là tín hiệu trạng thái duy nhất (luôn kèm chữ/màu). Không easing nảy (bounce/elastic), không parallax, không chuyển động trang trí tự chạy, không nhấp nháy quá 3 lần/giây.
- **Chuyển động — theo phần tử**: Dialog & Popover (mục H, J): vào `--dur-base`/`--ease-out`, opacity 0→1 + `translateY(4px)→0` (Dialog thêm `scale(0.98)→1`); ra `--dur-fast`/`--ease-in`; kỹ thuật `@starting-style` + `allow-discrete` theo quy tắc Dialog/Popover ở mục này. Toast (mục F): vào `--dur-base` trượt từ mép + fade, ra `--dur-fast` fade; toast dưới trượt lên bằng transform khi toast trên rời đi. Thu gọn/mở rộng (mục K): chevron xoay `--dur-base`, nội dung theo cơ chế `details-content` ở mục K. Tab & segmented (khoảng thời gian, tab biểu đồ, Sáng/Tối): chỉ thị trượt `--dur-base`/`--ease-standard`, nội dung thay tại chỗ không fade chéo. Dòng mới ở panel trực tiếp (§17) và Logs LIVE: vào `--dur-base`, `translateY(-4px)` + fade; đang Tạm dừng thì không animate (chỉ tăng bộ đếm chờ); lượt đang chạy cập nhật số tại chỗ, không animate. Biểu đồ (mục AF): không animation khi LIVE thêm điểm hay đổi khoảng — điểm hiện ngay, trục không bao giờ chuyển động; tooltip fade `--dur-fast`, không trượt theo điểm. Số liệu KPI/tile: thay ngay, **không chạy số (count-up)**. Kéo thả leg (Studio): leg đi theo con trỏ bằng transform, thả là chốt ngay bằng `moveBefore()` — không FLIP bay về, vạch chỉ thị thả đứng yên. Hover/focus: đổi nền/viền `--dur-fast`, không scale.
- **Chuyển động — chấm LIVE**: nhấp nhẹ opacity chu kỳ 2.4s (1 → 0,55) để phân biệt "đang chảy" với số liệu tĩnh; nhấp dừng hẳn khi panel bị Tạm dừng hoặc mất kết nối — nút Tạm dừng của panel chính là cơ chế dừng theo WCAG 2.2.2 (Modern Web Guidance: chuyển động tự chạy song song nội dung phải có nút dừng); badge "Mất kết nối" (§17) đứng yên.
- **Chuyển động — khi `prefers-reduced-motion: reduce`**: tắt mọi trượt/scale/nhấp — hiện/ẩn ngay tại chỗ; animation của `::view-transition-*` tắt (theo quy tắc View Transitions ở mục này); skeleton đứng yên (mục L); thanh tiến trình indeterminate giảm tốc 6–10s, **không** `animation: none` (mục L); chấm LIVE đứng yên. Trạng thái cuối phải y hệt bản có chuyển động — reduced-motion chỉ bỏ đường đi, không đổi đích đến.
- **Theme Sáng/Tối/Auto chống FOUC**: đặt `<meta name="color-scheme" content="light dark">` trong `<head>` kèm inline script (không `type=module`, không `defer`) đọc `localStorage.getItem("color-scheme") ?? "light dark"` ngay dưới thẻ meta và đồng bộ qua sự kiện `storage` trên `window`. `:root` giữ mặc định `color-scheme: light dark` và ánh xạ override bằng `:root:has(> head > meta[name="color-scheme"][content="..."])` cùng `[data-theme]`; màu dùng `light-dark()` kèm fallback `@media (prefers-color-scheme: dark)`.
- Tương phản: chữ ≥ 4.5:1, thành phần UI ≥ 3:1 (cả hai theme), kèm `@media (prefers-contrast: more)` và `@media (forced-colors: active)`.
- Cập nhật trực tiếp bằng SSE (nhãn LIVE + chấm xanh); số RPM/TPM là số "bây giờ", tách khỏi tổng 24H.
- View Transitions: chuyển trang và thay đổi lớn trên canvas dùng `document.startViewTransition()` (fallback cập nhật DOM thẳng khi chưa hỗ trợ); **bắt buộc điều hướng focus về tiêu đề trang đích** (`tabindex="-1"`, `.focus()`) sau khi `transition.finished` và tắt animation của `::view-transition-*` khi `prefers-reduced-motion: reduce`.
- Dialog/Popover mở bằng `@starting-style`: phải transition cả `display` và `overlay`, đặt **`transition-behavior: allow-discrete;` tách riêng sau `transition`** (không gộp vào shorthand).
- Ô nhập tự giãn (ô tìm kiếm ⌘K, ô ghi chú) dùng `field-sizing: content` **bắt buộc kèm `min-inline-size` (vd `15ch`) và `max-inline-size` (vd `50ch`)** (hoặc `width: 100%` + `min-block-size`/`max-block-size` cho `<textarea>` để tránh co về `0px` hoặc tràn khung).
- `text-wrap: balance` chỉ áp trên chính thẻ tiêu đề (`h1, h2, h3, th`) — không đặt trên `*` hoặc thẻ container có nền/viền; văn bản dài dùng `text-wrap: pretty`.
- Chỉ dùng tính năng thuộc Baseline Widely Available; tính năng mới hơn (Popover API, Anchor Positioning, `moveBefore`, `interestfor`, `focusgroup`, `field-sizing`) phải tuân thủ chiến lược fallback trong `COMPONENTS.md`.

## 8. Component dùng chung

Kích thước, trạng thái và hành vi của nút bấm, badge, form, segmented Allow/Block, bảng, toast, trạng thái rỗng, dialog: xem `COMPONENTS.md` cùng thư mục.

## 9. Responsive & Mobile

Thiết kế gốc là desktop; xuống các cỡ nhỏ hơn thì **xếp lại bố cục, không thu nhỏ nguyên xi**. Ưu tiên container queries cho từng ô/panel, viewport queries cho khung trang.

### Mốc rộng
| Mốc | Bố cục |
|---|---|
| ≥1024px (desktop) | Đầy đủ như mockup: KPI 4 thẻ một hàng (cache hit đứng đầu), lưới 4 ô, inspector panel bên phải |
| 640–1023px (tablet) | KPI 2–3 ô/hàng, lưới 2 cột, inspector chuyển thành dialog trượt từ phải |
| <640px (mobile) | 1 cột; KPI 4 thẻ xếp lưới 2×2; bảng → thẻ; điều hướng dưới đáy |

### Mobile (<640px)
- **Bottom nav** cao 60px (dùng `min-block-size: 60px`), 4 mục (Dashboard · Studio · Providers · Logs): icon Lucide 20px + nhãn `0.625rem` (10px), mục đang chọn màu `--accent` + gạch/chỉ dấu hình khối (không chỉ màu). Bù tai thỏ/thanh hệ thống với `padding-bottom: max(0.75rem, env(safe-area-inset-bottom, 0px))` (và `safe-area-inset-left/right` khi `viewport-fit=cover`), đồng thời đặt `scroll-padding-bottom` trên `html` ít nhất bằng chiều cao bottom nav + safe-area inset để phần tử đang focus bàn phím không bị thanh đáy che mất (WCAG 2.4.11). Topbar rút gọn còn: logo, LIVE, nút tìm kiếm (⌘K thành icon có `aria-label`).
- Biểu đồ: 2 panel **chồng dọc** (không cạnh nhau), tab cuộn ngang được, mỗi panel cao tối thiểu 110px, chú giải rút gọn nhưng không bỏ họ chỉ tiêu nào.
- Bảng dữ liệu → **thẻ từng hàng** (nhãn: giá trị). Ngoại lệ: bảng Logs giữ dạng bảng cuộn ngang (có scrollbar theo mục M), **bọc trong `<div tabindex="0" role="region" aria-labelledby="...">`**, kèm `position: sticky` cho header (`thead`) và cột định danh đầu để người dùng bàn phím cuộn và đọc được cột.
- Dialog form mở **toàn màn hình**. Ô nhập trên mobile: `min-block-size: 2.75rem` (44px), `font-size: max(1rem, 1em)` (**16px** — tránh trình duyệt tự zoom khi focus).

### Lớp touch — `@media (pointer: coarse)`
- Mọi vùng bấm tương tác (nút, mục menu popover, segmented, tab, ô select) đạt tối thiểu **44×44 CSS px** (`min-block-size: 2.75rem; min-inline-size: 2.75rem` = `--target-size` theo WCAG 2.5.5); hàng danh sách/bảng ≥ **48px** (`3rem`); hai mục bấm kề nhau cách ≥ 8px (hoặc mở rộng hit-area không chồng lấn).
- Thiết bị `pointer: fine` (chuột/trackpad) giữ nguyên số đo desktop trong COMPONENTS.md (tối thiểu 24×24 CSS px theo WCAG 2.5.8). Badge/chip chỉ để ĐỌC thì giữ nguyên kích thước; chip bấm được phải theo cỡ touch (`--target-size`).

### Routing Studio trên mobile = chế độ xem
- Xem các dây dạng danh sách lane thu gọn (collapsible, mục K — đúng bố cục §10); thao tác cho phép: tạm dừng/kích hoạt leg, di chuyển leg bằng nút ↑ ↓, duyệt hoặc từ chối commit của agent, mở form sửa (dialog toàn màn hình).
- **Kéo thả canvas chỉ có ở ≥1024px + pointer fine.** Không cố nhét canvas kéo thả vào màn hình cảm ứng nhỏ.

## 10. Trang Routing Studio

- **Studio CHỈ quản lý template/dây** (mô hình DESIGN.md §1: một template = đúng một dây). Trang hiện mọi template cùng lúc; thứ tự template hiển thị là thứ tự dây trong cấu hình. **Thiết kế hướng A (2026-12-19, được người dùng chọn sau khi xem ba prototype):** các lane xếp chồng, mặc định chỉ lane đầu tiên mở và lần kế tiếp chỉ lane được chọn còn mở; có ô tìm theo tên dây, tên/ID leg, provider và model; card leg xếp thành lưới co giãn theo chiều rộng thay cho hàng ngang cuộn. Lưới giữ thứ tự DOM trái sang phải, trên xuống dưới đúng thứ tự fallback. Ngoại lệ này thay quyết định lịch sử “mỗi template là một lane ngang” và khổ `158×64`; card hiện hữu được dùng lại, layout compact thuộc adapter Studio. Không có dropdown chọn dây. Yêu thích ghim lane lên đầu là tùy chọn theo user/trình duyệt, không thay cấu hình định tuyến.
- Nút **+ Template mới** là nút trong luồng ở cuối danh sách lane để không che inspector; lane mới vẫn xuất hiện trên cùng theo hành vi draft hiện có. **Việc gán template cho client nằm ở trang Clients (§15)** — Studio không chứa ma trận gán.
- **Dialog "+ Template mới"** (mục H, 560px): **Tên template \*** (trùng tên với template đang có → lỗi inline, không cho lưu) · **Bắt đầu từ** dạng radio hai lựa chọn: "Dây trống — thêm leg sau" hoặc "Sao chép dây của template khác" kèm select chọn template nguồn (mặc định là template của lane đang mở). Lưu → tạo trong **bản nháp** và lane mới xuất hiện **ở TRÊN CÙNG chồng lane**, trạng thái mở (dây trống thì thân lane hiện trạng thái rỗng mục G với nút "+ Thêm leg vào dây"); chưa Commit thì chưa có hiệu lực. Menu ⋮ trên đầu mỗi lane có **Nhân bản** (mở dialog này ở chế độ sao chép: tên điền sẵn "<tên> (bản sao)", nguồn khóa ở template của lane) · **Đổi tên** (dialog nhỏ, cũng qua bản nháp) · **Xóa template** — khóa kèm lý do khi template đang được bất kỳ ô nào gán ("Đang gán cho 3 ô ở trang Clients — gỡ gán trước"), không ai gán thì xóa qua hộp xác nhận (mục S), vẫn chỉ hiệu lực sau Commit.
- Bố cục desktop: **cột chồng lane** (trái, co giãn) + **inspector cố định 312px** (phải, sửa leg — giữ nguyên như đã duyệt). Thanh **bản nháp** cao 46px nền `--info-bg` viền `--info-border` ngay dưới tiêu đề trang, luôn hiện khi có nháp: số thay đổi + tóm tắt thay đổi + Hủy nháp / Xem diff / Mô phỏng / Commit (Primary, ghi rõ "Commit → v<n+1>").
- **Lane (dây)**: mỗi lane là một collapsible (mục K). **Đầu lane** cao tối thiểu 40px: tay kéo ⋮⋮ + tên template + số leg + badge tóm tắt (tỉ lệ lỗi · cache) + dòng nhỏ "Đang gán cho: …" (chỉ-đọc) + chevron mở/đóng; lane đóng vẫn lộ các tóm tắt này. Nút ghim và nút ↑ ↓ là điều khiển bố cục cá nhân/thứ tự cấu hình tương ứng; các hành động sửa dây nằm trong lane đang mở.
- **Lọc nhanh Studio** (thanh lọc nhanh, COMPONENTS §AE — chỉ lọc cách hiển thị, không thuộc bản nháp): ô tìm kiếm khớp **tên template · tên leg · provider** + chip **Tất cả · Có lỗi 24h · Chưa gán ô nào**. Lane không khớp thì ẩn; lane khớp nhờ một leg bên trong thì **tự mở** và thẻ leg đó được **khoanh sáng**; có nút ✕ xóa lọc và dòng "Đang hiện n/m dây" khi đang lọc.
- **Tìm kiếm nhanh trong Studio** chỉ lọc kết quả tìm, không sửa cấu hình: khớp tên/ID template, tên/ID leg, provider, model; kết quả hiện định danh đủ và mở lane/chọn đúng leg trong Inspector. Escape/Xóa dọn truy vấn. Đặt đầu trang phía trên danh sách để còn dùng khi dây dài.
- **Yêu thích lane** chỉ lưu trong UI state theo `(trình duyệt, user)`, không thuộc draft/API, không thay đổi thứ tự fallback của leg hoặc thứ tự lane đã commit. Lane yêu thích được ghim trước các lane khác theo thứ tự cấu hình tương đối; bật/tắt ngôi sao cập nhật tức thì và Hủy nháp không tác động cài đặt này.
- **Thứ tự lane**: lane mới tạo luôn nằm trên cùng theo hành vi cấu hình hiện hữu. Tay kéo dọc và nút ↑ ↓ đổi thứ tự lane qua draft `reorder_templates`; nút bàn phím/cảm ứng luôn hiện, chỉ cho di chuyển trong cùng nhóm ghim/chưa ghim để danh sách ghim vẫn ở trên. Thứ tự DOM theo thứ tự cấu hình trong mỗi nhóm; nhóm yêu thích là lớp ưu tiên cá nhân. Bản nháp mới chỉ đổi thứ tự, Commit mới có hiệu lực, Hủy nháp phục hồi thứ tự cũ.
- **Thân lane** nền `--surface-muted` chứa danh sách fallback dạng lưới compact. Thứ tự DOM và thị giác đều trái sang phải rồi xuống hàng tiếp theo; mỗi mục có số thứ tự rõ ràng. Kéo thả trên thiết bị chuột bàn chỉ bật từ tay nắm, giữ thẻ tại chỗ trong lúc kéo, đánh dấu vị trí đích, hủy bằng Escape/pointercancel và chỉ chốt qua thao tác draft khi thả; nút ↑ ↓ là thay thế bàn phím/touch. Inspector giữ vị trí cột phải ở desktop và bố cục một cột khi hẹp.
- **Khối đầu dây**: nền `--text` chữ `--surface`, 104×64, ghi "REQUEST VÀO" + loại request mẫu đang mô phỏng (badge). **Khối kết thúc**: 58×64 ghi "200 / hết dây: 5xx".
- **Thẻ leg**: min-width 158px, `min-block-size: 64px`, bo 10, viền `--border`; đang chọn = viền accent 2px; **leg mới trong nháp = viền accent nét đứt + nhãn "+ MỚI (nháp)"**; leg dùng chung nhiều dây có nhãn "dùng chung". Hàng 1: chấm trạng thái + tên `0.75rem/700` + "Prov X · n keys" `0.625rem` `--faint`. Hàng 2 (0.9.2): icon năng lực 20×20 (TEXT/TOOL/VISION/IMAGE/VIDEO) — năng lực bị cổng chặn hiện icon đỏ gạch chéo; mỗi icon mở `nh-popover` tooltip "tên năng lực · hỗ trợ/không hỗ trợ". Notice cooldown/tạm dừng/cổng chặn/lỗi cũng là icon 12px + tooltip chứa nội dung thông báo; chỉ thẻ active còn hàng 3 số liệu 24h (req · lỗi · cache) `0.625rem`. Cuối dây, trước khối kết thúc, có thẻ đứt nét "+ Thêm leg" mở bộ chọn leg từ catalog.
- Thứ tự DOM của thẻ leg trong một lane = thứ tự duyệt dây của template đó (agent đọc qua accessibility tree); các lane theo thứ tự cấu hình trong từng nhóm ghim; dây nối/mũi tên chỉ là trang trí `aria-hidden`. Trên desktop, kéo tay nắm đổi thứ tự mục trong lưới, giữ item gốc trong slot, dịch chuyển bằng `translate` và vẽ drop marker bằng `::before`/`::after`; pointerId khác bị bỏ qua, Escape/pointercancel/lost capture hủy thao tác và chỉ pointerup hợp lệ mới gọi thao tác draft. Chỉ đặt `touch-action: none` và `user-select: none` lên tay kéo (không khóa cuộn trên cả thẻ/lane); trên màn hình hẹp/touch ẩn tay kéo và dùng nút ↑ ↓. Thông báo trạng thái lane qua live region `polite`.
- Trong **+ Hook** từ 0.8.5 có `override_ua`, `set_headers`, **Khóa thời gian** (`time_lock`) và **Chặn khi cache hit thấp** (`cache_hit_guard`). Chọn loại để thêm hook vào **cuối dây** và mở Inspector của hook mới. Kéo thả hoặc dùng nút **trái/phải** để đổi vị trí giữa Leg / Hook / Sub-chain.
- Thẻ **Chặn khi cache hit thấp** hiện cả hai ngưỡng. Inspector mô tả hai cửa sổ theo token, phạm vi một leg và phục hồi qua fallback. Loại hook này chỉ giữ các thuộc tính chung, không có ô nhập ngưỡng. [Quy tắc và phạm vi bộ đếm](../backend/CACHE-HIT-GUARD.md).
- **Inspector của Hook UA/header:** giải thích tác dụng **cộng dồn xuống các leg phía sau**; hook sau chỉ ghi đè UA hoặc giá trị header trùng khóa, các header khác khóa được giữ và cộng dồn, không tự reset sau một leg. Ví dụ `Hook UA=A → Leg1 → Hook UA=B → Leg2`: Leg1 nhận UA=A, Leg2 nhận UA=B. **Bản vá 0.7.12:** Khi hook nằm cuối template, hiện ghi chú thông tin **"Hook ở cuối template này"**: chạy riêng template thì không có leg phía sau; khi dùng làm dây con, hook vẫn có thể áp dụng cho leg tiếp theo trong dây cha. Chỉ gợi ý di chuyển sang trái nếu muốn hook áp dụng cho leg trước đó trong template. Không suy ra hook vô tác dụng chỉ từ vị trí cuối template; muốn kết luận toàn chuỗi phải xét thứ tự sau mở rộng. Các hook UA/header giữ nguyên ngữ nghĩa này.
- **Khóa thời gian:** Inspector chọn **Allow/Block**, chỉnh nhiều khoảng giờ **HH:MM** và độ lệch UTC từng khoảng (hiện rõ mặc định **UTC+7**). Hook mới mặc định Allow với hai khoảng `09:00–11:00` và `13:00–17:00`, UTC+7. Có thêm/xóa khoảng, luôn giữ ít nhất một khoảng. Các khoảng hợp lại (OR); lấy đầu, bỏ cuối, cho phép qua nửa đêm. Hai đầu bằng nhau không hợp lệ; cuối `24:00` được đọc/sửa/lưu nguyên vẹn. Wire giữ `start_hour`/`end_hour`/`tz_offset` dạng số (phút chuyển thành phần thập phân), không lấy timezone trình duyệt. Validation sau blur/lưu, lỗi có nhãn và focus trường lỗi đầu tiên; không khóa nút Lưu chỉ vì form chưa hợp lệ. Thẻ hook tóm tắt chế độ, các khoảng và UTC offset.
- **Phạm vi khóa thời gian:** Chỉ áp dụng cho **leg kế tiếp sau khi mở rộng dây con**, tiêu thụ cả khi leg kế tiếp đã tắt hoặc bị gate khác chặn. Block bỏ qua leg đó để tới fallback kế tiếp; khóa không lan sang fallback. Allow chỉ cho phép trong bất kỳ khoảng giờ, ngoài giờ chặn; Block chặn trong giờ, ngoài giờ cho phép. Nhiều khóa liên tiếp trước cùng leg kết hợp AND. Hook cuối template vẫn giữ ghi chú phân biệt chạy riêng và leg tiếp theo trong dây cha, với phạm vi một leg. Đổi loại hook bỏ các field riêng loại cũ. UA/header tiếp tục cộng dồn theo quy tắc phía trên. [Hợp đồng backend](../backend/TIME-LOCK-HOOK-SPEC.md).
- **Bàn phím trong thẻ Hook / Sub-chain:** Enter/Space chỉ chọn thẻ khi chính thẻ có focus; không chặn hành vi mặc định của các nút con di chuyển/xóa.
- **Inspector (hướng B, 0.9.9):** panel phải chia tab nhiệm vụ **Cổng / Giới hạn / Chẩn đoán**; mỗi lúc chỉ hiện nội dung một tab, tên và trạng thái leg cùng hai switch phạm vi vẫn ở đầu. Switch **Trên dây này** và **Toàn hệ thống** nằm cạnh nhau, không hiện dòng gợi ý bên dưới để giữ giao diện gọn; key bị khóa/tạm ngưng nằm trong disclosure đóng sẵn để cảnh báo không chiếm chiều cao. Tab Cổng chứa 5 hàng năng lực và cảnh báo client chưa gán; Giới hạn gom Context/Output/Lượt gọi thành các ô ngắn; Chẩn đoán chứa Kiểm tra model, cấu hình Error Script, Logs leg và cảnh báo chi phí. Nút tab dùng `role=tablist/tab/tabpanel`, `aria-selected`, phím mũi tên trái/phải; touch target tối thiểu 44px và layout co về hai cột thông tin ở mobile.
- **Kiểm tra model trong Inspector (0.9.3):** nút **Kiểm tra model** gửi `POST /api/legs/{leg_id}/check-model` — một lượt gọi thật tối thiểu tới model, có thể tốn token. Nút khoá khi đang chạy; kết quả nằm trong `nh-note-box` (`role="status" aria-live="polite"`): "Đang kiểm tra model…", "Model hoạt động" kèm phản hồi, ms, protocol, key, hoặc "Model không hoạt động" kèm lỗi đã khử secret. Chọn leg khác xoá kết quả cũ; không ghi DB, không đổi trạng thái key hay thứ hạng định tuyến.
- **Đổi model (0.9.7):** phần nhận diện leg hiển thị model hiện tại cùng các model gần đây (tối đa ba) theo user; **Xem tất cả** mở danh sách model đã dùng ở các leg cùng provider, có ô tìm và trạng thái model đang dùng. Chọn mục chỉ cập nhật `model_id` trong bản nháp đang mở; thay đổi định tuyến chỉ có hiệu lực sau **Áp dụng**. Không gọi upstream để khám phá model, không thêm endpoint và không sửa trực tiếp catalog khi chưa Commit.
- **Thanh mô phỏng** dưới chồng lane, cao 46px nền `--cache-bg`: kết quả simulate gần nhất cho template của lane đang sửa (lane đang mở / có leg đang chọn) với một loại request mẫu (chọn loại để xem đường đi hiệu dụng sau cổng) + số cảnh báo; chỉ khi mô phỏng sạch mới bật nút Commit.
- Dưới cùng: dòng lịch sử phiên bản (v43 · ai commit · tóm tắt · Hoàn tác).
- Mobile: theo §9 — Studio là chế độ xem dạng lane thu gọn, không canvas kéo thả.

## 11. Dialog kịch bản xử lý lỗi (riêng từng leg)

- Mở từ Inspector của leg → tab "Kịch bản lỗi" → Sửa. Là `<dialog>` bản rộng (`size="wide"`): trên desktop `1440×1100` vùng nội dung đo được `1118px`, trên mobile `390×844` rộng `356px`, không tràn ngang. Tiêu đề ghi "Kịch bản xử lý lỗi"; phụ đề nêu leg + provider/model và nhấn mạnh kịch bản chỉ áp dụng cho leg này.
- **Thanh thư viện gọn (0.9.6):** đầu dialog dùng native `<select>` có nhãn "Chọn kịch bản", nhóm **Kịch bản có sẵn** (Chuẩn / Kiên trì / Dừng ngay) và **Kịch bản của tôi** (tên đã lưu + "Bản đang chỉnh sửa" khi đang ở bản nháp). Trạng thái cạnh đó ghi "Đang chỉnh sửa" hoặc "Đang dùng: <tên>". Cùng hàng là ô "Tên kịch bản riêng" và các nút **Lưu tên**, **Mặc định**, **Xóa kịch bản**. Ghi chú "Mặc định cho leg mới · không đổi leg này": lưu/mặc định chỉ tác động thư viện local theo user, không ghi catalog/draft và không đóng editor.
- **Đổi kịch bản khi đã sửa dở:** hiện xác nhận ngay trong panel (không mở thêm modal), nêu rõ sẽ bỏ chỉnh sửa chưa lưu; `Giữ lại` giữ nguyên bản nháp, nút chính là `Áp dụng preset` hoặc `Mở kịch bản`. Mọi thao tác sửa thực tế đánh dấu bản nháp bẩn; chọn mục `Bản đang chỉnh sửa` chỉ giữ nguồn draft, không thay nội dung. Lỗi/thông báo cũ được xóa khi đổi hoặc nhập tiếp, không dính sang bản mới.
- **Xóa kịch bản (0.9.6):** nút chỉ bật khi (a) đang chọn một kịch bản đã lưu trong "Kịch bản của tôi" và (b) host có `presetLibrary.remove(name)`; bản nháp đang sửa hoặc preset có sẵn không xóa được. Bấm mở xác nhận inline `role="group"` ngay trong panel: `Giữ lại` không đổi dữ liệu; `Xóa khỏi thư viện` gỡ đúng tên khỏi thư viện local, giữ nguyên bản nháp/script đang sửa và không đóng dialog, đồng thời chuyển nguồn về bản nháp đang sửa (đánh dấu có thay đổi chưa lưu). Mặc định cho leg mới là bản chụp độc lập nên không bị xóa theo tên. Kết quả qua `role="status"`.
- Thanh công cụ giữ **Sao chép từ leg khác** (dropdown chọn nhanh, mục J) và **Áp dụng nhiều Leg** (mở dải chọn đích khi cần). Đổi preset/kịch bản thay toàn bộ các chuỗi bên dưới; tuân thủ xác nhận ở trên nếu có chỉnh sửa chưa lưu.
- **Bố cục desktop hai cột (0.9.6):** cột trái `minmax(0, 1fr)` chứa kịch bản tùy chỉnh rồi bảng **Quy tắc mặc định · 7 lớp**; cột phải `17.5rem` là **Thử nhanh** luôn hiển thị, không cần bấm mở, và chỉ mô phỏng cục bộ (không gửi request thật). Thanh thư viện và chân dialog trải hết chiều rộng. Màn hẹp `≤ 860px` chuyển workspace thành một cột: quy tắc tùy chỉnh → 7 lớp mặc định → Thử nhanh; chân dialog xuống dòng. Control tương tác ở `pointer: coarse` đạt vùng chạm tối thiểu `44px`.
- Trong bảng mặc định, **mỗi lớp lỗi một hàng** (5xx · 429 · Timeout · Stream đứt · Key hết hạn mức · 4xx; các lớp theo hợp đồng backend hiện hành). Hàng có badge lớp lỗi + mô tả ngắn rồi **chuỗi bước** dạng chip nối bằng mũi tên →. Bước là chip: Thử lại ×n · Cooldown key Ns · Đánh dấu key chết · Key kế · Leg kế · Dừng (bước kết thúc). Nút "+ bước" ở cuối chuỗi mở popover thêm bước; mỗi chip có ✕ để gỡ; kéo hoặc ↑ ↓ để xếp lại thứ tự. Chuỗi là danh sách DOM có thứ tự để agent đọc/sửa qua `set_error_script`; bước có tham số vẫn mở được phần cài đặt chi tiết.
- Ràng buộc hiển thị ngay trong dialog: chuỗi phải kết thúc bằng **Leg kế** hoặc **Dừng** — dòng trạng thái ở chân dialog báo ✓ hợp lệ hoặc chỉ rõ hàng chưa hợp lệ. Ghi chú ngữ nghĩa đặt cạnh hàng/chip liên quan; hàng "Hết lượt" chỉ giữ cụm lựa chọn `Leg kế` / `Dừng` khi backend không cho phép dừng. Nút lưu khóa khi còn lỗi.
- **Chân dialog dính:** luôn hiển thị khi cuộn thân, gồm trạng thái hợp lệ, công tắc **Tự động khóa key**, ghi chú "Lưu vào bản nháp · hiệu lực sau khi Áp dụng ở Studio" và hai nút `Hủy bỏ` / `Lưu kịch bản` (Primary; thêm số Leg khi áp dụng nhiều Leg). Ở màn hẹp, trạng thái và hành động tự xuống dòng, nút vẫn đủ vùng chạm.

## 12. Trang Providers & Keys

- Vai trò tách bạch với Studio: trang này **khai báo** provider/leg/key và quản lý ví; Studio chỉ **xếp leg vào dây**. Đổi tên leg cũng ở trang này.
- Đầu trang: dải 4 ô thống kê nhỏ (cao 72px): tổng số dư các ví · keys đang hoạt động (n/m) · keys cần chú ý (ô warning khi > 0) · chi phí hôm nay. Nút: "+ Thêm provider" (Secondary) và "+ Thêm leg" (Primary — một Primary duy nhất).
- Thân: **mỗi provider một thẻ**, đầu thẻ gồm chấm trạng thái + tên + base URL + kết quả kiểm tra sống gần nhất (phản hồi ms) · số dư ví + nút + Leg ở phải. **Số dư ví không nạp trong app** — app gửi request tới API của provider để lấy số dư về hiển thị, đầu thẻ luôn ghi mốc "lấy từ API HH:MM" và app TỰ lấy theo chu kỳ đã cấu hình ở provider (mặc định 5 phút); app không giữ tiền. Trên thẻ provider có nút **"Nạp ví ↗"** — nút này chỉ **mở URL trang nạp ví của chính provider** ở tab mới (đích lấy từ cấu hình provider); provider chưa cấu hình URL nạp ví thì không hiện nút. Provider có ví sắp cạn: cả thẻ viền `--warning-border` + badge ở đầu thẻ.
- Trong thẻ: bảng leg (mục E) — cột Leg · Model · Năng lực · Template (leg đang ở dây của template nào, vị trí thứ mấy) · Req 24h · Trạng thái · ⋮. Mỗi hàng leg **mở rộng được** (collapsible) để lộ các key của leg đó.
- **Nút quản trị trên hàng leg** (menu ⋮ của hàng, luôn có): **Tắt/Bật leg** (leg tắt bị bỏ qua như bị cổng chặn, hàng mờ 75% — bật lại bất cứ lúc nào) · **Sửa** (mở form leg §13.2) · **Xóa leg** — khóa kèm lý do khi leg còn nằm trong bất kỳ dây nào ("Đang ở dây 'Chuẩn' vị trí 2 — gỡ khỏi dây trước"), leg không ở dây nào thì xóa sau một hộp xác nhận nêu rõ hậu quả. Tương tự ở cấp provider: menu ⋮ của thẻ provider có Tạm dừng/Kích hoạt lại · Sửa (form §13.1) · Xóa provider (khóa khi còn leg).
- **Hàng key**: tên key · giá trị **luôn che** dạng `sk-••••••••x7f2` (chỉ hiện 4 ký tự cuối) · badge trạng thái (Active / Cooldown Ns đếm ngược / Chết) · lần dùng gần nhất + số req · hành động Kiểm tra (test key) / Hiện key / ⋮. "Hiện key" phải xác nhận và **ghi vào lịch sử xem**; không bao giờ hiện full key trong danh sách. Thêm key qua dòng "+ Thêm key cho leg…" mở form (mục C).
- Cuối trang: 2 ô — "Keys cần chú ý" (sắp hết tiền kèm ước lượng thời gian còn lại · cooldown · key lâu không dùng) và "Biến động số dư" — so số dư giữa các lần lấy từ API để suy ra chi phí theo thời gian và phát hiện giảm bất thường.
- **Cách đăng nhập của provider**: API key, OAuth, hoặc **cả hai** (khai báo trong form provider). Với OAuth, "thông tin đăng nhập" của leg là **tài khoản đã kết nối** (hiện email + trạng thái kết nối), kết nối qua nút "Kết nối tài khoản" mở luồng OAuth của provider trong trình duyệt; token do router tự làm mới, khi hết hạn không làm mới được thì tài khoản chuyển trạng thái "Cần đăng nhập lại" và leg liên quan bị bỏ qua (không tính lỗi) tới khi đăng nhập lại. Một leg có thể có cả key lẫn tài khoản OAuth trong nhóm đăng nhập của nó. Provider OAuth thường đồng thời là subscription (quota do server provider tự tính — xem đoạn mô hình tính phí).
- **Hai mô hình tính phí của provider** (khai báo trong form provider): (1) **Ví topup** — trả theo dùng, có số dư tiền lấy từ API, nút "Nạp ví ↗"; (2) **Subscription theo tháng** — có gói + **quota** (theo request hoặc token) + ngày reset. Provider subscription **không có số dư ví và không có nút Nạp ví**: đầu thẻ hiện tên gói + % quota + ngày reset và nút **"Gói ↗"** (mở URL quản lý gói, component Q), trong thẻ có **thanh quota** (component T) ghi rõ đã dùng/hạn mức + số ngày còn lại. Ô "tổng số dư" ở đầu trang chỉ cộng các provider topup và ghi rõ số provider. **Quota do server của provider tự tính** — app không biết số chính xác: chỉ hiển thị mức dùng khi provider có API báo (ghi rõ nguồn + giờ lấy, vẫn là số tham khảo); số router tự đếm từ log chỉ là ước lượng và phải ghi nhãn "tham khảo". Cảnh báo gần hết quota chỉ có khi provider báo số. **Hết quota được phát hiện qua phản hồi lỗi của provider** (lớp lỗi key/hết hạn mức trong kịch bản lỗi của leg) — khi đó leg bị bỏ qua như bị cổng chặn (không tính lỗi) cho tới khi provider nhận lại hoặc tới ngày reset nếu đã khai báo.
- Mọi số dư ví ở trang này phải khớp với ô "Theo provider · số dư ví" ở Dashboard.

## 13. Form Thêm / Sửa provider và Thêm / Sửa model (leg)

Hai form là `<dialog>` (mục H): provider 560px, leg **720px (bản rộng)**. Thêm và Sửa dùng cùng một mẫu; bản Sửa có thêm khối trạng thái và vùng nguy hiểm.

### 13.1 Provider

Từ `0.8.17`, khi người dùng xóa UA hoặc xóa hết headers đã lưu, form gửi `extra.user_agent = null` hoặc `extra.extra_headers = {}` qua PATCH, kể cả khi đọc từ `headers` cũ. Bỏ trường khỏi PATCH sẽ giữ giá trị cũ. `override` trống hợp lệ và giữ UA client. Hook đặt UA được ưu tiên hơn Provider.

Kiểm tra từ repo root bằng `python -m pytest -q tests/e2e/test_v048_tier2_ua_keys_and_403_boundaries.py::test_provider_ua_clear_from_form_keeps_override_and_forwards_client tests/atoms/test_L3_outbound_translator.py::test_codex_ua_initial_and_recovery`. Dừng nếu còn UA cũ sau PATCH hoặc xuất hiện hai UA. Đã kiểm tra ngoại tuyến ngày 2026-12-15, chưa xác nhận trên upstream thật.
- **Mô hình tính phí** (chọn trước, đổi cả khối dưới): Ví topup (đường dẫn lấy số dư · chu kỳ tự lấy · URL trang nạp ví) hoặc **Subscription theo tháng** (tên gói · quota theo Request/Token · hạn mức mỗi kỳ (nếu biết — quota do server provider tự tính, số trong app chỉ là tham khảo) · ngày reset · URL quản lý gói — đích của nút "Gói ↗").
- Trường: Tên provider * (tiền tố tên leg suy ra từ tên này: Provider D → D-1, D-2…) · Base URL * · Giao thức (select: Tương thích OpenAI / Anthropic / Gemini / Khác) · khối thu gọn **Số dư ví — lấy từ API**: đường dẫn lấy số dư + chu kỳ tự lấy (mặc định 5 phút) + **URL trang nạp ví của provider** (đích của nút "Nạp ví ↗" ở trang Providers — mở tab mới sang web provider) — nhắc lại: app tự gửi request lấy số dư và không tự xử lý tiền · Trạng thái Hoạt động/Tạm dừng dạng segmented (tạm dừng provider = mọi leg bị bỏ qua, không tính lỗi).
- **Stream (0.8.11)** nằm ở **Clients → Bảo vệ phiên**. Form Provider chỉ dẫn đến Clients và báo cờ đệm cũ nếu có. POST/PATCH bỏ qua cả `extra.buffered_stream_recovery` và `extra.buffered_stream_max_duration_s` để backend giữ giá trị hiện tại. Hiển thị `legacy_stream_warning` khi lưu.
- Nút **Kiểm tra kết nối**: gửi 1 request thử tới Base URL, báo phản hồi/lỗi ngay trong form trước khi lưu.
- Bản Sửa: khối "Đang có n leg · m key"; vùng Xóa provider bị khóa chừng nào còn leg thuộc provider.

### 13.2 Model (leg)
- Hàng đầu: Tên leg (tự sinh theo provider, sửa được) · Model ID * kèm nút **"Lấy từ API ▾"** mở danh sách model thật của provider để chọn, tránh gõ sai.
- **Keys của leg**: mỗi key một ô nhập luôn hiển thị dạng che, nút "+ Thêm key" viền đứt.
- **Thuộc tính & cổng**: từng năng lực một hàng segmented Allow/Block (mục D) kèm ghi chú "mặc định từ catalog" / "khác mặc định"; Context tối đa + "cho phép tới" (hai ô số riêng); Output tối đa.
- **Cửa sổ giá theo giờ**: khối collapsible liệt kê cửa sổ (giờ · hệ số · Allow/Block từng cửa sổ) + thêm cửa sổ.
- **Kịch bản lỗi**: chọn preset ngay trong form; bảng tóm tắt đủ 7 lớp lỗi (`5xx`, `429`, timeout, stream, key hết hạn mức, `4xx`, hết lượt) và chuỗi hành động hiện tại; liên kết **Sửa chi tiết từng lớp lỗi…** mở dialog kịch bản lỗi (mục 11) chồng lên dialog này. Tạo/sửa leg gửi cả preset và script đã chỉnh vào catalog.
- **Thư viện kịch bản (0.9.5)**: trong editor dùng chung của Studio/form Leg, nhập tên và **Lưu thành tên riêng**, chọn tên để nạp lại; **Đặt làm mặc định** chụp bản đang sửa cho lần mở form **+ Leg** tiếp theo. Hai thao tác không đóng editor, không lưu leg hay bản nháp Studio. Lưu theo user/trình duyệt; không sửa leg hiện hữu, leg nhân bản giữ script nguồn. Tên 1–80 ký tự, không trùng (không phân biệt hoa thường), tối đa 100 bản. Script lỗi bị khóa nút; lỗi storage/tên hiển thị tại `role="status"`. Không thay mặc định backend/CLI.
- Chân form ghi rõ: lưu vào **catalog trực tiếp** (không qua bản nháp Studio); leg mới chưa thuộc dây nào. Vùng nguy hiểm khi sửa: Xóa leg bị khóa cho tới khi leg được gỡ khỏi mọi dây, dialog xác nhận ghi rõ hậu quả.
- Agent dùng cùng bề mặt dữ liệu (`add_leg`, `set_attribute`, `set_error_script`, tạo/sửa provider) — form và agent không bao giờ lệch nhau.

## 14. Trang Logs

- **Chi tiết request → Bỏ qua trước khi gửi** nằm ngay trên danh sách lần thử, mở sẵn và có thể thu gọn. Mỗi lượt lấy từ `NH_REQUEST_DEADLINE_PRESSURE` của `session_continuity` / `recovery` đúng request có `context.skipped_leg_id`. Gom các lượt liên tiếp cùng lý do theo thứ tự chẩn đoán, giữ cả leg lặp. Mục **Duy trì phiên** giữ từng mốc kèm leg và lý do. Chỉ hiện tổng số lần gửi upstream khi mốc kết thúc có `dispatch_count` hợp lệ. Ẩn nhóm khi thiếu dữ liệu về leg bị bỏ qua. Giữ nguyên `attempts` và cột Đường đi.
- **Bộ lọc đầy đủ** (bọc trong `<search>`, áp đồng nhất cho cả 2 chế độ xem và cho file xuất): ô tìm (mã request / session / turn / prompt / route_reason; tắt `autocorrect`/`autocapitalize`/`spellcheck`) · **khoảng ngày Từ–Đến** + preset 1H/24H/7/30/60 ngày · Client · Provider · Leg · Model · **Key** (chọn theo leg, hiện dạng che/vân tay — khớp `key_fingerprint` của repo) · Loại request · Kết quả (status) · **Lớp lỗi** (5xx/429/4xx/timeout/stream/chỉ cổng chặn) · **Đối soát** (đã khớp/lệch/chưa đối soát) · Cache (hit/miss). Bộ lọc ít dùng nằm sau nút "+ Bộ lọc khác" để thanh lọc không phình. Trạng thái LIVE (Đang chảy / Dừng đóng băng) nằm cùng thanh lọc. Cuối thanh lọc luôn có nút **"Đặt lại bộ lọc"**: một bấm đưa mọi thứ về mặc định (xóa ô tìm, mọi select về "Tất cả", khoảng ngày về 60 ngày, bỏ chọn tag) — không cần xác nhận, áp ngay cho cả hai chế độ xem.
- Dòng tóm tắt trên bảng: số request trong tầm nhìn · tỉ lệ lỗi · độ trễ p95 · chi phí · cache hit — tính theo đúng bộ lọc đang áp.
- **Ô Thời gian luôn hiện đủ ngày + giờ** (yêu cầu của người dùng): hai dòng trong một ô — dòng chính giờ **HH:MM:SS**, dòng phụ ngày **DD/MM/YYYY** chữ nhỏ màu muted; áp dụng ở cả hai chế độ xem (hàng lượt dùng thời điểm bắt đầu lượt, đủ cả giây). Log giữ 60 ngày nên chỉ giờ phút giây là không xác định được thời điểm. Hàng Logs vì vậy cao 48px. Xuất dữ liệu luôn ghi timestamp đầy đủ.
- Bảng (mục E): Thời gian · Client · Loại · **Đường đi** · Kết quả (badge) · **Vào · Cache · Ra · Cache %** · Chi phí · Độ trễ. Cột **Loại hiện dạng badge** (mục B) theo đúng bảng màu loại ở §4 — TEXT+TOOL xanh dương, VISION tím, SINH ẢNH hồng, SINH VIDEO vàng — luôn có chữ loại kèm màu (không chỉ màu), để quét nhanh request thuộc loại nào. Bốn cột token là **cột riêng** (không gộp một ô): số rút gọn dạng 48,2k ở bảng, số đầy đủ trong chi tiết mở rộng; **Cache % = cache ÷ (vào + cache)**, làm tròn số nguyên, hiện "—" khi mẫu số bằng 0, và tô **teal (họ màu cache)** khi ≥50% để quét nhanh. Cột Đường đi là trung tâm của trang: dạng chữ nén "A-1 ✕ 5xx → B-1", "A-2 ⛔ cổng: TEXT Block → B-1" — đọc một dòng biết ngay request chạy thế nào; cổng chặn hiện trong đường đi nhưng **không tính là lỗi**.
- Hàng mở rộng (collapsible, mục K): chi tiết request — mã request, phiên bản cấu hình lúc chạy, endpoint; **từng lần thử** đánh số (leg · key dạng che · kết quả/thời gian · hành động mà kịch bản lỗi của leg đã thực hiện); ghi chú quyết định cổng liên quan; hành động: Sao chép JSON · Mở leg trong Studio · Lọc theo request này.
- Nguyên tắc dữ liệu: chỉ lưu **siêu dữ liệu** (router chỉ route và ghi log, không quản context) — nội dung prompt/response không lưu mặc định; key luôn dạng che (mục R). Log giữ **60 ngày** (yêu cầu của nh-router để phục vụ đánh giá hiệu quả — repo cũ mặc định 14 ngày, cần đặt lại cấu hình dọn dẹp), xuất được **JSONL (mặc định — tối ưu cho agent) / CSV / JSON** theo đúng bộ lọc đang áp.
- Bộ lọc "Kết quả" có lựa chọn riêng **"Chỉ cổng chặn"** để kiểm tra cổng chặn đúng ý đồ mà không lẫn lỗi thật. Trên mobile bảng giữ dạng bảng cuộn ngang (ngoại lệ ở mục 9), bọc trong `<div tabindex="0" role="region" aria-labelledby="...">` có sticky `thead` và cột Thời gian/Client.
- **Phân trang lazy (bắt buộc — chỉ đạo 2026-11-19)**: log giữ 60 ngày nên **tuyệt đối không tải hết một lần** (trang sẽ đơ vài giây). Bảng luôn phân trang phía server theo đúng API sẵn có (50/trang, tối đa 200): **chỉ trang hiện tại được tải và dựng DOM** (tối đa bằng kích thước trang), chi tiết mở rộng (danh sách lần thử) cũng chỉ tải khi bấm mở dòng đó. Thanh phân trang dưới bảng: chọn kích thước trang **25 / 50 / 100** (mặc định 50) · "Tổng n dòng" · nút ‹ › và số trang rút gọn có dấu … · nhảy tới trang. Đổi bộ lọc/kích thước trang = về trang 1. Chế độ Theo lượt phân trang theo lượt, cùng thanh điều khiển. Khi LIVE đang chảy: ở trang 1 thì dòng mới vào đầu như §14 đã tả; đang ở trang khác thì **không tự xô trang** — hiện pill "Có n dòng mới — về trang 1" để người dùng tự quyết. Xuất file vẫn xuất toàn bộ theo bộ lọc (server xuất, không qua DOM).

- **Hiển thị request lỗi trong Logs** (áp cho cả 2 chế độ xem): chỉ request **thất bại cuối cùng** (hết dây/timeout/stream đứt không cứu được) mới nhuộm nền đỏ nhạt + badge error + ô đường đi họ error + một dòng trích lỗi cuối của upstream ngay dưới đường đi. Request **lỗi nhưng được failover cứu** → hàng trắng bình thường, badge 200, dấu ✕ chỉ nằm ở ô đường đi. **4xx do client** → badge xám trung tính, không nhuộm, không tính vào tỉ lệ lỗi của router. Chi tiết hàng lỗi mở rộng: danh sách lần thử (mục X) kèm thông báo lỗi upstream từng lần + hành động "Sao chép lỗi đầy đủ / Lọc các request lỗi giống vậy / Mở leg trong Studio". Ở cấp lượt: lượt lỗi khi mọi request đều lỗi (nhuộm như trên); lượt xong nhưng có request lỗi bên trong → hàng trắng + ghi chú warning "n/m request lỗi, đã failover cứu".
- **Gắn tag cho request / lượt** (component Y): người dùng (và agent) gắn tag tự do cho từng request hoặc cả lượt để lọc lại sau — phục vụ đánh giá hiệu quả trên 60 ngày log. Bộ lọc Logs có thêm ô **Tag** (chọn nhiều). Tag là dữ liệu mới backend phải lưu riêng (repo cũ chưa có tag cho log).
- **Chế độ xem theo lượt prompt (turn)** — yêu cầu cốt lõi của người dùng: biết **mỗi lượt prompt tốn bao nhiêu request, token và tiền**. Trang Logs có **2 chế độ xem** (segmented): Theo request · **Theo lượt prompt**. Session không phải chế độ xem riêng — nó là khóa lọc và được ghi trong dòng lượt. Một lượt = nhóm các dòng `request_logs` cùng (`session_id`, `turn_id`) — repo hiện tại đã có sẵn hai cột này và `sessions_repo` đã có mẫu tổng hợp tương tự theo session. Bảng lượt: Thời gian · Client · Session · Lượt · **Số request** · Tokens vào · Cache · **Cache %** (tính từ tổng vào/cache của cả lượt, cùng công thức như chế độ request) · Ra · **Chi phí** (tổng `cost_vnd`) · Giá gốc · Tiết kiệm % · Kết quả (lượt lỗi khi mọi request đều lỗi). Các request con khi mở rộng một lượt cũng hiện đủ Vào · Cache · Ra · Cache % như chế độ Theo request. **Một lượt có thể có 20–30+ request** (agent chạy dài): danh sách con trong vùng mở rộng **nạp theo đợt 10** — mở lượt chỉ dựng 10 request đầu, cuối danh sách có nút **"Hiện thêm 10 (còn n)"**, bấm mới dựng tiếp đợt sau (không dựng cả 30 dòng một lúc, cùng nguyên tắc lazy với phân trang §AD); đầu vùng mở rộng luôn có dòng tổng của lượt (số request · tokens · chi phí) để đối chiếu khi chưa mở hết; số thứ tự request con dùng số thường "#12" (không dùng số khoanh tròn, chỉ đủ tới ~20). Mở rộng một lượt = danh sách các request trong lượt (đường đi + tiền từng request) + dòng tổng. Failover/thử lại **vẫn tính vào tiền của lượt** vì người dùng thực sự tốn chúng. Dòng tóm tắt ở chế độ này: số lượt · TB request/lượt · **chi phí TB/lượt** · lượt đắt nhất · cache TB. Xuất CSV ở chế độ lượt = 1 dòng 1 lượt. Chi phí TB/lượt cũng nên có mặt ở Dashboard.

### Đối chiếu với repo smart-ai-router (kiểm chứng 19/11/2026)
- Dữ liệu thật nằm ở bảng `request_logs` (SQLite): mỗi request **một dòng = route CUỐI cùng** + `route_reason` dạng chữ. Các cột sẵn có mà trang phải tận dụng: client_label/client_token · provider/model · protocol · input/cached/output tokens + `predicted_cached_tokens` (đoán cache lúc route) · `cost_vnd` + `official_cost_vnd` + `saved_vnd` (thật vs giá gốc vs tiết kiệm — khớp Dashboard) · latency · status_code · `key_fingerprint` (định danh key dạng vân tay, khớp hiển thị che mục R) · đơn giá và tách chi phí (`price_*_per_1m`, `cost_calc_*`, `flat_per_request_vnd`) · `is_off_peak`/`peak_multiplier` (khớp cửa sổ giá theo giờ) · **`verification_status`** (đối soát tiền — hàng log có trạng thái đã/chưa đối soát, nên có badge + bộ lọc riêng) · `provider_request_id`/`client_request_id` · hậu kiểm cache (`prefix_hash`, `since_prev_request_s` — vì sao trượt cache).
- **Khác biệt lớn nhất**: repo hiện tại KHÔNG ghi từng lần thử failover (executor chỉ log route cuối; `route_telemetry` chỉ là tổng hợp theo giờ). Cột "Đường đi" và chi tiết từng lần thử trong thiết kế này là **yêu cầu dữ liệu MỚI cho backend nh-router** (ghi attempt-level log), không phải dữ liệu có sẵn — khi chưa có, chi tiết request tạm hiển thị `route_reason` của route cuối.
- Repo hiện tại **có lưu `user_prompt`** và cho tìm kiếm trên nó (cùng session_id/turn_id/route_reason); log cũng gom được theo **session/turn**. Thiết kế giữ khả năng tìm theo prompt/session như repo, chế độ xem chỉ có request và lượt — đã chốt không làm chế độ session riêng.

## 15. Trang Clients

**Điều phối (0.9.0):** mỗi hàng có nút **Điều phối** mở cấu hình trong hộp thoại. Chọn loại request, xem dây mặc định, thêm/xóa quy tắc với dây đích, model aliases, độ ưu tiên, bật/tắt và nhiều khung giờ (`HH:MM`, độ lệch UTC, allow/block). Lịch lặp hằng ngày, hỗ trợ qua nửa đêm; khung giờ không chồng nhau trong một quy tắc. Alias xét trước lịch và độc lập khung giờ, cùng ưu tiên giữ thứ tự. Alias có thể chứa khoảng trắng bên trong; dùng dòng mới hoặc dấu phẩy để tách nhiều alias. Không có quy tắc khớp thì dùng dây mặc định; chưa nối loại request vẫn trả 422. Lưu vào bản nháp và bấm **Áp dụng** để hiệu lực. Có thể mở/chỉnh/xóa policy khi client tắt; request của client tắt vẫn trả 403. Đây là ngoại lệ riêng cho nút Điều phối, các ô gán/token giữ luật khóa hiện hữu. Bốn ô gán là bốn dây mặc định; policy có thể chọn thêm dây cho từng ô. [Hợp đồng](../backend/CLIENT-ROUTE-POLICY.md).

**Bảo vệ phiên (0.8.1)** dùng nút trạng thái nhỏ trong hàng Client. Hiển thị **Kế thừa · Tắt**, **Kế thừa · Bật**, **Đang bật**, **Đã tắt** hoặc cảnh báo chưa đồng bộ. Lấy tóm tắt ngay trong danh sách, chỉ đọc chi tiết khi mở hộp thoại. Bảo vệ phiên độc lập với bật/tắt truy cập Client, bản nháp Studio và workspace. Lưu bằng revision của lần đọc, áp dụng cho request mới. Xung đột giữ bản nháp đến khi người dùng chọn tải lại.

Hộp thoại hiển thị nguồn và trạng thái hiệu lực riêng với chế độ đang sửa. Chọn mẫu 300 giây là thao tác chủ động. Dải thời gian lấy các mốc từ API xem trước, có diễn giải bằng chữ. Người dùng có thể mở cấu hình nâng cao và tùy chọn heartbeat SSE. Không lưu khi biểu mẫu chưa hợp lệ hoặc chưa có bản xem trước hợp lệ. [Hướng dẫn thực hành](../guides/USER-GUIDE.md).

Từ 0.8.11, **Bật riêng** cho chọn **Trực tiếp** (hồ sơ mới) hoặc **Giữ đến khi hoàn tất** cho tất cả hoặc một danh sách Provider không rỗng. Hồ sơ cũ đang bật giữ chế độ tương thích đến khi chọn cách trả mới hoặc chuyển đổi. **Tắt riêng** gửi `stream.mode=direct`. Hiển thị giới hạn từng tuyến và thay đổi trước/sau từ [REST](../backend/SESSION-CONTINUITY.md#rest-quản-trị), kể cả quy tắc quản trị khi tắt, cảnh báo thiếu lượt và chi phí. Chuyển đổi và hoàn tác đều cần xem trước rồi bấm **Lưu**. Chỉ dùng biên nhận đúng client và revision.

Trong **Logs → Chi tiết request**, chỉ hiện mục phục hồi khi có sự kiện `session_continuity` của chính request đó. Dữ liệu thiếu hiện `—`. Không suy nguyên nhân chuyển tuyến từ sự kiện trước đó.

- **Vai trò**: quản lý client (ứng dụng gọi router: Claude Code, Cursor, Cline, Hermes…) và **gán template theo ô client × loại request**. Routing Studio không chứa ma trận gán — trang này là nơi duy nhất gán. Thay đổi gán đi qua cùng bản nháp/commit/version như sửa dây ở Studio.
- **Đầu trang**: dải 3 ô thống kê nhỏ: client đang bật (n/m) · request 24h qua mọi client · client thiếu dây bắt buộc (0; ô chuyển warning khi > 0). Nút "+ Thêm client" (Primary, duy nhất ở trang).
- **Lọc nhanh Clients** (thanh lọc nhanh, COMPONENTS §AE — chỉ lọc cách hiển thị): ô tìm kiếm theo **tên client** + chip **Tất cả · Đang bật · Đã tắt · Thiếu dây bắt buộc**; lọc áp dụng ngay khi gõ/bấm (không nút Áp dụng), kèm dòng "Đang hiện n/m client" khi đang lọc và trạng thái rỗng (mục G) khi không client nào khớp. Dải thống kê ở đầu trang luôn tính trên TOÀN BỘ client, không theo bộ lọc.
- **Thân — bảng client** (mục E): cột **Client** (tên + token che kiểu mục R `sk-client-••••9f3a` + badge trạng thái Đang bật / Đã tắt) · **TEXT_TOOL (bắt buộc)** · **VISION** · **IMAGE** · **VIDEO** — bốn cột slot, mỗi ô là select chọn template hoặc "— chưa nối" · **Req 24h** · **Chi phí 24h** · ⋮.
- **Luật gán**: mỗi client tối đa 4 dây (4 ô), tối thiểu phải có TEXT_TOOL — `<select>` ở cột TEXT_TOOL chỉ liệt kê các template hiện có (**không** render option `"— chưa nối"`), nhất quán với dialog Thêm client; ba cột còn lại có `"— chưa nối"` để trống tự do. Ghi chú cố định dưới bảng: "Request thuộc loại chưa nối trả lỗi ngay vì không có dây để chạy."
- **Trạng thái client**: switch Bật/Tắt ở menu ⋮ hoặc ngay cột Client. Client đã tắt: hàng mờ 75%, mọi request của client đó bị từ chối ngay ở đầu vào (không tính vào lỗi router, vẫn ghi log với kết quả riêng). **Khi client đã tắt, toàn bộ ô gán template và các nút token trong hàng của nó bị khóa (disabled, không bấm/sửa được)** — chỉ nút Bật còn hoạt động; muốn đổi gán hay thao tác token phải bật client trước.
- **Token client KHÔNG phải bí mật** — nó chỉ để xác thực client nào đang gọi tới, như một định danh. Vì vậy: hiển thị trong bảng ở dạng rút gọn cho gọn, nhưng "Hiện token" mở xem đầy đủ ngay, không cần xác nhận, không tự che, không ghi lịch sử xem; nút Sao chép luôn sẵn. "Đổi token" (rotate) ở menu ⋮ chỉ là cấp lại định danh: token cũ mất hiệu lực ngay, token mới hiện ngay trong hàng. Phân biệt rõ với **API key của provider (mục R)** — đó mới là bí mật thật, giữ nguyên chế độ che/xác nhận/ghi log.
- **Thêm client**: dialog (mục H, 560px; bản vẽ `09-clients/client-add-dialog-current.svg`): phụ đề "Client là ứng dụng gọi router bằng token riêng." · **Tên client \*** (hint: "Tên hiển thị trong Dashboard, Logs và ma trận gán."; gửi trống → lỗi inline đỏ "Chưa nhập tên client" ngay dưới ô, dialog không đóng) · **Template cho TEXT_TOOL \*** — cạnh nhãn có pill đỏ "bắt buộc" (mục B), select chỉ gồm các template (mặc định "Chuẩn", KHÔNG có lựa chọn để trống), hint "Mỗi client phải có ít nhất dây TEXT_TOOL — không để trống được." · khối **"Dây tùy chọn"**: ba select VISION / IMAGE / VIDEO xếp dọc, mặc định "— chưa nối" · hộp ghi chú info (component AA) về token tự sinh · chân: Hủy bỏ / Thêm client. Token tự sinh khi lưu và hiện ngay trong hàng client mới — xem/sao chép lại tự do bất cứ lúc nào, không có hộp "hiện một lần".
- **Quản lý từng client — cụm hành động cuối hàng**: nút **Tắt / Bật** (Secondary nhỏ, luôn nhìn thấy) + nút **⋮** mở menu (mục J): **Sửa client…** · **Xem Logs của client này** (mở trang Logs với bộ lọc Client đặt sẵn) · **Đổi token** · **Xóa client…** (chữ đỏ). Cụm nút canh phải, mỗi nút 32px, khoảng cách 8px — cùng khuôn cụm hành động của hàng leg ở trang Providers. Client đang tắt: trong menu chỉ **Bật client** và **Xóa client…** dùng được; Sửa / Đổi token khóa kèm lý do (nhất quán luật khóa cả hàng khi tắt).
- **Dialog Sửa client** (mục H, 560px; bản vẽ `09-clients/client-edit-dialog-current.svg`): cùng khuôn dialog Thêm, mở từ menu ⋮. Các phần: **Tên client \*** (đổi tên chỉ đổi nhãn hiển thị — token, gán và lịch sử log giữ nguyên) · **Token client**: dòng token rút gọn kèm Hiện / Sao chép / Đổi token ngay trong dialog · bốn select gán (TEXT_TOOL bắt buộc + VISION / IMAGE / VIDEO) — sửa trong dialog hay sửa ô select ngay trên bảng là một, cùng vào bản nháp · **Vùng nguy hiểm** (mục S) ở cuối dialog chứa nút Xóa. Nút lưu: "Lưu thay đổi" — đóng dialog, thay đổi nằm trong bản nháp chờ Commit như mọi thay đổi gán.
- **Xóa client**: ở vùng nguy hiểm của dialog Sửa client (mục S); bị khóa khi client đang bật — phải tắt client trước mới xóa được, dòng khóa ghi rõ lý do. Khi đã tắt, bấm Xóa mở hộp xác nhận riêng nêu rõ hậu quả: client cùng các ô gán của nó bị xóa **sau khi Commit** (Hủy nháp thì khôi phục), token mất hiệu lực ngay khi commit, **log lịch sử giữ nguyên** và vẫn lọc được theo tên client cũ. Xóa xong, dải thống kê đầu trang và ô "Theo client" ở Dashboard cập nhật theo.
- **Khớp số liệu**: Req 24h và Chi phí 24h theo client ở trang này phải khớp ô "Theo client" ở Dashboard và bộ lọc Client ở Logs (cùng một nguồn số).

## 16. Hộp lệnh ngôn ngữ tự nhiên (⌘K mở rộng)

- **Điểm vào**: palette ⌘K dùng chung một ô nhập. Gõ tên trang/lệnh nhanh → kết quả điều hướng như cũ; gõ thành câu (hoặc không có kết quả khớp) → xuất hiện dòng "Xử lý lệnh bằng AI: '<câu đã gõ>' ⏎" ở cuối danh sách. Cũng mở được bằng nút "⌘K Lệnh" trên topbar.
- **Luồng xử lý**: gửi câu lệnh (**chỉ xử lý `Enter` khi `!event.isComposing`** để không gửi nhầm khi người dùng đang gõ dấu tiếng Việt qua IME) → trạng thái "Đang phân tích lệnh…" (skeleton, mục L) → model phân tích thành danh sách hành động trên đúng bề mặt tool của agent (DESIGN §4) → tạo **bản nháp** + validate + simulate tự động → hiện **thẻ xác nhận lệnh** (component AB): danh sách hành động đánh số viết bằng câu chữ đầy đủ ("Thêm leg B-1 vào template 'Chuẩn', sau A-2"), dòng kết quả mô phỏng, nút **Commit** / Xem diff / Hủy. Chưa bấm Commit thì không có gì thay đổi; Hủy = bỏ bản nháp.
- **Hỏi lại khi thiếu thông tin**: lệnh mơ hồ ("gắn dây cho Cline") → thẻ chuyển thành câu hỏi + chip chọn (TEXT_TOOL / VISION / IMAGE / VIDEO…); chọn xong mới phân tích tiếp. Không tự đoán những chỗ ảnh hưởng định tuyến.
- **Câu hỏi tra cứu**: lệnh dạng câu hỏi ("hôm nay leg nào lỗi nhiều nhất?", "tháng này tốn bao nhiêu tiền 1 lượt prompt?") → trả lời ngay trong thẻ bằng số liệu thật + nút mở trang liên quan (Logs/Dashboard). Không tạo bản nháp.
- **Hành động nguy hiểm** (xóa template, tắt client, gỡ leg khỏi mọi dây): thẻ xác nhận ghi rõ hậu quả bằng chữ (như mục S) và nút Commit đổi thành nút nguy hiểm — vẫn một lần bấm của người dùng, không thêm hộp xác nhận lồng nhau.
- **Model phân tích**: chạy qua chính router này bằng một client nội bộ dành riêng (ví dụ "Assistant", ô TEXT_TOOL của nó gán template rẻ/nhanh) — cấu hình ở trang Clients như mọi client; chi phí phân tích lệnh hiện trong Logs như request thường, gắn tag "lệnh-ui". Router chết dây của client Assistant thì hộp lệnh báo rõ "không phân tích được lệnh" và điều hướng ⌘K thường vẫn dùng được.
- **Agent-first nhất quán**: hộp lệnh chỉ là thêm một caller của cùng bề mặt tool — không thêm tool, không đường tắt riêng; mọi cam kết đều qua draft/commit/version như agent ngoài.

## 17. Dashboard — Hoạt động trực tiếp (panel theo dõi realtime)

Panel nằm ngay dưới hàng KPI của Dashboard (vị trí ưu tiên theo dõi, trước biểu đồ), chia 2 cột: **Request mới nhất** (~2/3) và **Lượt prompt mới nhất** (~1/3); mobile xếp dọc, cột Lượt nằm dưới cột Request.

- **Đầu panel**: tiêu đề "Hoạt động trực tiếp" + LIVE indicator (mục I) + nút **Tạm dừng / Dõi tiếp** (Secondary nhỏ). Tạm dừng chỉ đóng băng hiển thị (dữ liệu vẫn chảy ngầm, có dòng chữ "Đang tạm dừng — n request mới" để biết mình đang xem dữ liệu cũ), Dõi tiếp nhảy về dữ liệu mới nhất.
- **Dòng request** (cao ~36px, danh sách ngữ nghĩa, tối đa 8 dòng, dòng mới vào đầu): giờ **HH:MM:SS** · **badge loại request** (màu §4: TEXT+TOOL / VISION / SINH ẢNH / SINH VIDEO) · tên client · đường đi rút gọn theo mục V (vd "A-1 ✕ 5xx → B-1") · badge kết quả (200 / mã lỗi) · độ trễ · **số token chi tiết dạng gọn** "vào · cache · ra" kèm Cache % (vd "48,2k · 75,4k · 1,2k · 61%", cùng công thức và quy tắc teal như §14) · chi phí. Quy tắc màu lỗi **giống hệt Logs §14**: chỉ lỗi cuối chặng (hết dây) mới tô nền đỏ nhẹ + badge lỗi; request được failover cứu = nền trắng, badge 200; 4xx phía client = badge xám trung tính. Cache hit có ký hiệu ⚡ kèm chữ "cache" ở cuối dòng khi có.
- **Dòng lượt prompt** (tối đa 5 dòng): giờ bắt đầu HH:MM:SS · client · "Lượt n" · số request · tổng tokens · **chi phí lượt** (chữ đậm) · badge kết quả theo quy tắc của mục W (lỗi chỉ khi mọi request trong lượt đều lỗi; có request lỗi nhưng đã cứu thì ghi chú cảnh báo nhỏ). Lượt **đang chạy** có chấm LIVE nhỏ và các con số cập nhật tại chỗ khi có request mới thuộc lượt đó, không nhảy dòng.
- **Tương tác**: bấm dòng request → mở Logs ở chế độ Theo request, lọc đúng request đó; bấm dòng lượt → mở Logs ở chế độ Theo lượt, mở sẵn lượt đó. Cả panel là DOM chữ đầy đủ (agent đọc được trạng thái router hiện tại từ đây); hiệu ứng dòng mới trượt vào bị tắt khi `prefers-reduced-motion`.
- **Trạng thái chết**: mất kết nối SSE quá 15 giây → đầu panel đổi sang badge cảnh báo "Mất kết nối trực tiếp — dữ liệu lúc HH:MM:SS" (mục L), số liệu giữ nguyên kèm thời điểm, tự nối lại khi có mạng.
