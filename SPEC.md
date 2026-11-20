# SPEC.md — Đặc tả kiến trúc NH Router

**Phiên bản:** `0.1.0`  
**Cập nhật:** `2026-11-20`  
**Trạng thái:** Giai đoạn thiết kế & chuẩn hóa đặc tả (chưa có mã nguồn chạy thực tế).

---

## 1. Tổng quan hệ thống

`nh-router` là router proxy thế hệ mới cho các coding agent (Claude Code, Cursor, Cline, Roo Code, Codex, Hermes…), thay thế `smart-ai-router` theo nguyên tắc lõi: **chỉ định tuyến và ghi log, không quản lý hay cắt xén context**.

| Thành phần | Stack kỹ thuật đã chốt | Nguồn sự thật chi tiết |
|---|---|---|
| **Frontend (Routing Studio UI)** | TypeScript + Lit (Web Components, ưu tiên Light DOM cho DOM-order agent-readable) + Vite + `tokens.css` thuần (không Tailwind/framework CSS) | `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/tokens.css` |
| **Backend Proxy & Control Plane** | Python + FastAPI + SQLite (kế thừa adapter, chuẩn hóa giao thức, streaming B92–B95, tính tiền/cache từ `smart-ai-router`; làm lại route engine, gate, kịch bản lỗi, template & draft/commit) | `docs/BACKEND-AUDIT-2026-11-20.md` |
| **Bề mặt cho Agent** | Tool nguyên tử dùng chung service layer với UI (đọc state → `draft` → `validate` → `simulate` → `commit` kèm khóa version lạc quan) + Hộp lệnh ⌘K | `docs/DESIGN.md §4`, `skills/routing-studio-agent/SKILL.md` |
| **Kiểm thử** | `pytest` (đặc tả & backend) · Vitest + Playwright (frontend khi khởi tạo) | `tests/test_design_spec.py` |

---

## 2. Mô hình miền & Luồng xử lý

1. **Phân loại đầu vào:** Request được phân loại theo endpoint + payload thành 1 trong 4 loại: `TEXT_TOOL`, `VISION` (ưu tiên khi có cả ảnh và tool), `IMAGE`, `VIDEO`.
2. **Template & Gán theo ô `(client, loại)`:**
   - 1 *template* = 1 danh sách leg có thứ tự (`DOM order = thứ tự duyệt dây`), không gắn cứng loại request.
   - Mỗi *client* có 4 ô gán (`TEXT_TOOL` bắt buộc; `VISION`/`IMAGE`/`VIDEO` tùy chọn — chưa nối thì trả lỗi ngay).
3. **Leg & Cổng thuộc tính (AND Gate):**
   - 1 *leg* = 1 cặp `Provider + Model` + nhóm key / tài khoản OAuth, có thể dùng chung trong nhiều template.
   - Cổng vào leg là phép `AND` của tất cả thuộc tính (`TEXT`/`TOOL`/`VISION`/`IMAGE`/`VIDEO`, `max_context`, `max_output`, khung giờ giá `Allow/Block`). Trượt cổng → nhảy êm sang leg kế, không tính là lỗi.
4. **Kịch bản xử lý lỗi riêng từng leg:** Cấu hình theo từng lớp lỗi (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`) với chuỗi chip hành động (`retry(n)` → `next_key` → `next_leg` / `stop`).
5. **Cập nhật trạng thái an toàn:** Mọi thay đổi định tuyến từ UI, agent ngoài hay hộp lệnh ⌘K đều đi qua quy trình `draft → validate → simulate → commit` (có khóa version chống ghi đè) và phát SSE tới UI đang mở. Riêng cấu hình Provider/Leg ở trang Providers & Keys lưu trực tiếp vào catalog.

---

## 3. Danh mục tài liệu trong dự án

| Tài liệu | Vai trò |
|---|---|
| `docs/DESIGN.md` | Quyết định kiến trúc đã chốt (mô hình định tuyến, cổng, kịch bản lỗi, agent surface, stack kỹ thuật) |
| `docs/BACKEND-AUDIT-2026-11-20.md` | Audit `smart-ai-router` v2.7.77 và phán quyết GIỮ / LÀM LẠI / LÀM MỚI |
| `docs/UI-AUDIT-2026-11-20.md` | Audit bộ UI theo `modern-web-guidance` (đo WCAG & CSS/DOM/A11y) |
| `docs/design/UI-SPEC.md` | Thông số giao diện chuẩn cho Dashboard, Studio, Providers & Keys, Logs, Clients, ⌘K |
| `docs/design/COMPONENTS.md` | Đặc tả kích thước, trạng thái, hành vi cho 31 nhóm component dùng chung (`A`–`AE`) |
| `docs/design/tokens.css` | Bộ biến CSS chuẩn cho Light/Dark theme và scrollbar |
| `docs/design/mockups/INDEX.md` | Mục lục 74 file mockup thiết kế (59 bản `-current.svg` chuẩn) |
| `skills/routing-studio-agent/SKILL.md` | Bản nháp skill thao tác cấu hình định tuyến cho agent |

---

## 4. Audit & Bug Fix Matrix (Giai đoạn thiết kế)

| Mã | Nguồn phát hiện | Vấn đề | Giải pháp / Trạng thái |
|---|---|---|---|
| `BA-01` | `docs/BACKEND-AUDIT-2026-11-20.md` | Backend cũ chia cấu hình 2 nơi (JSON + SQLite), thiếu template/gate/error-script/draft-commit và log attempt-level | Đã lập lộ trình giữ module stream/norm/cost và làm mới control plane + attempt logs |
| `UA-C1` | `docs/UI-AUDIT-2026-11-20.md` | `tokens.css` đặt `* { scrollbar-width: thin; scrollbar-color: ... }` vô hiệu hóa `::-webkit-scrollbar` trên Chromium | Ghi nhận ở audit baseline; sẽ vá trong bản cập nhật UI |
| `UA-C2` | `docs/UI-AUDIT-2026-11-20.md` | `COMPONENTS.md §H` khóa cuộn modal bằng `body { overflow: hidden }` gây giật layout & hỏng sticky | Ghi nhận ở audit baseline; sẽ thay bằng `dialog:modal` + `dialog::backdrop` `overscroll-behavior: contain` |
| `UA-C3` | `docs/UI-AUDIT-2026-11-20.md` | 13 cặp màu trong `tokens.css` trượt WCAG AA (chữ < 4.5:1 hoặc UI/scrollbar < 3.0:1) | Ghi nhận ở audit baseline; sẽ điều chỉnh bảng màu & bổ sung token `-fill`/`--border-strong` |
| `UA-C4` | `docs/UI-AUDIT-2026-11-20.md` | Thiếu token được tham chiếu trong docs; `:root` khóa `color-scheme: light` thay vì `light dark` | Ghi nhận ở audit baseline; sẽ đồng bộ token và `<meta name="color-scheme">` |
| `UA-M1..M6` | `docs/UI-AUDIT-2026-11-20.md` | Thiếu quy chuẩn Popover (`auto`/`hint`/`manual`), `hidden="until-found"`, đơn vị `rem`, `:user-invalid` ↔ `aria-invalid`, IME `isComposing`, touch ≥ 44px, quy tắc Lit & `<progress>` | Ghi nhận ở audit baseline; sẽ cập nhật đầy đủ vào `COMPONENTS.md`, `UI-SPEC.md`, `DESIGN.md` |
