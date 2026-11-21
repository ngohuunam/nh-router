# Changelog

Tất cả thay đổi đáng chú ý của dự án `nh-router` được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.2.0] - 2026-11-21

### Added
- **Wave 0 — Packaging & Guard (`pyproject.toml`, `app/__init__.py`, `app/config.py`, `tests/test_atomic_architecture.py`):** đóng gói entrypoint `nhctl = "app.cli.__main__:main"`, cấu hình tập trung `Settings`, và test AST tự động kiểm tra 8 quy tắc `A1`–`A8` (trần dòng, header `[ATOM]`, tên file 1-hop, cấm `.commit()`/`.rollback()` ngoài `Tx: owner`, DAG một chiều, parity `SKILL.md`).
- **Wave 1 — SQLite DB, Security & Snapshot (`app/db/`):** `StorageManager` (WAL, `RLock`, `BEGIN IMMEDIATE`), DDL 13+3 bảng (`schema_ddl.py`), mã hóa AEAD + fingerprint + masking (`crypto_aead.py`), SSRF outbound guard (`ssrf_outbound_guard.py`), `RoutingSnapshot` bất biến trong RAM (`snapshot_store.py`), 8 repo atom `Tx: participant`, và `maintenance_retention_60d.py` (`Tx: owner`, purge theo lô 1000 dòng).
- **Wave 2 — Core Control Plane, Routing Engine Logic & CLI `nhctl` (`app/core/`, `app/cli/`):**
  - Phân quyền 4 Principal (`invocation_context.py`) + Same-Origin/CSRF + single-use SSE ticket (`csrf_and_ticket_guard.py`).
  - Phân loại request 4 loại (`classify_atoms/`), Cổng AND (`gate_atoms/`), máy trạng thái Error Script 6 lớp + lọc bí mật (`error_atoms/`).
  - Quản lý nháp/commit/undo (`draft_atoms/`), CRUD catalog (`catalog_atoms/`), facade `control_plane.py` (22 tools `SKILL.md`), và CLI `nhctl` (`app/cli/cli_atoms/`) với `--json` + Semantic Exit Codes (`0,2,3,4,5,6,7`).
- **Wave 3 — Billing, Probe, Protocol Normalization & Upstream (`app/core/billing_atoms/`, `app/adapters/`):**
  - Tính chi phí `token_usd` / `flat_vnd` / `subscription` (`calculate_attempt_cost.py`), fingerprint phiên & Turn tracker, đối soát breakdown.
  - Probe ví thật & `/v1/models` (`probe_topup_wallet.py`, `probe_remote_models_and_health.py`) có SSRF guard `resolve_dns=True`.
  - Facade `normalizer.py` (≤ 70 dòng) + 8 `norm_atoms/` (OpenAI ↔ Anthropic, `/v1/responses`, SSE stream translators) và `upstream.py` + 10 `upstream_atoms/` (B95 capacity guard + `finally` flush log, B94 heartbeat, 6-class failover).
- **Wave 4 — Assistant `⌘K`, Thin REST API Adapters, SSE & Docs (`app/core/assistant_atoms/`, `app/api/`, `app/main.py`, `docs/BACKEND-SPEC.md`):**
  - Bộ phân tích lệnh tiếng Việt (`parse_vietnamese_command.py`, `run_assistant_draft_flow.py`) khóa cứng `internal_assistant` chỉ thao tác nháp.
  - 6 thin FastAPI adapters (`≤ 120` dòng/file) phục vụ Proxy `/v1/*`, Routing Studio, Providers/Legs/Keys, Clients, Dashboard/Logs, Health/SSE (`/api/internal/reload-snapshot`) và `app/main.py` phục vụ `ui/dist/`.
  - Tài liệu vận hành cho agent: `docs/BACKEND-SPEC.md`.
- **Wave 5 — Web UI (`ui/`):** Vite + TypeScript + Lit (Light DOM) + `ui/src/styles/tokens.css`, 5 màn hình (`Dashboard`, `Routing Studio`, `Providers & Keys`, `Clients & Token`, `Logs`), hộp lệnh `⌘K` (chặn `isComposing`) và dialog kịch bản lỗi 6 lớp.
- **Wave 5b — Quy trình phát triển component UI (`docs/design/COMPONENT-DEV-GUIDE.md` `1.2-nh-router`):** chốt mô hình folder-mỗi-component trong `ui/src/components/<nhóm>/<tên>/` (29 folder ánh xạ §A–AE; mục M/I không có folder), light DOM bắt buộc (cấm Shadow DOM), kỷ luật CSS light-DOM (selector dưới class gốc, đăng ký qua `adoptedStyleSheets`), pipeline nghiệm thu `DESIGNED→SPECIFIED→IMPLEMENTED→TESTED→APPROVED` và phân vai nguồn sự thật `COMPONENTS.md` (hình thức) ↔ `spec.md` cục bộ (chức năng). Dời 2 component có sẵn vào folder mới (`app/command-palette/`, `studio/error-script-dialog/`) kèm `spec.md` + snapshot `design-light/dark.svg` từ mockup; sửa import tại `main.ts`, `screen-studio.ts`, `app.test.ts`. Mục cấu trúc mới "§0" trong `docs/design/COMPONENTS.md`, dòng tài liệu mới trong `AGENTS.md` §1, `README.md`, `SPEC.md` §3. Quyết định người dùng: KHÔNG xây guard vitest quét cấu trúc component.
- **`ui/AGENTS.md` — chỉ dẫn bắt đầu phiên làm việc UI:** điểm vào cho AI Agent khi chạm `ui/` — vai trò UI là bề mặt phụ, thứ tự đọc tài liệu (guide → COMPONENTS §X → spec.md → UI-SPEC → tokens), lệnh verify copy-paste được với số đo thật (`vitest` 2/2 PASS ~8s · `build` ~1.1s · `pytest` 28/28 PASS ~36s, đo 2026-11-21), bảng cái SAI đã biết (độ sâu import `../../../api/client`, dialog div chưa phải `<dialog>`, hardcode `#dc2626`, cảnh báo Lit change-in-update, pattern chưa verify trên trình duyệt thật), điều kiện dừng-hỏi-lại và mục chưa làm (27/29 folder, showcase, tách styles). Thêm dòng trỏ tới trong `AGENTS.md` gốc, `COMPONENT-DEV-GUIDE.md` §1, `README.md`, `SPEC.md`.
- **Quy tắc cứng phát triển UI theo từng Atom (`ui/AGENTS.md` §3, `docs/design/COMPONENT-DEV-GUIDE.md` §5, `AGENTS.md` §1):** thiết lập quy tắc bắt buộc Agent phát triển UI tuần tự theo từng atom đơn lẻ (cấm làm một lượt nhiều atom khi không được phép rõ ràng); chuẩn hóa chu trình 6 bước khép kín (`Document atom (MWG)` → `Test đỏ` → `Code` → `Test xanh + Browser QA (MWG)` → `Document atom (tự APPROVED)` → `Document toàn dự án + Báo cáo`); làm rõ trạng thái mã nguồn `ui/` hiện tại chỉ là scaffolding/wireframe tạm để kết nối API/backend và sẽ được thay thế dần khi dev UI chính thức.
- **UI Atom §A — `<nh-button>` (`ui/src/components/common/button/`):** triển khai hoàn chỉnh component nút bấm đầu tiên theo chu trình 6 bước & `modern-web-guidance` (`nh-button.ts`, `nh-button.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`/`design-dark.svg`). Hỗ trợ Light DOM, 5 biến thể (`primary`, `secondary`, `ghost`, `danger`, `secondary-danger`), 2 kích thước (`md`, `sm`), `disabled` (`--border` bg, `--muted` text, `cursor: default`), `loading` (`aria-disabled="true"` + `aria-busy="true"` giữ nguyên focus, chặn Enter/Space/click), hover/active `color-mix(in oklab, ...)` tương phản chuẩn cả Light/Dark, `:focus-visible` có fallback `forced-colors`, `iconOnly` + `aria-label`, và Invoker Commands (`commandfor`/`command`). Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-button.test.ts`: 8/8 PASS + Visual QA trên `showcase.html`).
- **Tối ưu tốc độ kiểm thử toàn hệ thống (`ui/vite.config.ts`, `ui/AGENTS.md` §2, `tests/test_backend_benchmark_300k.py`, `tests/test_backend_cli_nhctl.py`):**
  - Frontend: cấu hình `pool: "threads"` (`singleThread: true`) + `isolate: false` dùng chung 1 môi trường `jsdom` cho toàn bộ suite (giảm `npx vitest run` từ **12.3–17.5s** xuống **~4.8s**); chuẩn hóa cụm verify nhanh cho UI (`vitest` + `build` + `pytest tests/test_design_spec.py` tổng ~7.8s).
  - Backend (giảm thời gian `pre-commit` hook xuống **< 15s**):
    - Tối ưu `app/db/db_atoms/repo_dashboard_metrics.py`: giới hạn `recent_turns` qua CTE `recent_keys` (top 200 lượt gần nhất theo `idx_logs_ts`) thay vì `GROUP BY` toàn bộ 300.000 dòng.
    - Chuyển `test_backend_benchmark_300k.py` sang chèn 300.000 dòng trực tiếp bằng SQLite `WITH RECURSIVE` kèm rebuild index sau khi insert (giảm từ 17.7–45.3s xuống **8.29s**, tránh cấp phát 300k tuple Python gây crash access violation trên Python 3.14); chuyển `test_backend_cli_nhctl.py` sang gọi `run_cli` in-process và giữ 1 smoke test subprocess thật (giảm từ 11.60s xuống **1.99s**). Toàn bộ 28 tests `pytest` trong pre-commit hook giảm từ **58–85.8s** xuống **14.64s**.
  - Quy tắc viết test tối ưu & chia giai đoạn full test (`AGENTS.md` §4, `ui/AGENTS.md` §3): cấm test lan man/lặp thừa, chia full suite thành 4 giai đoạn fail-fast **< 20s/giai đoạn** (Specs/Guard/Core → Control Plane/Proxy/API/CLI → Frontend Vitest/Build → Benchmark 300k), tổng hợp phủ 100% suite.
- **Cơ chế tự động tiếp nối `"dev ui tiếp"` (`ui/AGENTS.md` §6, `AGENTS.md` §1):** bổ sung thứ tự chuẩn 29 atoms (`§A → §AE`) và lệnh quét 1-hop `spec.md` giúp Agent tự tìm đúng atom tiếp theo cần làm mà không cần người dùng nhớ hoặc chỉ định tên component.
- **UI Atom §B — `<nh-badge>` (`ui/src/components/common/badge/`):** triển khai hoàn chỉnh component badge & trạng thái theo chu trình 6 bước & `modern-web-guidance` (`nh-badge.ts`, `nh-badge.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`/`design-dark.svg`). Hỗ trợ Light DOM, 6 họ ngữ nghĩa (`success`, `error`, `warning`, `cache`, `info`, `neutral`), 4 loại dây (`chain-text`, `chain-vision`, `chain-image`, `chain-video`), 3 kích thước (`md` 22px, `sm` 20px, `xs` 18px `"bắt buộc"`), chấm/icon `aria-hidden="true"` luôn kèm chữ, `@media (forced-colors: active)` viền `CanvasText`, và đếm ngược cooldown (`cooldown-seconds` với `tabular-nums`, tự chuyển `Active` + phát `nh-cooldown-end`, dọn timer trong `disconnectedCallback()`). Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-badge.test.ts`: 6/6 PASS + Visual QA trên `showcase.html`).
- **UI Atom §C — `<nh-form-field>` (`ui/src/components/common/form-field/`):** triển khai hoàn chỉnh component trường biểu mẫu theo chu trình 6 bước & `modern-web-guidance` (`nh-form-field.ts`, `nh-form-field.styles.ts` dùng token CSS + đăng ký `adoptedStyleSheets`, `index.ts`, `spec.md`, `design.svg`/`design-dark.svg`). Hỗ trợ 4 biến thể `input`, `textarea`, `switch` (`<input type="checkbox" switch>` kèm fallback `role="switch"` + CSS khi trình duyệt chưa hỗ trợ), `checkbox`; khởi tạo `aria-invalid="false"`, đồng bộ `aria-invalid="true"` + `aria-describedby` động khi `:user-invalid` hoặc lỗi server, thông báo qua 1 live region `aria-live="polite"` dùng chung toàn trang (trì hoãn 500ms), tự tắt autocorrect cho URL/monospace, mobile `font-size: max(1rem, 1em)` chống zoom iOS và `min-block-size: 2.75rem` trên `pointer: coarse`. Tích hợp vào `ui/src/showcase/main.ts`. Trạng thái: **`APPROVED`** (`ui/src/__tests__/nh-form-field.test.ts`: 6/6 PASS + Visual QA trên `showcase.html`).
- **Trang Showcase nghiệm thu trực quan (`ui/showcase.html`, `ui/src/showcase/`):** dựng môi trường preview độc lập (Light/Dark theme toggle, Desktop/Mobile 390px viewport switcher, không dùng CSS toàn cục của `app.css`), cấu hình multi-entry trong `ui/vite.config.ts` và hiển thị toàn bộ biến thể/trạng thái của `<nh-button>`, `<nh-badge>`, `<nh-form-field>`.

### Tests
- `python -m pytest -v`: **28/28 passed** (kiến trúc Micro-Atom, DB & security, routing engine, control plane, CLI `nhctl`, proxy/streaming, REST API/CSRF/SSE, benchmark 300.000 dòng log, và design specs).
- `cd ui && npx vitest run && npm run build`: **24/24 Vitest passed** (`app.test.ts` 2/2 + `nh-button.test.ts` 8/8 + `nh-badge.test.ts` 6/6 + `nh-form-field.test.ts` 6/6 + `showcase.test.ts` 2/2), build sản phẩm `ui/dist/` thành công (`index.html` + `showcase.html`).

## [0.1.3] - 2026-11-20

### Added
- **`docs/ATOMIC-RULES-AUDIT-2026-11-20.md`**: audit độc lập bộ quy chuẩn `docs/ATOMIC-ARCHITECTURE-RULES.md` (`0.1.0-rules`, 484 dòng) theo đề nghị §5 của chính tài liệu — ghi nhận **10 bug** (`AB-01`..`AB-10`) và **10 cải tiến** (`AI-01`..`AI-10`), kèm attribution agent và đối chiếu chéo 6 tài liệu nguồn sự thật:
  - `AB-01` (P1, kiểm chứng thực nghiệm ngày `2026-11-20`): lệnh `Select-String -Path "app\**\*.py"` trong `ATOMIC-ARCHITECTURE-RULES.md:130-133`/`:473-476` và `AGENTS.md` §3 trả về **0 file** trên Windows PowerShell 5.1 — thay bằng `Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern ...`.
  - `AB-02` (P1): số đếm "56 Micro-Atoms + 8 Facades" tại `:152`/`:401` sai so với chính cây §3.1 (thực tế **76 atoms / 9 facades**).
  - `AB-03` (P1): Decomposition Map §3.2 thiếu 4/15 file legacy (`schema_migration.py` 620d, `provider_admin_endpoints.py` 537d, `failover_policy.py` 434d, `main.py` 410d).
  - `AB-04`/`AB-05` (P1): parity lệch `SKILL.md §2` (tool ma `rename_template`/`reorder_templates`/`stage_client_changes`); hợp đồng `set-attribute` lệch 3 nơi và thiếu cờ `base_entity_revision` nên exit code 5 không thể đạt chủ động từ CLI.
  - `AB-06`/`AB-07` (P1): mã guard mẫu Mục 6 không phủ A5/A7 như tuyên bố A8; A3 kẹt transaction với `maintenance_retention_60d.py` (guard chỉ cấm `.commit()` cho tiền tố `repo_*`).
  - `AB-08`..`AB-10` (P2): lỗ hổng `daemon_control_token`/forward mutation qua loopback trong Dual-Mode; 2 file `norm_*_resp` cùng ghi hướng `<->` trùng scope; exit code `2` chồng lấn `4` + thiếu mã lỗi hệ thống.

## [0.1.2] - 2026-11-20

### Added
- **`docs/ATOMIC-ARCHITECTURE-RULES.md`** (`0.1.1-rules`) và **`AGENTS.md`**: xây dựng và hoàn thiện bộ quy chuẩn cấu trúc Micro-Atom & CLI Agent-First cho `nh-router` (đã vá toàn bộ `AB-01`..`AB-10` & `AI-01`..`AI-10` từ `docs/ATOMIC-RULES-AUDIT-2026-11-20.md`):
  - 8 quy tắc cứng (`A1`–`A8`): trần **Micro-Atom ≤ 250 dòng** (`50–180` dòng mục tiêu), **Facade ≤ 100 dòng**, **HTTP API Adapter ≤ 120 dòng**, Typed Pure Functions + Unit-of-Work (`Tx: owner | participant | none` trong header `[ATOM]`), cấm tên file chung chung (`utils.py`, `helpers.py`, `common.py`, `service.py`, `manager.py`...), cây thư mục phẳng 2 cấp + DAG một chiều, lệnh grep đã kiểm chứng PS 5.1 (`Get-ChildItem app -Recurse -Filter *.py | Select-String ...` + `nhctl map --json`), và mẫu test guard AST `tests/test_atomic_architecture.py` (phủ A1–A7, `pytest.skip` rõ lý do).
  - Số đo thật ngày `2026-11-20` tại `D:\Code\smart-ai-router\app\` (`stream_executor.py` 629d, `wallet_probe.py` 625d, `schema_migration.py` 620d, `openai_responses.py` 617d...) kèm **Decomposition Map** đầy đủ (76 Micro-Atoms + 9 Thin Facades + 6 HTTP API Adapters) và **Ma trận hướng dịch 1 chiều** cho `norm_atoms`.
  - Đặc tả **CLI Agent-First (`nhctl` / `python -m app.cli`)** là bề mặt điều khiển số 1: `--json` envelope (`schema_version: "1.0"`, `next_suggested_commands`), một nguồn schema `tool_schema_and_aliases.py` (`--mode`, `--expected-revision`), Semantic Exit Codes (`0/2/3/4/5/6/7`), Dual-Mode **Single Writer Path (SQLite)** + tín hiệu read-only `reload-snapshot` (`process_start_time`, `db_path_realpath`), 1-shot batch `nhctl draft apply`, và `nhctl schema --json`.
  - Bổ sung 6 điểm nóng cho AI Agent Reviewer và bảng đối chiếu đóng `AB-01..10`, `AI-01..10`.

### Changed
- **`docs/BACKEND-PLAN.md`** (`0.2.0-plan-rev3`): đồng bộ lộ trình 4 pha và tham chiếu đầu tài liệu theo kiến trúc Micro-Atom ≤ 250 dòng & CLI `nhctl`.
- **`skills/routing-studio-agent/SKILL.md`**: bổ sung hướng dẫn ưu tiên gọi trực tiếp qua CLI `nhctl ... --json` tại §2, đồng bộ 22 tools (`rename_template`, `reorder_templates`, `stage_client_changes`, `undo_version`) và `expected_revision?`.
- **`docs/ATOMIC-RULES-AUDIT-2026-11-20.md`**, **`SPEC.md`** (bump `0.1.2`, thêm `BA-03`), **`README.md`**: cập nhật trạng thái đã vá `AB-01..10`/`AI-01..10`, danh mục tài liệu (`AGENTS.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`) và nâng badge lên `13/13 Passing`.

### Tests
- Mở rộng `tests/test_design_spec.py` từ 11 lên **13 test** (bổ sung `test_atomic_architecture_rules_and_cli_agent_first_spec` và `test_atomic_rules_address_all_ab_and_ai_audit_items` kiểm chứng đầy đủ `A1`–`A8`, `AB-01..10`, `AI-01..10` và parity `SKILL.md`) — **13/13 PASS**.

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
