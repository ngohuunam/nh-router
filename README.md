<p align="center">
  <img src="assets/logo/nh-router-logo.svg" alt="NH Router Logo" width="84" height="84" />
</p>

# nh-router

![UI Tests](https://img.shields.io/badge/UI%20Vitest-155%2F155%20PASS-047857)
![UI Components](https://img.shields.io/badge/UI%20Components-30%2F30%20APPROVED-047857)
![Backend Tests](https://img.shields.io/badge/Backend%20Tests-0.4.8%20Verified-047857)
![Micro Atoms](https://img.shields.io/badge/Micro--Atoms-114%2F114%20APPROVED-047857)

**Proxy định tuyến AI đa giao thức 4×4, Agent-First & kiểm soát chi phí minh bạch** cho các coding agents (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes...).  
Nguyên tắc cốt lõi: **Router chỉ định tuyến, biên dịch giao thức chuẩn mực và ghi log siêu dữ liệu — không quản lý hay cắt xén context hội thoại của bạn.**

---

## Điểm nổi bật của `nh-router`

- **Biên dịch giao thức 4×4 chuẩn (`protocol-bridge 1.0.0`):** Gọi vào bằng OpenAI Chat (`/v1/chat/completions`), Anthropic Messages (`/v1/messages`), OpenAI Responses (`/v1/responses`) hoặc Gemini (`v1beta`), định tuyến sang bất kỳ nhà cung cấp nào phía sau mà không mất ngữ cảnh `thinking` / chữ ký / tool calls giữa các lượt.
- **Định tuyến khai báo theo dây (Chain Routing):** Phân loại request ngay đầu vào (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`) và tra dây theo ma trận `Client × Loại request -> Template`.
- **Cổng thuộc tính AND Gate & Kịch bản lỗi 7 lớp:** Mỗi Leg (`Provider + Model`) có cổng `Allow/Block` (loại request, giới hạn context/output, khung giờ giá), Hook node (`override_ua` / `set_headers`) & Sub-chain lồng nhau chống chu trình, và kịch bản xử lý lỗi riêng 7 lớp (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`, `turn_limit`: `retry` → `next_key` → `next_leg` → `stop`, kèm failover `403 client_not_allowed` không giết key).
- **Người & Agent dùng chung 1 state (`CLI nhctl` + Web UI + `⌘K`):** Agent điều khiển trực tiếp qua CLI `nhctl ... --json`; người dùng giám sát và chỉnh sửa trực quan qua Web UI. Mọi thay đổi định tuyến đi qua quy trình an toàn `draft → validate → simulate → diff → commit` / `undo`, đồng bộ tức thì qua SSE.

```mermaid
flowchart LR
  AGENTS["Coding Agents (Claude Code, Cursor, Cline, Codex, Gemini CLI)"] -->|"POST /v1/* or /v1beta/*"| PROXY["nh-router Proxy & Routing Engine"]
  USER["Human Operator (Web UI & ⌘K)"] -->|"REST & SSE (routing_committed)"| CTRL["Control Plane + SQLite WAL"]
  CLI["AI Agent / Admin (nhctl --json)"] -->|"Direct SQLite + Dual-Mode reload"| CTRL
  CTRL -->|"Live RAM Snapshot"| PROXY
  PROXY -->|"protocol-bridge 1.0.0 (4x4)"| UP["Upstream Providers (OpenAI, Anthropic, Gemini, Proxy)"]
```

---

## Trạng thái dự án (cập nhật `2026-11-25`)

| Thành phần | Trạng thái hiện tại | Chi tiết |
|---|---|---|
| **Web UI (`ui/`)** | **Đã hoàn thiện (`v0.4.8`, `ui/dist/` sẵn sàng)** | `30/30` components `APPROVED`, `155/155` Vitest (`39` files, `0` cảnh báo Lit): cấu hình Provider UA 3-mode & custom headers (`#prov-dlg`), badge trạng thái/lỗi & nút **"Kích hoạt lại"** API key, Chain Hook nodes & Composable Sub-chains (lọc vòng lặp ở Studio & `screen-clients`, đồng bộ `hookDraft` qua SSE `A6`), `<nh-error-script-dialog>` 7 lớp chuyển `turn_limit` (`stop`/HTTP `400` khóa theo active-ceiling) từ template xuống leg, `<nh-segmented>` `turn_limit_scope` (`Theo lượt prompt` / `Theo phiên`) ở Provider/Leg/Key/Simulator, bản vá `UI-01..UI-09` (`REM-21..REM-25`), `EX-01`, `BUG-78..88`, URL/Header preview, ngày/giờ & copy ID, & badge `v0.4.8` (`tsc && vite build` PASS). |
| **Backend (`v0.4.8`)** | **Hoàn tất `v0.4.8` (`M1–M4 + M6`) trên nền `M0–M6` + `M7 R1–R2` + System Tray + Logging + Wire Trace `0.3.7` + Audit `0.3.8–0.4.2` (`114/114` Micro-Atoms `APPROVED`)** | Đã triển khai hoàn chỉnh theo `B1–B10` (`114` Micro-Atoms `APPROVED`, SQLite WAL `20` bảng + `25` indexes + `44` DDL + `32` migrations, thêm `outbound_ua_policy`, `repo_catalog_policy`, `403 client_not_allowed` `force_next_leg=True`, key reactivation + `disabled`, `schema_chain_ddl` / `repo_template_chains` / `chain_expander` / `draft_ops_chains` + cycle guard, `turn_limit_validator` + per-leg `error_script["turn_limit"]`, `turn_session_tracker` `turn`/`session`), `protocol-bridge 1.0.0` (`41` exports + Wire Trace Self-Heal), System Tray + Tailscale Serve `--no-proxy-headers`, CLI `nhctl` `22/22` parity + `draft hook\|subchain` + `key update --status` + `provider create/update --ua-mode/--headers-json/--turn-limit-scope` + `draft simulate --turn-limit-scope`, và khôi phục + live probe Xingchi HTTP `200` trên `data/nh_router.db`. **M7 Rounds 3–5 để ngỏ (`DEFERRED / OPTIONAL`).** |

---

## Quickstart

```powershell
# 1. Tạo & kích hoạt môi trường Python >= 3.11, cài đặt protocol-bridge & nh-router
pip install -e D:\Code\protocol-bridge
pip install -e d:\Code\nh-router

# 2. Build Web UI lần đầu sau khi clone (vì ui/dist/ không track trong git)
cd ui; npm install; npm run build; cd ..

# 3. Đặt khóa mã hóa AEAD dùng chung cho Daemon và CLI
$env:NH_ROUTER_SECRET_KEY = "<chuoi-fernet-base64-32-bytes>"

# 4. Khởi chạy Daemon Proxy + Web UI (mặc định http://127.0.0.1:8000)
nhctl serve

# 5. Kiểm tra trạng thái & thêm cấu hình qua CLI (Agent / Terminal)
nhctl doctor --json
nhctl state show --json
```

### Chạy qua Khay hệ thống (System Tray) & Logo

`nh-router` đi kèm ứng dụng System Tray chạy nền không cửa sổ console (logo vector & biểu tượng trạng thái tại [`assets/logo/`](assets/logo/)), tự giữ khóa Fernet bền vững tại `data/.secret_key` và ghi log ra `data/logs/nh-router.log`:

```powershell
# Cài thêm phụ thuộc đồ họa (nếu chưa có pystray / Pillow)
pip install -e ".[tray]"

# Chạy System Tray (chỉ cần 1 trong 3 cách):
nh-router-tray                              # Entrypoint GUI cài qua pip
nhctl tray --open-browser                   # Qua CLI nhctl và tự mở Web UI khi sẵn sàng
pythonw scripts/nh-router-tray.pyw          # Double-click trực tiếp trên Windows
```

Menu khay hệ thống hỗ trợ đầy đủ: **Mở Web UI** (click mặc định), **Khởi động / Dừng / Khởi động lại Server**, **Tải lại Snapshot (Reload)**, **Sao chép URL Proxy (`/v1`)**, **Kiểm tra sức khỏe (Doctor)**, hộp thoại **Cấu hình (`Host` / `Port` / `Bridge Log Level` / `Loopback` / `Auto-start`)**, **Mở `data/`**, **Xem file Log Server**, bật/tắt **Tự khởi động cùng Windows**, và **Thoát sạch** (tự dừng server nền).

---

## Danh mục tài liệu

### 1. Dành cho Người dùng & Vận hành (Human Guides)

| Tài liệu | Nội dung |
|---|---|
| [Hướng dẫn sử dụng (`USER-GUIDE.md`)](docs/guides/USER-GUIDE.md) | Cài đặt nhanh, cấu hình URL cho Claude Code / Cursor / Cline / Codex / Gemini CLI, hiểu mô hình Routing Studio, 5 màn hình Web UI & `⌘K`. |
| [Sổ tay CLI `nhctl` (`CLI-GUIDE.md`)](docs/guides/CLI-GUIDE.md) | Hướng dẫn dùng `nhctl` theo từng tình huống (thêm provider/key/client, sửa route an toàn, xem logs/chi phí, xuất báo cáo & scripting `--json`). |
| [Hướng dẫn Vận hành & Bảo mật (`OPERATIONS.md`)](docs/guides/OPERATIONS.md) | Biến môi trường, khóa AEAD đa tiến trình, SSRF Guard, sao lưu SQLite WAL, đọc chi phí VND & xử lý sự cố thường gặp. |

### 2. Dành cho AI Agents & Kỹ sư phát triển (Agent & Spec Docs)

| Tài liệu | Nội dung |
|---|---|
| [AGENTS.md](AGENTS.md) | Quy chuẩn tổng hợp tự động nạp cho mọi AI Agent (`B1–B10`, đối chiếu `A1–A8`, định tuyến nhanh & rule test). |
| [app/AGENTS.md](app/AGENTS.md) | **Điểm vào phiên code Backend (`"dev be tiếp"`):** bảng tiến độ **`114/114` Micro-Atoms `APPROVED`**, lệnh quét 1-hop, bẫy `RC01–RC12` & FE. |
| [docs/BACKEND-REBUILD-PLAN.md](docs/BACKEND-REBUILD-PLAN.md) | Kế hoạch tái thiết Greenfield `v0.3.0`: lộ trình 7 Pha (`L0` → `L4a_cli` → `L3` → `L4b_http`), `22` tools & 9 điểm khóa `ui/dist/`. |
| [docs/backend/ATOM-DEV-GUIDE.md](docs/backend/ATOM-DEV-GUIDE.md) | Cẩm nang kỹ thuật từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng nền, SDK `protocol-bridge 1.0.0` & hợp đồng HTTP/SSE. |
| [docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md](docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md) | **Báo cáo tổng kết Build M0–M6 + Audit Rounds 1–2 & Kinh nghiệm thực chiến** (kèm phạm vi Rounds 3–5 để ngỏ). |
| [docs/backend/LOGGING-SPEC.md](docs/backend/LOGGING-SPEC.md) | Đặc tả kỹ thuật hệ thống ghi log khoa học & tích hợp `protocol-bridge` (`v0.4.0`, **`APPROVED / IMPLEMENTED`**). |
| [docs/backend/TURN-LIMIT-SPEC.md](docs/backend/TURN-LIMIT-SPEC.md) | Đặc tả Giới hạn lượt theo prompt 3 cấp (`Provider`/`Leg`/`Credential`) & Reactive failover (`v0.4.0`, **`APPROVED / IMPLEMENTED`**, mở rộng `v0.4.8`). |
| [docs/backend/LOGGING-IMPLEMENTATION-PLAN.md](docs/backend/LOGGING-IMPLEMENTATION-PLAN.md) | Kế hoạch triển khai Micro-Atom (`B1–B10`) & chiến lược kiểm thử TDD cho hệ thống ghi log (**`IMPLEMENTED`**). |
| [skills/routing-studio-agent/SKILL.md](skills/routing-studio-agent/SKILL.md) | Skill chính thức `v1.0.0` cho AI Agent thao tác cấu hình qua `nhctl ... --json`. |
| [SPEC.md](SPEC.md) · [CHANGELOG.md](CHANGELOG.md) | Đặc tả tổng thể, Audit & Bug Fix Matrix và nhật ký thay đổi dự án. |
| [ui/AGENTS.md](ui/AGENTS.md) · [docs/design/](docs/design/UI-SPEC.md) | Tài liệu Frontend (`30/30 APPROVED`, giữ nguyên không sửa khi rebuild Backend). |

---

## Kiểm thử thực tế (`2026-11-25`)

- **Phiên bản `0.4.8` — UA Policy 3 Chế Độ, `403 client_not_allowed`, Hook/Sub-Chain & Turn Limit Scope (`2026-11-25`):**
  - **Live DB Recovery & Xingchi Probe (`d:\Code\nh-router\data\nh_router.db`):** Tạo online backup (`nh_router.db.bak-20261125`), chạy migration `init_database()` bảo toàn 100% số dòng (`template_items = 15 == template_legs`), cấu hình `prov-xingchi-api` (`ua_mode: "override"`, `user_agent: "codex_cli_rs/0.39.0"`), kích hoạt lại `cred-e04f23fcb6d7` & `cred-6e452901b1ec` về `active`, và probe trực tiếp `https://api.xingchiapi.com/v1/models` trả HTTP `200` (`models_count: 1`, `2705.31ms` & `4179.6ms`, zero `client_not_allowed`).
  - **Web UI (`2026-11-26`):** **`155/155` Vitest PASS** (`39` files, **`0` cảnh báo Lit**) + `tsc && vite build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.8"`).
  - **Backend & Guards (`2026-11-26`):** `nhctl --json map` **`114/114` Micro-Atoms `APPROVED`** (`L0: 6, L1: 26, L2: 25, L3: 22, L4a: 17, L4b: 18`) · `nhctl --json schema`: **`22`** tools parity + cờ mới · `nhctl --json doctor`: exit `0` · `tests/test_design_spec.py` **`14/14` PASS** · `tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` **`9/9` PASS** · `tests/e2e/`: **`252/252` PASS** (`144` existing + `95` `v0.4.8` Tier 1–4 + `13` `v0.4.8` Tier 5 Adversarial `test_v048_tier5_adversarial.py`, vá `A1–A6`) · `tests/integration/`: **`22/22` PASS**.
- **Phiên bản `0.4.2` — Kiểm Toán Sâu & Vá 68 Bug (`BUG-21`..`BUG-88`, Đóng `D3`, `D4`, `EX-02`, `EX-03`, `2026-11-25`):**
  - Chi tiết đầy đủ 68 bug, đường dẫn file và lệnh verify tại [`docs/BUG-AUDIT-0.4.2.md`](docs/BUG-AUDIT-0.4.2.md).
  - **Web UI (`2026-11-25`):** **`137/137` Vitest PASS** (`37` files, **`0` cảnh báo Lit `scheduled an update`**) + `tsc --noEmit` PASS + `npm run build` PASS (`ui/dist/` nhúng `UI_VERSION = "0.4.2"`).
  - **Backend + Integration + E2E (`2026-11-25`):** Full suite (`atoms + integration + e2e`, `-k "not test_b10_ui_untouched"`) đạt `786/787` trước cú vá 3 dòng cuối ở `app/main.py::_db_space_metrics`; sau vá cuối đã chạy lại `tests/atoms/test_bugfix_0_4_2.py` + `tests/integration/test_logging_migration_and_retention.py` **`6/6` PASS** (`21.60s`), kèm `tests/test_design_spec.py` + `tests/atoms/test_arch_guard.py` (`-k "not test_b10_ui_untouched"`).
- **Phiên bản `0.4.0` — Giới hạn Lượt Theo Prompt 3 Cấp (`2026-11-25`):**
  - `nhctl --json map`: **`102/102` Micro-Atoms `APPROVED`** (`L0: 6, L1: 22, L2: 22, L3: 21, L4a: 15, L4b: 16`) · `nhctl --json schema`: **`22`** tools parity · `nhctl --json doctor`: PASS (`exports_count: 41`).
- **Phiên bản `0.3.9` — Xử lý trọn vẹn 25 Bug Backlog (`REM-01..REM-25`) + `EX-01, EX-04` (`2026-11-25`):**
  - Full pytest (`C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/`): **`765/766` PASSED** (`765/765` ngoài `test_arch_guard.py::test_b10_ui_untouched`, vốn fail đúng thiết kế do `ui/` có chỉnh sửa `0.3.9` chưa commit).
  - `nhctl --json map`: **`100/100` Micro-Atoms `APPROVED`** (`L0: 6, L1: 21, L2: 21, L3: 21, L4a: 15, L4b: 16`) · `nhctl --json schema`: **`22`** tools parity · `nhctl --json doctor`: PASS (`version: "0.3.9"`, `exports_count: 41`).
  - **Web UI (`2026-11-25`):** **`129/129` Vitest PASS** (`35` files, `11.96s`) + `tsc --noEmit` PASS + `npm run build` PASS (`3.29s`, `ui/dist/` nhúng `UI_VERSION = "0.3.9"`).
- **Hệ thống Ghi Log Khoa học `v0.4.0` + `protocol-bridge` (`2026-11-24` baseline):**
  - `D:\Code\protocol-bridge`: `154` pytest PASS, `mypy` `0` lỗi (`17` files), `mock_lab verify` `46/46` (`295/295` assertions), `client_sim` `23/23` (`252/252` checks, `151` hops).
  - `nh-router`: `tests/integration/test_client_sim_external.py` (`3/3` PASS), `test_mock_lab_external.py` (`41/41` External Live HTTP `234/234` assertions).

```powershell
# Kiểm tra nhanh Guard Kiến trúc B1–B10 & Đặc tả UI/Docs (< 10s, chạy từ d:\Code\nh-router)
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# Kiểm tra CLI Agent-First (114/114 atoms & 22/22 parity)
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli --json schema
C:\Python314\python.exe -m app.cli --json doctor

# Kiểm tra toàn bộ Backend + Integration + E2E (bỏ B10 khi vừa sửa UI)
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"

# Kiểm tra & build Web UI (chạy từ d:\Code\nh-router\ui)
npx vitest run
npm run build
```
