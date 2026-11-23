# nh-router

![UI Tests](https://img.shields.io/badge/UI%20Vitest-102%2F102%20PASS-047857)
![UI Components](https://img.shields.io/badge/UI%20Components-30%2F30%20APPROVED-047857)
![Backend Tests](https://img.shields.io/badge/Backend%20Tests-628%2F628%20Baseline%20%7C%20149%20Targeted%20PASS-047857)
![Micro Atoms](https://img.shields.io/badge/Micro--Atoms-87%2F87%20APPROVED-047857)

**Proxy định tuyến AI đa giao thức 4×4, Agent-First & kiểm soát chi phí minh bạch** cho các coding agents (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes...).  
Nguyên tắc cốt lõi: **Router chỉ định tuyến, biên dịch giao thức chuẩn mực và ghi log siêu dữ liệu — không quản lý hay cắt xén context hội thoại của bạn.**

---

## Điểm nổi bật của `nh-router`

- **Biên dịch giao thức 4×4 chuẩn (`protocol-bridge 1.0.0`):** Gọi vào bằng OpenAI Chat (`/v1/chat/completions`), Anthropic Messages (`/v1/messages`), OpenAI Responses (`/v1/responses`) hoặc Gemini (`v1beta`), định tuyến sang bất kỳ nhà cung cấp nào phía sau mà không mất ngữ cảnh `thinking` / chữ ký / tool calls giữa các lượt.
- **Định tuyến khai báo theo dây (Chain Routing):** Phân loại request ngay đầu vào (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`) và tra dây theo ma trận `Client × Loại request -> Template`.
- **Cổng thuộc tính AND Gate & Kịch bản lỗi 6 lớp:** Mỗi Leg (`Provider + Model`) có cổng `Allow/Block` (loại request, giới hạn context/output, khung giờ giá) và kịch bản xử lý lỗi riêng (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`: `retry` → `next_key` → `next_leg` → `stop`).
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

## Trạng thái dự án (cập nhật `2026-11-23`)

| Thành phần | Trạng thái hiện tại | Chi tiết |
|---|---|---|
| **Web UI (`ui/`)** | **Đã hoàn thiện (`ui/dist/` sẵn sàng)** | `30/30` components `APPROVED`, `34` file · `102/102` Vitest PASS, `tsc && vite build` PASS, đã vá E2E UI & tái kiểm chứng trình duyệt thực Desktop/Mobile (`2026-11-23`; giữ nguyên ranh giới `Rule B10` khi chỉ dev Backend). |
| **Backend (`v0.3.0`)** | **Hoàn tất `M0–M6` + `M7 R1–R2` + Đồng bộ `protocol-bridge @ 66f168f` + Đấu nối `client_sim` & Omni-Protocol / Chaos (`87/87` Micro-Atoms `APPROVED`)** | Đã triển khai hoàn chỉnh theo `B1–B10` (`87` Micro-Atoms `APPROVED`, tích hợp `protocol-bridge 1.0.0` `38` exports kèm 5 điểm Structured Drift Diagnostics, Opt-In Logging & `AttemptTrace.error_code`); **`628/628`** full-suite baseline (`2026-11-23`) + **`4`** tests mới, đã kiểm chứng thực tế `client_sim` **`23/23` (`252/252` checks, `151` hops)** (`L6-03` 20-turn omni-protocol RAM/SQLite WAL & `iter_live_sse_stream`) và `mock_lab` **`41/41` (`234/234` assertions)** External Live HTTP (`T3-08` 12-turn omni-protocol + `T5-01` `429→502→502→200` chaos failover), `RouterConformanceHarness` **`7/7 + RC11`**, CLI `nhctl` `22/22` parity. **M7 Rounds 3–5 để ngỏ (`DEFERRED / OPTIONAL`).** |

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
| [app/AGENTS.md](app/AGENTS.md) | **Điểm vào phiên code Backend (`"dev be tiếp"`):** bảng tiến độ **`87/87` Micro-Atoms `APPROVED`**, lệnh quét 1-hop, bẫy `RC01–RC12` & FE. |
| [docs/BACKEND-REBUILD-PLAN.md](docs/BACKEND-REBUILD-PLAN.md) | Kế hoạch tái thiết Greenfield `v0.3.0`: lộ trình 7 Pha (`L0` → `L4a_cli` → `L3` → `L4b_http`), `22` tools & 9 điểm khóa `ui/dist/`. |
| [docs/backend/ATOM-DEV-GUIDE.md](docs/backend/ATOM-DEV-GUIDE.md) | Cẩm nang kỹ thuật từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng, SDK `protocol-bridge 1.0.0` & hợp đồng HTTP/SSE. |
| [docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md](docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md) | **Báo cáo tổng kết Build M0–M6 + Audit Rounds 1–2 & Kinh nghiệm thực chiến** (kèm phạm vi Rounds 3–5 để ngỏ). |
| [skills/routing-studio-agent/SKILL.md](skills/routing-studio-agent/SKILL.md) | Skill chính thức `v1.0.0` cho AI Agent thao tác cấu hình qua `nhctl ... --json`. |
| [SPEC.md](SPEC.md) · [CHANGELOG.md](CHANGELOG.md) | Đặc tả tổng thể, Audit & Bug Fix Matrix và nhật ký thay đổi dự án. |
| [ui/AGENTS.md](ui/AGENTS.md) · [docs/design/](docs/design/UI-SPEC.md) | Tài liệu Frontend (`30/30 APPROVED`, giữ nguyên không sửa khi rebuild Backend). |

---

## Kiểm thử thực tế (`2026-11-23`)

- **Backend + Integration + E2E (Baseline `protocol-bridge @ 66f168f`, `2026-11-23`):** **`628/628` PASSED** in `366.33s` (`0` skipped: `462` `tests/atoms/`, `9` `tests/integration/`, `13` `test_design_spec.py`, `144` `tests/e2e/` Tiers 1–5).
- **Đấu nối `client_sim` & Kiểm Chứng Mở Rộng (`2026-11-23`):** thêm `test_attempt_trace_preserves_invalid_payload_error_code_on_failover` và `tests/integration/test_client_sim_external.py` (`3/3` PASS) + mở rộng `test_mock_lab_external.py` (`41/41` External Live HTTP `234/234` assertions, gồm `T3-08` `12/12` `200` SQLite & `T5-01` `chaos_1` `4` attempts `(429, 502, 502, 200)`), `client_sim` **`23/23` PASS (`252/252` checks, `151` hops)** ở RAM (`3070.235 ms`), SQLite WAL 16 threads (`7050.542 ms`, `146` logs, `0` leaks) & `L1-02` + `L6-03` live SSE `iter_live_sse_stream`; suite targeted (`test_design_spec.py` + `test_arch_guard.py` + `test_L3_*.py` + `integration/`) đạt **`149/150` PASS** (duy nhất `test_b10_ui_untouched` phản ánh dirty working tree sẵn có trong `ui/`, giữ nguyên 100% không chạm tới). `tests/e2e/` (`144`) giữ từ baseline trước đợt mở rộng.
- **Web UI (`2026-11-23`):** **`102/102` Vitest PASS** (`34` files) + `npm run build` PASS (`ui/dist/`) + tái kiểm chứng trình duyệt thực Desktop/Mobile (`mock_upstream` + `uvicorn`).

```powershell
# Kiểm tra nhanh Guard Kiến trúc B1–B10 & Đặc tả UI/Docs (< 10s, chạy từ d:\Code\nh-router)
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# Kiểm tra CLI Agent-First (87/87 atoms & 22/22 parity)
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli --json schema
C:\Python314\python.exe -m app.cli --json doctor

# Kiểm tra toàn bộ Backend + Integration + E2E (~6 phút)
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/

# Kiểm tra & build Web UI (chạy từ d:\Code\nh-router\ui)
npx vitest run
npm run build
```
