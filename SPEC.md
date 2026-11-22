# SPEC.md — Đặc tả kiến trúc NH Router

**Phiên bản:** `0.3.0-greenfield (Docs & Planning Ready)`  
**Cập nhật:** `2026-11-22`  
**Trạng thái:** Web UI (`ui/`, `ui/dist/`) đã hoàn thiện `30/30` components `APPROVED` · `96/96` Vitest PASS và giữ nguyên 100%; Backend chuyển sang tái thiết greenfield `33` Folder-per-Atom (`B1–B10`) tích hợp `protocol-bridge 1.0.0` (đã chốt plan + trọn bộ tài liệu Agent/Human, `0/33` atoms, chưa chạy Pha 0).

---

## 1. Tổng quan hệ thống

`nh-router` là router proxy thế hệ mới cho các coding agent (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes…), hoạt động theo nguyên tắc lõi: **chỉ định tuyến, biên dịch giao thức chuẩn mực và ghi log siêu dữ liệu — không quản lý hay cắt xén context**.

| Thành phần | Trạng thái (`2026-11-22`) | Stack & Thiết kế đã chốt | Nguồn sự thật chi tiết |
|---|---|---|---|
| **Frontend (`ui/`)** | **HOÀN THIỆN — CẤM SỬA** (`30/30 APPROVED`, `ui/dist/` đã build) | TypeScript + Lit 3 (Light DOM bắt buộc) + Vite 6 + `tokens.css` / `animation.css` thuần | `ui/AGENTS.md`, `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `COMPONENTS.md`, `COMPONENT-DEV-GUIDE.md` |
| **Backend (`app/`)** | **CHUẨN BỊ PHA 0** (`0/33` Folder-per-Atom) | Python `>= 3.11` + FastAPI + SQLite WAL (`16` bảng) theo kiến trúc **33 Folder-per-Atom (`B1–B10`)**; xóa sạch code mock `0.2.0` cũ và dựng mới tích hợp **`protocol-bridge 1.0.0`** (`RC01–RC12`, 4×4 `openai ↔ anthropic ↔ openai_responses ↔ gemini_v1beta`) | `app/AGENTS.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/backend/ATOM-DEV-GUIDE.md` |
| **Bề mặt Agent (Chính)** | Hợp đồng sẵn sàng (xây ở Pha 4A) | **CLI Agent-First (`nhctl ... --json`)** phủ `22/22` tool `SKILL.md` + quản trị catalog/client/logs + Semantic Exit Codes (`0/2/3/4/5/6/7`) + Dual-Mode reload | `AGENTS.md`, `skills/routing-studio-agent/SKILL.md`, `docs/guides/CLI-GUIDE.md` |
| **Kiểm thử** | `test_design_spec.py` & `96/96` Vitest PASS; Backend E2E chờ Pha 0–6 | `tests/test_design_spec.py` (UI/Docs guard) · `tests/atoms/` (`test_arch_guard.py` + `33` atom tests) · `RouterConformanceHarness` (`7/7`) · `mock_lab` (`39/39` External + `44/44` Internal) | `tests/test_design_spec.py`, `docs/BACKEND-REBUILD-PLAN.md §5` |

---

## 2. Mô hình miền & Luồng xử lý

1. **Phân loại & Biên dịch đầu vào (`L2` + `L3_protocol_bridge`):**
   - Phân loại theo request vào `TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`.
   - Ánh xạ HTTP route (`/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{m}:generateContent|streamGenerateContent`) sang `src_proto` chuẩn `protocol-bridge`, xác định `session_id` bất biến (`RC01`: header / payload hint / `compute_prefix_fingerprint`).
2. **Template & Ma trận gán `(client, loại)`:**
   - `1 template` = `1 danh sách leg có thứ tự`. Mỗi client có `4` ô (`TEXT_TOOL` bắt buộc; `VISION`/`IMAGE`/`VIDEO` tùy chọn).
3. **Leg, Cổng thuộc tính (AND Gate) & Năng lực Giao thức (`ProtocolCapabilities`):**
   - `legs.capabilities_json` quản lý cổng Allow/Block của Studio (`TEXT/TOOL/VISION/IMAGE/VIDEO`, `max_context`, `max_output`, `time_windows`).
   - `protocol_capabilities_json` trên `providers` và `legs` giữ nguyên cấu hình N-tầng cho `protocol_bridge.resolve_capabilities()` (với Protocol-Scoped Reset `13` khóa khi đổi `origin_protocol`), tách biệt hoàn toàn để không xung đột schema.
4. **Kịch bản xử lý lỗi 6 lớp & Phục hồi `RC11`:**
   - Gặp upstream `400` tương thích tiền tố/chữ ký → thử phục hồi `1` lần qua `build_recovery_request()` (`RC11`) trước khi kích hoạt error script (`5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`: `retry(n)` → `next_key` → `next_leg` → `stop`).
5. **Dual-Surface Safe Mutation:**
   - CLI `nhctl` (Pha 4A) và Web UI (`ui/dist/`, Pha 5) cùng đi qua `draft → validate → simulate → diff → commit` / `undo_version` và phát SSE **`routing_committed`** tới UI.

---

## 3. Danh mục tài liệu trong dự án

### 3.1. Tài liệu AI Agent & Kiến trúc
| Tài liệu | Vai trò |
|---|---|
| `AGENTS.md` | Quy chuẩn tổng hợp tự động nạp cho mọi AI Agent (`B1–B10`, đối chiếu tiến hóa từ `A1–A8`, định tuyến nhanh) |
| `app/AGENTS.md` | Điểm vào phiên làm việc Backend (`"dev be tiếp"`), bảng tiến độ `33` atoms, lệnh copy-paste & bẫy `RC01–RC12`/FE |
| `docs/BACKEND-REBUILD-PLAN.md` | Kế hoạch tái thiết Greenfield `v0.3.0`: `33` atoms, lộ trình 7 Pha, 22 tools, khóa cứng 9 điểm FE `ui/dist/` |
| `docs/backend/ATOM-DEV-GUIDE.md` | Cẩm nang code từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng, tích hợp `protocol-bridge 1.0.0`, hợp đồng HTTP/SSE |
| `skills/routing-studio-agent/SKILL.md` | Skill chuẩn `v1.0.0`: mô hình miền, `22` tools + quản trị `nhctl ... --json`, quy trình 9 bước, hàng rào an toàn |
| `ui/AGENTS.md` | Điểm vào phiên UI (`"dev ui tiếp"`) — hiện UI đã hoàn chỉnh `30/30 APPROVED` (cấm sửa trong quá trình rebuild BE) |
| `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `COMPONENTS.md`, `COMPONENT-DEV-GUIDE.md`, `tokens.css`, `animation.css`, `mockups/INDEX.md` | Bộ đặc tả thiết kế & kiểm thử giao diện Light/Dark WCAG AA |
| `docs/BACKEND-PLAN.md`, `BACKEND-SPEC.md`, `ATOMIC-ARCHITECTURE-RULES.md`, `BACKEND-AUDIT-2026-11-20.md` | **[LEGACY `0.2.0` / SUPERSEDED]** Tài liệu Backend cũ — giữ tham khảo DDL gốc & bảo toàn `tests/test_design_spec.py` |

### 3.2. Tài liệu Người dùng & Vận hành (Human Docs)
| Tài liệu | Vai trò |
|---|---|
| `README.md` | Giới thiệu tổng quan `nh-router`, sơ đồ hoạt động, Quickstart và mục lục 2 nhóm (Human / Agent) |
| `docs/guides/USER-GUIDE.md` | Hướng dẫn cài đặt, đấu nối Claude Code / Cursor / Cline / Codex / Gemini CLI và dùng 5 màn hình Web UI + `⌘K` |
| `docs/guides/CLI-GUIDE.md` | Sổ tay sử dụng CLI `nhctl` theo tình huống thực tế, `--json` & Exit Codes `0/2/3/4/5/6/7` |
| `docs/guides/OPERATIONS.md` | Biến môi trường, khóa AEAD `NH_ROUTER_SECRET_KEY`, bảo mật SSRF, backup SQLite WAL, đối soát chi phí VND & troubleshooting |

---

## 4. Audit & Bug Fix Matrix

| Mã | Nguồn phát hiện | Vấn đề | Giải pháp / Trạng thái |
|---|---|---|---|
| `BA-01`..`BA-04` | Audits & QA `2026-11-20..22` | Lịch sử thiết kế control plane 16 bảng, `draft → validate → simulate → commit`, `key_reveal_logs`, AEAD đa tiến trình | Kế thừa nguyên vẹn bài học schema & bảo mật vào `v0.3.0-greenfield` |
| `UA-C1`..`UA-C4`, `UA-M1`..`UA-M6`, `UA-E2E-1..2` | Audit `modern-web-guidance` & Chromium QA (`2026-11-22`) | WCAG AA contrast Light/Dark, `dialog:modal`, 37 CSS tokens, SVG `svg\`...\``, tràn mobile `.sr-only`, hợp đồng FE (`routing_committed`, `models: list[str]`, `path_summary` `" -> "`) | **ĐÃ VÁ XONG TRONG `ui/`**; khóa cứng 9 điểm tương thích FE vào `BACKEND-REBUILD-PLAN.md` §3.2 để Backend mới khớp 100% |
| `GR-01` (`RC01`) | Thiết kế tích hợp `protocol-bridge` (`2026-11-22`) | Code cũ băm `endpoint` trong `compute_session_fingerprint` → gãy session khi failover đổi protocol | Cấm băm endpoint; dùng `protocol_bridge.compute_prefix_fingerprint(client_id, original_payload)` ở `L3/inbound_adapter` |
| `GR-02` (`RC12`) | Kiểm toán billing `CanonicalUsage` (`2026-11-22`) | Cộng `cached_tokens` chồng lên `input_tokens` (vốn đã inclusive) làm sai `total_tokens` | Bắt buộc `total_tokens = input_tokens + output_tokens`; tách `uncached_input = max(0, input_tokens - (cached_tokens or 0) - cache_write_tokens)` ở `L2/billing_and_cost` |
| `GR-03` | Rà soát `schema_ddl` vs `ui/dist/` (`2026-11-22`) | Dùng chung cột `capabilities_json` giữa Routing Gate UI (`TEXT/TOOL/VISION`) và `ProtocolCapabilities` gây `unknown_capability_key` khi `strict_config=True` | Tách cột **`protocol_capabilities_json`** riêng trên `providers` & `legs`; khóa `providers.protocol` CHECK mở rộng (`openai`, `anthropic`, `openai_responses`, `gemini`, `gemini_v1beta`, `other`) |
