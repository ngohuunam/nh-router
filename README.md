# nh-router

![UI Tests](https://img.shields.io/badge/UI%20Vitest-96%2F96%20PASS-047857)
![UI Components](https://img.shields.io/badge/UI%20Components-30%2F30%20APPROVED-047857)
![Backend Tests](https://img.shields.io/badge/Backend%20%26%20E2E-618%2F618%20PASS-047857)
![Micro Atoms](https://img.shields.io/badge/Micro--Atoms-86%2F86%20APPROVED-047857)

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
| **Web UI (`ui/`)** | **Đã hoàn thiện (`ui/dist/` sẵn sàng)** | `30/30` components `APPROVED`, `33` file · `96/96` Vitest PASS, `tsc && vite build` PASS (kiểm chứng `2026-11-22`, giữ nguyên 100% theo `Rule B10`). |
| **Backend (`v0.3.0`)** | **Hoàn tất `M0–M6` + `M7 R1–R2` (`86/86` Micro-Atoms `APPROVED`)** | Đã triển khai hoàn chỉnh từ `33` folder gốc và tách sạch zero-`;` thành `86` Micro-Atoms theo `B1–B10`; **`618/618`** Backend + Integration + E2E PASS (`2026-11-23`), `mock_lab` `39/39` External PASS, `RouterConformanceHarness` `7/7 + RC11` PASS, CLI `nhctl` `22/22` parity. **M7 Rounds 3–5 để ngỏ (`DEFERRED / OPTIONAL`).** |

---

## Quickstart

```powershell
# 1. Tạo & kích hoạt môi trường Python >= 3.11, cài đặt protocol-bridge & nh-router
pip install -e D:\Code\protocol-bridge
pip install -e d:\Code\nh-router

# 2. Đặt khóa mã hóa AEAD dùng chung cho Daemon và CLI
$env:NH_ROUTER_SECRET_KEY = "<chuoi-fernet-base64-32-bytes>"

# 3. Khởi chạy Daemon Proxy + Web UI (mặc định http://127.0.0.1:8000)
nhctl serve

# 4. Kiểm tra trạng thái & thêm cấu hình qua CLI (Agent / Terminal)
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
| [app/AGENTS.md](app/AGENTS.md) | **Điểm vào phiên code Backend (`"dev be tiếp"`):** bảng tiến độ `86/86` Micro-Atoms `APPROVED`, lệnh quét 1-hop, bẫy `RC01–RC12` & FE. |
| [docs/BACKEND-REBUILD-PLAN.md](docs/BACKEND-REBUILD-PLAN.md) | Kế hoạch tái thiết Greenfield `v0.3.0`: lộ trình 7 Pha (`L0` → `L4a_cli` → `L3` → `L4b_http`), `22` tools & 9 điểm khóa `ui/dist/`. |
| [docs/backend/ATOM-DEV-GUIDE.md](docs/backend/ATOM-DEV-GUIDE.md) | Cẩm nang kỹ thuật từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng, SDK `protocol-bridge 1.0.0` & hợp đồng HTTP/SSE. |
| [docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md](docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md) | **Báo cáo tổng kết Build M0–M6 + Audit Rounds 1–2 & Kinh nghiệm thực chiến** (kèm phạm vi Rounds 3–5 để ngỏ). |
| [skills/routing-studio-agent/SKILL.md](skills/routing-studio-agent/SKILL.md) | Skill chính thức `v1.0.0` cho AI Agent thao tác cấu hình qua `nhctl ... --json`. |
| [SPEC.md](SPEC.md) · [CHANGELOG.md](CHANGELOG.md) | Đặc tả tổng thể, Audit & Bug Fix Matrix và nhật ký thay đổi dự án. |
| [ui/AGENTS.md](ui/AGENTS.md) · [docs/design/](docs/design/UI-SPEC.md) | Tài liệu Frontend (`30/30 APPROVED`, giữ nguyên không sửa khi rebuild Backend). |

---

## Kiểm thử thực tế (`2026-11-23`)

- **Backend + Integration + E2E (Round 2 Gate PASS, `2026-11-23`):** **`618/618` PASSED** in `690.41s` (`0` skipped: `453` `tests/atoms/`, `8` `tests/integration/` gồm `mock_lab` `39/39` External & `RouterConformanceHarness` `7/7+RC11`, `13` `test_design_spec.py`, `144` `tests/e2e/` Tiers 1–5) + `108/108` empirical probes PASS + Forensic Auditor `CLEAN` (`86/86` atoms, `0` mismatches).
- **Web UI (`2026-11-22`, giữ nguyên 100%):** **`96/96` Vitest PASS** (`33` files) + `npm run build` PASS (`ui/dist/`).

```powershell
# Kiểm tra nhanh Guard Kiến trúc B1–B10 & Đặc tả UI/Docs (< 10s, chạy từ d:\Code\nh-router)
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# Kiểm tra CLI Agent-First (86/86 atoms & 22/22 parity)
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli --json schema

# Kiểm tra toàn bộ Backend + Integration + E2E (~11.5 phút)
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/

# Kiểm tra & build Web UI (chạy từ d:\Code\nh-router\ui)
npx vitest run
npm run build
```
