# Changelog

Tất cả thay đổi đáng chú ý của dự án `nh-router` được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.1] - 2026-11-20

### Added
- **`docs/BACKEND-PLAN.md`** (`0.2.0-plan-rev2`): tạo mới và hoàn thiện bản kế hoạch & đặc tả kỹ thuật Backend sau vòng review của Agent Z (`BR-01`..`BR-10`, `BI-01`..`BI-10`):
  - Bảng đối chiếu kế thừa từ `D:\Code\smart-ai-router` (v2.7.77), mục Anti-Regression ("Đã nói SAI → Quyết định ĐÚNG"), ma trận phân quyền Control Plane 4 Principal (`InvocationContext`, khóa cứng `internal_assistant` draft-only, Same-Origin/CSRF guard), chính sách SSRF (`validate_outbound_url`), mã hóa AEAD cho provider/OAuth/client secrets (`NH_ROUTER_SECRET_KEY`), và phương án dung hòa `BR-02` (cho phép `ui_admin` xem/sao chép client token tại trang Clients theo `UI-SPEC §15`, nhưng bỏ cột `client_token` khỏi `request_logs`, SSE, export và agent tools).
  - Giao thức xuất bản `Transaction-to-Snapshot` (`BI-02`), DDL đầy đủ 13+3 bảng SQLite hợp nhất (bỏ `provider_id` dư thừa ở `leg_credentials`, thêm `entity_revision`/`draft_revision`/`key_generation`, hạch toán `cost_vnd` + `billing_certainty` ở cấp `request_attempts`, `turn_id` fallback `single_<request_id>`).
  - Đặc tả Data Plane & Control Plane (`max_output_tokens`, `time_windows` qua nửa đêm + cấm overlap, tách `provider_quota_exhausted` khỏi `mark_key_dead`, ngữ nghĩa `retry`/`next_key`, patch-by-field khi `commit`, `undo_version`, typed alias cho 18+ tools `SKILL.md`, retention 60 ngày theo lô, SSE heartbeat 10s, benchmark 300k dòng) và bảng đối chiếu đóng 20 hạng mục `BR-01..10`, `BI-01..10`.

### Changed
- **`docs/design/tokens.css`** (vá C1–C4):
  - Chuyển `:root` sang `color-scheme: light dark`, `interpolate-size: allow-keywords`, `accent-color: var(--accent)`, hỗ trợ ghi đè qua `<meta name="color-scheme">` và `[data-theme]` kết hợp `light-dark()` + fallback `@media (prefers-color-scheme: dark)`.
  - Vá toàn bộ 13 cặp màu trượt chuẩn WCAG AA (Light `--muted: #475569`, `--faint: #526077`, `--success: #047857`, `--scrollbar-thumb: #64748b`, `--scrollbar-thumb-hover: #475569`; Dark `--faint: #8496ae`, `--accent: #60a5fa`, `--scrollbar-thumb: #64748b`, `--scrollbar-thumb-hover: #94a3b8`) và bổ sung các token thiếu (`--surface-topbar`, `--text-secondary`, `--border-strong`, `--accent-fill`, `--accent-text`, `--success-fill`, `--error-fill`, `--shadow`, `--font-mono`, `--target-size`), kèm `@media (prefers-contrast: more)` và `@media (forced-colors: active)`.
  - Bỏ `* { scrollbar-width: thin; scrollbar-color: ... }`, đặt trên `:root, .scroller` và bọc `::-webkit-scrollbar` trong `@supports not (scrollbar-color: auto)` kèm `scrollbar-width: auto`.
  - Thêm khóa cuộn modal thuần CSS bằng `dialog:modal { overscroll-behavior: contain; }` và `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }`.
- **`docs/design/COMPONENTS.md`** (vá C1–C3, M1–M4, M6):
  - Cập nhật §A–§E, §P, §AC, §AD dùng `min-block-size` và `rem` thay `height` cố định, chuyển viền control sang `--border-strong` và nền đặc chữ trắng sang `--accent-fill`/`--success-fill`/`--error-fill`.
  - Cập nhật §C (Form): tắt autocorrect cho mã/URL/key, đồng bộ `:user-invalid` ↔ `aria-invalid` + `aria-describedby` + live region, dùng `<input type="checkbox" switch>` có fallback.
  - Cập nhật §D (Tab pill): dùng `focusgroup="tablist nomemory"` + gạch chân pseudo-element cho Forced Colors Mode + `hidden="until-found"`.
  - Cập nhật §F (Toast): dùng `popover="manual"` trong `role="region"`, `ariaNotify()`, tạm dừng timer 8s khi có focus và hoãn toast nền khi modal mở.
  - Cập nhật §H (Dialog): dùng `showModal()`/`command="show-modal"`, `closedby`, `returnValue`, bỏ `body { overflow: hidden }`.
  - Cập nhật §J (Popover): tách 3 chế độ (`auto` + `commandfor` + `focusgroup` + `<hr>`, `hint` + `interestfor`, dropdown), bọc CSS Anchor Positioning trong `@supports (position-area: block-end)`, tách `transition-behavior: allow-discrete` khỏi shorthand `transition`.
  - Cập nhật §K (Collapsible): dùng `<details>`/`::details-content` hoặc `<button aria-expanded>` + `hidden="until-found"` + `beforematch`.
  - Cập nhật §L & §T: dùng `<progress>` gốc cho tiến trình/spinner/quota bar, tách riêng selector `-webkit-` và `-moz-`, giảm tốc animation khi `reduced-motion`.
  - Cập nhật §M, §R (copy bằng Invoker Commands + `opacity: 0` status), §Z (cột `TEXT_TOOL` bỏ hẳn option `"— chưa nối"`), §AE (bọc `<search>`).
- **`docs/design/UI-SPEC.md`** (vá C3–C4, M1, M3–M5):
  - Thêm `<meta name="text-scale" content="scale">`, bỏ `font-size` cố định ở `:root`/`html`, chuyển thang chữ sang `rem` + `line-height` không đơn vị + `min-block-size` (§1, §6); đồng bộ bảng token §2–§3.
  - Bổ sung `<meta name="color-scheme">` + inline script chống FOUC, quy chuẩn View Transitions + focus routing, `field-sizing: content` kèm giới hạn `min/max-inline-size`, `text-wrap: balance` chỉ đặt trên heading (§7).
  - Nâng touch target `@media (pointer: coarse)` lên ≥ 44×44px, thêm `safe-area-inset-bottom` & `scroll-padding-bottom` cho bottom nav, bọc bảng Logs/lane cuộn ngang trong `tabindex="0" role="region"` (§9, §10, §14).
  - Cập nhật luật `moveBefore()` chỉ gọi khi `pointerup` với `touch-action: none` chỉ đặt trên tay kéo `⋮⋮` (§10), đồng bộ cột `TEXT_TOOL` (§15), thêm guard `!event.isComposing` cho ⌘K (§16).
- **`docs/DESIGN.md`** (§5, §8 — vá M6): bổ sung quy chuẩn Lit Web Components (ưu tiên Light DOM hoặc giữ ID ARIA/Invoker cùng cây DOM, `connectedMoveCallback()`, `font: inherit` trong Shadow DOM, cấm `:host-context()`).
- **`docs/BACKEND-AUDIT-2026-11-20.md`**: chuyển phán quyết mục #3 (`harness_atoms`, 7 client harness adapters) từ **GIỮ** sang **BỎ** theo chốt 2026-11-20 (client định danh thuần bằng token ở trang Clients; chuẩn hóa giao thức chỉ ở `norm_atoms`), đồng bộ mục 4; cập nhật mục `5.5` ghi nhận toàn bộ `BR-01`..`BR-10` và `BI-01`..`BI-10` đã được vá vào `docs/BACKEND-PLAN.md` (`0.2.0-plan-rev2`).
- **`docs/UI-AUDIT-2026-11-20.md`**, **`SPEC.md`** (bổ sung dòng `BA-02`, dẫn chiếu `docs/BACKEND-PLAN.md` `0.2.0-plan-rev2`), **`README.md`**: cập nhật trạng thái 10 hạng mục từ PENDING → DONE và đồng bộ badge `11/11 Passing`.

### Tests
- Mở rộng `tests/test_design_spec.py` từ 4 lên **11 test** (bổ sung kiểm tra WCAG 2.1, `::-webkit-scrollbar`, `<dialog>`, đồng bộ token, quy chuẩn M1–M6, tính đầy đủ của `docs/BACKEND-PLAN.md`, và kiểm chứng đóng đủ 20 mã `BR-01..10`/`BI-01..10` cùng ràng buộc DDL/trust-boundary trong `docs/BACKEND-PLAN.md`) — **11/11 PASS**.

## [0.1.0] - 2026-11-20

### Added
- Khởi tạo git repository và `.gitignore` chuẩn hóa cho môi trường Python/Node/Vite.
- Tạo báo cáo audit UI `docs/UI-AUDIT-2026-11-20.md` đối chiếu `docs/design/tokens.css`, `docs/design/COMPONENTS.md`, `docs/design/UI-SPEC.md` và `docs/DESIGN.md` với bộ quy chuẩn `modern-web-guidance` (phiên bản `2026_11_10-47b4c80e`), kèm phép đo tương phản WCAG 2.1 cho toàn bộ bảng màu và danh mục 10 hạng mục cần cập nhật (`C1`–`C4`, `M1`–`M6`).
- Tạo `SPEC.md` (v0.1.0) tổng hợp kiến trúc hệ thống, stack kỹ thuật đã chốt, danh mục tài liệu và Audit & Bug Fix Matrix.
- Tạo `CHANGELOG.md` làm nhật ký thay đổi chuẩn của dự án.
- Tạo bộ test kiểm chứng baseline `tests/test_design_spec.py` (4 test kiểm tra bộ tài liệu cốt lõi, mục lục mockup và các token nền tảng trong `docs/design/tokens.css`).
- Kế thừa nguyên trạng bộ tài liệu thiết kế ban đầu: `docs/DESIGN.md`, `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/tokens.css`, 74 file trong `docs/design/mockups/` (59 bản `*-current.svg`), và `skills/routing-studio-agent/SKILL.md`.

### Changed
- Cập nhật `README.md` bổ sung badge trạng thái test (`4/4 Passing`) và mục lục đầy đủ tới các tài liệu đặc tả, báo cáo audit và lệnh chạy test.
