# SPEC.md — Đặc tả kiến trúc NH Router

**Phiên bản:** `0.3.0` (`v0.3.0-greenfield`)  
**Cập nhật:** `2026-11-24`  
**Trạng thái:** Web UI (`ui/`, `ui/dist/`) đã hoàn thiện `30/30` components `APPROVED` · `102/102` Vitest PASS (`34` files, `npm run build` PASS & tái kiểm chứng trình duyệt thực `2026-11-23` sau khi vá E2E UI); Backend `0.3.0-greenfield` đã hoàn tất **Pha 0–6 (`M0–M6`)** + **M7 Quality Rounds 1–2** + **Đồng bộ `protocol-bridge 1.0.0` (`@ 66f168f`, `38` exports)** + **Đấu nối `client_sim` & System Tray + Logo** + **Hệ thống Ghi Log Khoa học `v0.4.0` (`2026-11-24`)**: **`99/99` Micro-Atoms `APPROVED`** (`6` tầng DAG `B1–B10`), **`677/679` Full Suite (sau edit `app/` cuối, `812.35s`) + `81/81` Re-Verify (sau Option A ở `test_tier2` & timeout `test_L4a_cli_tray_daemon`, `185.32s`) PASS** (gồm `10/10` `test_arch_guard.py` + `13/13` `test_design_spec.py` + `tests/integration/test_logging_{concurrency_e2e,migration_and_retention}.py` PASS), **`23/23` `client_sim` (`252/252` checks, `151` hops)** & **`41/41` External Live HTTP `mock_lab` (`234/234` assertions)** baseline trước đợt logging (đã chạy lại `test_mock_lab_external.py` xác nhận PASS cùng concurrency logging), `RouterConformanceHarness` **`7/7 + RC11`**, `nhctl` `22/22` CLI parity + `logs trace|diagnostics|system` + `nhctl tray`. **M7 Rounds 3–5 đang ở trạng thái `DEFERRED / OPTIONAL`**.

---

## 1. Tổng quan hệ thống

`nh-router` là router proxy thế hệ mới cho các coding agent (Claude Code, Cursor, Cline, Roo Code, Codex, Gemini CLI, Hermes…), hoạt động theo nguyên tắc lõi: **chỉ định tuyến, biên dịch giao thức chuẩn mực và ghi log siêu dữ liệu — không quản lý hay cắt xén context**.

| Thành phần | Trạng thái (`2026-11-24`) | Stack & Thiết kế hiện hành | Nguồn sự thật chi tiết |
|---|---|---|---|
| **Frontend (`ui/`)** | **HOÀN THIỆN** (`30/30 APPROVED`, `ui/dist/` đã build, `102/102` Vitest PASS — giữ nguyên khi chỉ dev Backend theo `Rule B10`) | TypeScript + Lit 3 (Light DOM bắt buộc) + Vite 6 + `tokens.css` / `animation.css` thuần | `ui/AGENTS.md`, `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `COMPONENTS.md`, `COMPONENT-DEV-GUIDE.md` |
| **Backend (`app/`)** | **HOÀN TẤT `M0–M6` + `M7 R1–R2` + Sync `protocol-bridge @ 66f168f` + System Tray + Logging `v0.4.0`** (`99/99` Micro-Atoms `APPROVED`; `M7 R3–R5` Deferred/Optional) | Python `>= 3.11` + FastAPI + SQLite WAL (`19` bảng + `23` indexes + `schema_migrations`, migration `0001_logging_v040`) theo kiến trúc **99 zero-`;` Micro-Atoms (`B1–B10` siết chặt)** across `6` lớp DAG (`L0: 6`, `L1: 21`, `L2: 21`, `L3: 20`, `L4a: 15`, `L4b: 16`) + `app/main.py` + `app/cli/tray.py` + **`protocol-bridge 1.0.0`** (`@ 66f168f`, `38` exports, `RC01–RC12`, 4×4, Structured Drift Diagnostics + `diagnostic_events`/`system_events` + `AsyncSqliteLogWriter`, `AttemptTrace.error_code`) | `app/AGENTS.md`, `docs/BACKEND-REBUILD-PLAN.md`, `docs/backend/ATOM-DEV-GUIDE.md`, `docs/backend/LOGGING-SPEC.md`, `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` |
| **Bề mặt Agent (Chính)** | **HOÀN TẤT (`22/22` parity)** | **CLI Agent-First (`nhctl ... --json`)** phủ `22/22` tool `SKILL.md` + quản trị catalog/client/logs (`logs trace\|diagnostics\|system`) + Semantic Exit Codes (`0/2/3/4/5/6/7`) + Dual-Mode reload (`data/daemon.json`) | `AGENTS.md`, `skills/routing-studio-agent/SKILL.md`, `docs/guides/CLI-GUIDE.md` |
| **Kiểm thử** | **`677/679` Full Suite + `81/81` Re-Verify PASS (`2026-11-24`)** · **`102/102` UI Vitest PASS (`2026-11-23`)** | `tests/atoms/` (`508`) · `tests/integration/` (`14`, gồm `test_logging_concurrency_e2e.py`, `test_logging_migration_and_retention.py`, `test_client_sim_external.py`, `test_mock_lab_external.py`) · `tests/test_design_spec.py` (`13`) · `tests/e2e/` (`144`) · cộng `RouterConformanceHarness` (`7/7+RC11`), `mock_lab` (`41/41`), `client_sim` (`23/23`) baseline | `tests/test_design_spec.py`, `docs/backend/LOGGING-IMPLEMENTATION-PLAN.md`, `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` |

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
| `app/AGENTS.md` | Điểm vào phiên làm việc Backend (`"dev be tiếp"`), bảng tiến độ `99/99` atoms `APPROVED`, lệnh copy-paste & bẫy `RC01–RC12`/FE |
| `docs/BACKEND-REBUILD-PLAN.md` | Kế hoạch tái thiết Greenfield `v0.3.0`: lộ trình 7 Pha (`33` gốc → `86` atoms sạch), `22` tools, khóa cứng 9 điểm FE `ui/dist/` |
| `docs/backend/ATOM-DEV-GUIDE.md` | Cẩm nang code từng atom: mẫu `ATOM.md`, header `[ATOM]`, DDL 16 bảng nền (xem thêm `LOGGING-SPEC.md` cho 3 bảng log `v0.4.0`), tích hợp `protocol-bridge 1.0.0`, hợp đồng HTTP/SSE |
| `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` | Báo cáo tổng hợp xây dựng `M0–M6` + 2 vòng Audit (`M7 R1–R2`), phạm vi để ngỏ Rounds 3–5 & kinh nghiệm thực chiến |
| `docs/backend/LOGGING-SPEC.md` | Đặc tả hệ thống ghi log khoa học (`v0.4.0`, **`APPROVED / IMPLEMENTED`**): correlation `contextvars`, taxonomy, tích hợp `protocol-bridge`, Adaptive Zero-Content, SQLite WAL & truy vấn `nhctl` / HTTP |
| `docs/backend/LOGGING-IMPLEMENTATION-PLAN.md` | Kế hoạch triển khai Micro-Atom hệ thống ghi log (`B1–B10`, **`IMPLEMENTED`**): lộ trình `L0–L4b` (`99/99` `APPROVED`), chữ ký hàm, TDD & cập nhật `schema_ddl` |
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
| `M6-01`..`M6-16` + `M6-I2` | M6.2 Tier 5 Adversarial Challengers (`2026-11-23`) | Lỗ hổng `crypto_aead` quote/OAuth prose, `requested_model` ở `simulate`, `NaN`/`Infinity` proxy JSON, incremental stream body limit, `urlsplit` query-URL parity ở `http_catalog` & `cli_catalog`, SPA `405`/`404`, `BridgeClientPool.reset()` & `warmup()` | **ĐÃ VÁ XONG** + `24/24` tests `test_tier5_adversarial.py` (`454/454` Backend PASS) |
| `M7-R1-01`..`10` + `;`-Split | M7 Quality Round 1 & Forensic Auditor (`2026-11-23`) | `535` `;` packing lách `B1` (`28/33` atoms); `post_reveal_key` truthy `"false"`; `ProtocolBridgeError`/`CapabilityViolationError` crash `500`; probe bỏ qua OAuth; `parse_catalog_bool`; `stream_live_sse` đứt stream giữ `200`; `build_media_wire` không ghi `leg.model_id`; snapshot swap trước `COMMIT` | **TÁCH SẠCH `33 → 86` ATOMS** + siết `test_arch_guard.py` (`_check_anti_packing`, DFS cycle) + vá đủ 10 bugs & 12 improvements (`579/579` PASS, Forensic Audit `CLEAN`) |
| `M7-R2-01`..`10` + `RC09`-SSE | M7 Quality Round 2 Security/Auth/Tx & E2E Investigator (`2026-11-23`) | `Basic` prose redaction; header CTL/non-ASCII `502`/`500`; `X-Agent-Id` CRLF; thiếu eager `time_windows`/`error_script` check; `undo_version(1)` mất attrs sau purge (`backfill_v1_leg_states`); `OperationalError` → `500` thay `503`; `Host: testserver` & `Sec-Fetch-Site: none` & `post_test_key` RBAC; rò rỉ secret ở `last_error`/`terminal_error`/`wire_shape`; `--secret` argv & default daemon token non-loopback; `stream_live_sse` TCP-coalescing `test_fa6_rc09` | **ĐÃ VÁ ĐỦ 10 BUGS + 12 IMPROVEMENTS + `_split_lf`/event-level `pending` ở `stream_live_sse`** (`618/618` PASS, `108/108` probes PASS, Forensic Audit `CLEAN`) |
| `PB-66F` | Đồng bộ `protocol-bridge 1.0.0` (`@ 66f168f`, `2026-11-23`) | Cần đồng bộ 5 điểm Structured Drift Diagnostics + Opt-In Logger, xử lý `any_leg_dispatched` không để `CapabilityViolationError` che `502`, giữ raw `str`/`bytes` cho `redact_error_summary` / `build_recovery_request`, chặn non-SSE `Content-Type` trước `StreamParser`, khử đếm trùng `buffered_stream.warnings`, và vá deadlock pipe 4 KB Windows khi live server ghi ~12.5 KB log drift `WARNING` | **ĐÃ TRIỂN KHAI `L3/bridge_diagnostics` (`87/87` APPROVED) + `NH_BRIDGE_LOG_LEVEL` + cập nhật 8 atoms `L3` + `nhctl doctor` (8 exports, `38`) + file log trong test harness** (`628/628` PASS in `366.33s`, `mock_lab` `39/39` External `212/212` assertions PASS) |
| `UI-E2E` | Kiểm thử UI thực tế trình duyệt + Mock Upstream (`2026-11-23`) | Ẩn nút `+ Key`/`Sửa Leg` trên leg (`nh-collapsible` `variant="details"` bỏ `.actions`), chip `NhQuickFilter` dùng `{ id }` thay `{ value }` làm lọc không gửi `outcome=` & `Xóa lọc` luôn hiện, Turn view cộng trùng `cached_tokens` & thiếu `latency_ms` & sai `calcCachePct` / thiếu `cache_pct` ở `get_turn_requests`, `⌘K` wrap mobile & `shortLabel: "Logs"`, mũi tên `<select>` kép do `::picker-icon`, thiếu favicon `404`, `sessionStorage` kẹt draft `404 Draft not found` | **ĐÃ VÁ ĐỦ `P0–P2` + `::picker-icon` + `draft-store` recovery + `repo_logs_query` (`237L`, `3/3`)**, `102/102` Vitest (`34` files) + `npm run build` PASS + tái kiểm chứng trình duyệt thực Desktop/Mobile PASS |
| `LOG-040` | Triển khai & E2E Logging Khoa học `v0.4.0` (`2026-11-24`) | `user_prompt` cũ gây rò rỉ nội dung (`G01`); hủy stream SSE giữ `200`/`0`; `AsyncSqliteLogWriter` ngủ cố định `200ms` làm query E2E ngay sau proxy trả `404`/`0` & FIFO contention khi cold startup; giữ test `q=alpha-needle-term` trái `G01` và poll tray `1.25s` dễ flake | **ĐÃ TRIỂN KHAI `99/99` ATOMS**: Adaptive Zero-Content (`user_prompt == ""`, scrub DB cũ ở `0001_logging_v040`), `499 client_disconnected` + `ShieldedLogFlusher`, group-commit `done_fut` read-your-writes + SSE post-commit, JSONL rotation + selective retention & `TRUNCATE` cap; cập nhật Option A ở `test_tier2_boundaries_and_rc.py` & `5.0s` poll (`677/679` full + `81/81` re-verify PASS) |
