# SPEC.md — Đặc tả kiến trúc NH Router

**Phiên bản:** `0.2.0`  
**Cập nhật:** `2026-11-22`  
**Trạng thái:** Đã hoàn thành toàn diện runtime `0.2.0` (Backend `app/` theo Micro-Atom `A1`–`A8`, CLI `nhctl`, REST/SSE API, `30/30` UI components `APPROVED`, Showcase `30/30`, `<nh-app>` shell & 5 màn hình chính vượt qua Playwright Chromium E2E QA).

---

## 1. Tổng quan hệ thống

`nh-router` là router proxy thế hệ mới cho các coding agent (Claude Code, Cursor, Cline, Roo Code, Codex, Hermes…), thay thế `smart-ai-router` theo nguyên tắc lõi: **chỉ định tuyến và ghi log, không quản lý hay cắt xén context**.

| Thành phần | Stack kỹ thuật đã chốt | Nguồn sự thật chi tiết |
|---|---|---|
| **Frontend (Routing Studio UI)** | TypeScript + Lit (Web Components, ưu tiên Light DOM cho DOM-order agent-readable) + Vite + `tokens.css` thuần (không Tailwind/framework CSS) | `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/tokens.css` |
| **Backend Proxy & Control Plane** | Python + FastAPI + SQLite theo **kiến trúc Micro-Atom (≤ 250 dòng/file, Facade ≤ 100 dòng)**; kế thừa `norm_atoms` và streaming B92–B95 từ `smart-ai-router` (đã phân rã); **đã chốt bỏ** 7 `harness_atoms`; làm lại route engine, gate, kịch bản lỗi, template & draft/commit | `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/BACKEND-PLAN.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md` |
| **Bề mặt cho Agent (Chính: CLI `nhctl`)** | **CLI Agent-First (`nhctl ... --json`)** là bề mặt điều khiển số 1 (Dual-Mode reload Snapshot & Semantic Exit Codes `0/2/3/4/5/6`); Web UI & REST API là lớp phụ dùng chung service layer (`draft` → `validate` → `simulate` → `commit`) + Hộp lệnh ⌘K | `AGENTS.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/DESIGN.md §4`, `skills/routing-studio-agent/SKILL.md` |
| **Kiểm thử** | `pytest` (28/28 PASS — kiến trúc Micro-Atom, DB/Security, Routing Engine, Control Plane, CLI `nhctl`, Proxy/Streaming, API/SSE, 300k Benchmark, Design Specs) · Vitest (33 files · 96/96 PASS — đủ 30 components `§A–§AF`, `app.test.ts`, `showcase.test.ts`, `screens.test.ts`) + Playwright Chromium E2E QA (`showcase.html` + live 5 màn hình PASS) | `tests/test_*.py`, `ui/src/__tests__/*.test.ts` |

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
| `AGENTS.md` | Chỉ dẫn nạp tự động cho mọi AI Agent vào repo (8 quy tắc Micro-Atom `A1`–`A8`, CLI `nhctl`, grep 1-hop) |
| `docs/ATOMIC-ARCHITECTURE-RULES.md` | Quy chuẩn kiến trúc Micro-Atom (≤ 250 dòng), cây thư mục 2 cấp, bảng tách module kế thừa, đặc tả CLI Agent-First `nhctl` và test guard AST |
| `docs/DESIGN.md` | Quyết định kiến trúc đã chốt (mô hình định tuyến, cổng, kịch bản lỗi, agent surface, stack kỹ thuật) |
| `docs/BACKEND-AUDIT-2026-11-20.md` | Audit `smart-ai-router` v2.7.77 và phán quyết GIỮ / LÀM LẠI / LÀM MỚI / BỎ |
| `docs/BACKEND-PLAN.md` | Kế hoạch & đặc tả kỹ thuật chi tiết Backend `0.2.0-plan-rev3` (DDL 13+3 bảng SQLite, phân quyền Control Plane, SSRF/AEAD, engine định tuyến, 18+ tools, REST APIs và bảng đóng `BR-01..BR-10`, `BI-01..BI-10`) |
| `docs/BACKEND-SPEC.md` | Tài liệu vận hành Backend, cấu trúc phân tầng DAG & bất biến bảo mật cho AI Agents (`0.2.0`) |
| `docs/UI-AUDIT-2026-11-20.md` | Audit bộ UI theo `modern-web-guidance` (đo WCAG & CSS/DOM/A11y) |
| `docs/design/UI-SPEC.md` | Thông số giao diện chuẩn cho Dashboard, Studio, Providers & Keys, Logs, Clients, ⌘K |
| `docs/design/COMPONENTS.md` | Đặc tả kích thước, trạng thái, hành vi cho 31 nhóm component dùng chung (`A`–`AE`) |
| `docs/design/COMPONENT-DEV-GUIDE.md` | Quy trình phát triển component UI (`1.2-nh-router`): folder-mỗi-component, light DOM bắt buộc, phân vai nguồn sự thật, pipeline `DESIGNED→APPROVED` |
| `ui/AGENTS.md` | Chỉ dẫn bắt đầu mỗi phiên làm việc UI cho AI Agent: thứ tự đọc tài liệu, lệnh verify (`vitest`/`build`/`pytest`), bẫy code hiện có, điều kiện dừng |
| `docs/design/tokens.css` | Bộ biến CSS chuẩn cho Light/Dark theme và scrollbar |
| `docs/design/mockups/INDEX.md` | Mục lục 74 file mockup thiết kế (59 bản `-current.svg` chuẩn) |
| `skills/routing-studio-agent/SKILL.md` | Bản nháp skill thao tác cấu hình định tuyến cho agent |

---

## 4. Audit & Bug Fix Matrix (Giai đoạn thiết kế)

| Mã | Nguồn phát hiện | Vấn đề | Giải pháp / Trạng thái |
|---|---|---|---|
| `BA-01` | `docs/BACKEND-AUDIT-2026-11-20.md` | Backend cũ chia cấu hình 2 nơi (JSON + SQLite), thiếu template/gate/error-script/draft-commit và log attempt-level | Đã lập lộ trình giữ module stream/norm/cost và làm mới control plane + attempt logs |
| `BA-02` | `docs/BACKEND-AUDIT-2026-11-20.md §5` | Review `BACKEND-PLAN.md` phát hiện 10 rủi ro bảo mật/đồng bộ/schema (`BR-01..BR-10`) và 10 cải tiến (`BI-01..BI-10`) | **ĐÃ VÁ TRONG `docs/BACKEND-PLAN.md` (`0.2.0-plan-rev2`)** — bổ sung phân quyền `InvocationContext`, dung hòa `BR-02` bỏ `client_token` khỏi `request_logs`, SSRF guard, AEAD secret encryption, khóa `internal_assistant` draft-only, `entity_revision`/`draft_revision`, chuẩn hóa `leg_credentials` & `max_output_tokens`, hạch toán cấp attempt & retention 60d |
| `BA-03` | `docs/ATOMIC-RULES-AUDIT-2026-11-20.md` | Review `ATOMIC-ARCHITECTURE-RULES.md` phát hiện 10 bug (`AB-01..AB-10`: lệnh grep `app\**\*.py` trả 0 file trên PS 5.1, sai số đếm 56→76 atoms, thiếu 4 file legacy, lệch parity `SKILL.md`, lỗ hổng `Tx:` & Dual-Mode) + 10 cải tiến (`AI-01..AI-10`) | **ĐÃ VÁ TRONG `docs/ATOMIC-ARCHITECTURE-RULES.md` (`0.1.1-rules`), `AGENTS.md`, `SKILL.md`** — đổi sang `Get-ChildItem app -Recurse`, sửa đếm `76/9`, bổ sung 4 dòng phân rã & ma trận dịch 1 chiều, đồng bộ 22 tools `SKILL.md`, thêm `Tx:`, Single Writer Path + read-only `reload-snapshot`, exit `7` & `schema_version` |
| `UA-C1` | `docs/UI-AUDIT-2026-11-20.md` | `tokens.css` đặt `* { scrollbar-width: thin; scrollbar-color: ... }` vô hiệu hóa `::-webkit-scrollbar` trên Chromium | **ĐÃ VÁ** — bỏ `*`, bọc `::-webkit-scrollbar` trong `@supports not (scrollbar-color: auto)` kèm `scrollbar-width: auto` và `@media (prefers-contrast: more)` |
| `UA-C2` | `docs/UI-AUDIT-2026-11-20.md` | `COMPONENTS.md §H` khóa cuộn modal bằng `body { overflow: hidden }` gây giật layout & hỏng sticky | **ĐÃ VÁ** — chuyển sang `dialog:modal` + `dialog::backdrop` `overscroll-behavior: contain` trong `tokens.css` & `COMPONENTS.md §H` |
| `UA-C3` | `docs/UI-AUDIT-2026-11-20.md` | 13 cặp màu trong `tokens.css` trượt WCAG AA (chữ < 4.5:1 hoặc UI/scrollbar < 3.0:1) | **ĐÃ VÁ** — chỉnh bảng màu Light/Dark, tách `--accent-fill`/`--success-fill`/`--error-fill` và thêm `--border-strong`; kiểm chứng tự động bởi `tests/test_design_spec.py` (9/9 PASS) |
| `UA-C4` | `docs/UI-AUDIT-2026-11-20.md` | Thiếu token được tham chiếu trong docs; `:root` khóa `color-scheme: light` thay vì `light dark` | **ĐÃ VÁ** — chuyển `:root` sang `color-scheme: light dark` + `light-dark()`, bổ sung toàn bộ token thiếu (`--surface-topbar`, `--text-secondary`, `--border-strong`, `--shadow`, `--target-size`…) |
| `UA-M1..M6` | `docs/UI-AUDIT-2026-11-20.md` | Thiếu quy chuẩn Popover (`auto`/`hint`/`manual`), `hidden="until-found"`, đơn vị `rem`, `:user-invalid` ↔ `aria-invalid`, IME `isComposing`, touch ≥ 44px, quy tắc Lit & `<progress>` | **ĐÃ VÁ** — cập nhật đầy đủ vào `COMPONENTS.md`, `UI-SPEC.md` và `DESIGN.md` §5/§8 |
| `BA-04` | Triển khai & QA E2E (`2026-11-22`) | `run_assistant_draft_flow.py` đọc sai khóa trả `"Phiên bản vNone"`; `op_leg_attributes_and_script.py` thiếu `attribute="enabled"`; `op_simulate_draft.py` chưa nhận `client_name`; chia sẻ DB giữa 2 tiến trình Python khi thiếu `NH_ROUTER_SECRET_KEY` sinh khóa tạm khác nhau làm lỗi giải mã AEAD | **ĐÃ VÁ** (`current_version or version or 1`, thêm `enabled` + `client_name`, cập nhật `README.md` bắt buộc đồng bộ `NH_ROUTER_SECRET_KEY` đa tiến trình) |
| `UA-E2E-1` | Static & Live Playwright QA (`2026-11-22`) | 37 token CSS thiếu trong 12 file `*.styles.ts`; `nh-chart` render HTMLUnknownElement `0x0` bên trong SVG; `nh-note-box` ẩn `message` khi có `content`; `nh-error-script-dialog` thiếu `attribute: "leg-id"` | **ĐÃ VÁ** — 0 token thiếu, dùng Lit `svg\`...\`` trong `nh-chart.ts`, render đồng thời `message` + `content`, thêm `attribute: "leg-id"` (đều có unit test hồi quy) |
| `UA-E2E-2` | Audit hợp đồng API & Mobile 390px (`2026-11-22`) | Studio/⌘K gửi `client_name` / đọc sai field `simulate` (`steps`/`final_status`) & `validation.valid` & `diff.summary_lines` & `create_template` `res.template.id`; Providers gửi sai CHECK enum; `<span class="sr-only">` (`position: absolute`) trong `nh-masked-secret` thoát khỏi `.nh-table__scroll` làm Clients mobile tràn 463px; Logs chế độ Theo lượt dùng sai khóa `summary` | **ĐÃ VÁ** — đồng bộ hợp đồng API 2 chiều Studio/Providers/Logs/⌘K, khóa capability `supported=false`, thêm `position: relative` trên `.nh-table__scroll` & `.nh-masked-secret` (overflow mobile 390px về **0px** cả 5 màn hình) |
