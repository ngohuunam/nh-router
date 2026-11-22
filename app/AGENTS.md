# AGENTS.md — `app/` — Điểm Vào Phiên Làm Việc Backend (`v0.3.0-greenfield`)

> **Đọc file này ĐẦU TIÊN khi mở phiên `"dev be tiếp"` hoặc chạm vào `d:\Code\nh-router\app\`.**  
> Đây là điểm vào điều phối triển khai Backend greenfield theo kiến trúc **33 Folder-per-Atom**, **Agent-First (`nhctl`)**, **100% tương thích FE đã build (`ui/dist/`)**, và **`protocol-bridge-conformant: 1.0.0`**.

---

## 0. Bạn Đang Ở Đâu (Đọc 30 Giây — Cập Nhật `2026-11-22`)

- **Phiên bản mục tiêu:** `0.3.0-greenfield` (`0/33` atoms `APPROVED` tính đến `2026-11-22`; chưa chạy Pha 0).
- **Trạng thái Frontend (`ui/`):** Web UI (`30/30` component `APPROVED`, `33` file · `96/96` Vitest PASS, `ui/dist/` đã build) đã hoàn chỉnh. **TUYỆT ĐỐI CẤM SỬA `d:\Code\nh-router\ui\`** trong khi tái thiết Backend (`Rule B10`). Backend phải mount `ui/dist/` tại `"/"` ở `app/main.py` và khớp 100% REST/SSE hợp đồng đã khóa.
- **Hai bề mặt Backend:**
  1. **Bề mặt chính (Primary — Agent-First):** CLI `nhctl ... --json` (`L4a_cli`, xây ở **Pha 4A** ngay sau `L2_domain`, trước HTTP).
  2. **Bề mặt phụ (Secondary — UI & Proxy):** HTTP Proxy 4×4 + REST/SSE (`L4b_http`, xây ở **Pha 5**) phục vụ `ui/dist/` và coding agents từ xa.
- **Tích hợp lõi:** Gói `protocol-bridge` (`v1.0.0` tại `D:\Code\protocol-bridge`, hiện **chưa cài** vào `C:\Python314\python.exe` — cài ở Pha 0).

> [!CAUTION]
> **CẢNH BÁO PHA 0 — PHẢI GIỮ `app/AGENTS.md`:**  
> Khi thực thi Pha 0 xóa toàn bộ code backend cũ/mock trong `d:\Code\nh-router\app\` (`110` file `.py` cũ), **CHỈ XÓA các file/thư mục code legacy** — **TUYỆT ĐỐI KHÔNG XÓA `d:\Code\nh-router\app\AGENTS.md`**.

---

## 1. Thứ Tự Đọc Tài Liệu Trước Khi Code Atom

| # | Tài liệu | Đường dẫn tuyệt đối | Khi nào bắt buộc |
|---|---|---|---|
| 1 | File này (`app/AGENTS.md`) | `d:\Code\nh-router\app\AGENTS.md` | Mọi phiên làm việc Backend |
| 2 | Hướng dẫn triển khai Atom & `protocol-bridge` | `d:\Code\nh-router\docs\backend\ATOM-DEV-GUIDE.md` | Mọi atom (template `ATOM.md`, header `[ATOM]`, DDL, SDK wiring) |
| 3 | Kế hoạch tái thiết Greenfield | `d:\Code\nh-router\docs\BACKEND-REBUILD-PLAN.md` | Rà lộ trình 7 Pha, 22 tool parity, 9 điểm khóa FE & `RC01–RC12` |
| 4 | Agent Skill & CLI `nhctl` Contract | `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md` | Khi code `L2_domain`, `L4a_cli`, `L4b_http` |
| 5 | `ATOM.md` trong thư mục atom đích | `d:\Code\nh-router\app\atoms\<layer>\<atom>\ATOM.md` | Luôn đọc/viết đầu tiên ở Bước 1 mỗi atom |

---

## 2. Cơ Chế `"dev be tiếp"` & Bảng Tiến Độ `33` Atom Folders (`0/33 APPROVED`)

Khi người dùng nói **`"dev be tiếp"`** (hoặc bắt đầu phiên mới), chạy ngay 2 lệnh quét 1-hop sau để biết chính xác tiến độ thật trên đĩa:

```powershell
# Quét trạng thái Status của toàn bộ ATOM.md hiện có trong app/atoms/
Get-ChildItem d:\Code\nh-router\app\atoms -Recurse -Filter ATOM.md -ErrorAction SilentlyContinue | Select-String -Pattern '^Status:'

# Quét nhanh toàn bộ header [ATOM] của các atom đã viết code
Get-ChildItem d:\Code\nh-router\app\atoms -Recurse -Filter atom.py -ErrorAction SilentlyContinue | Select-String -Pattern '^"""\[ATOM\]|^Layer:|^CLI:|^Tx:'
```

Làm đúng **1 atom tiếp theo chưa đạt `APPROVED`** theo thứ tự Pha `0 → 1 → 2 → 3 → 4A → 4B → 5 → 6`:

| Pha | Tầng (`Layer`) | # | Atom Folder (`app/atoms/<layer>/<atom>/`) | Test File (`tests/atoms/...`) | Trạng thái (`2026-11-22`) |
|---|---|---:|---|---|---|
| **Pha 1** | `L0_foundation` | 1 | `L0_foundation/crypto_aead` | `test_L0_crypto_aead.py` | `NOT_STARTED` |
| **Pha 1** | `L0_foundation` | 2 | `L0_foundation/ssrf_net_guard` | `test_L0_ssrf_net_guard.py` | `NOT_STARTED` |
| **Pha 1** | `L0_foundation` | 3 | `L0_foundation/principal_auth` | `test_L0_principal_auth.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 4 | `L1_persistence/sqlite_tx` | `test_L1_sqlite_tx.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 5 | `L1_persistence/schema_ddl` | `test_L1_schema_ddl.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 6 | `L1_persistence/snapshot_ram_cache` | `test_L1_snapshot_ram_cache.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 7 | `L1_persistence/repo_catalog_clients` | `test_L1_repo_catalog_clients.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 8 | `L1_persistence/repo_routing_drafts` | `test_L1_repo_routing_drafts.py` | `NOT_STARTED` |
| **Pha 2** | `L1_persistence` | 9 | `L1_persistence/repo_logs_metrics` | `test_L1_repo_logs_metrics.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 10 | `L2_domain/request_classifier` | `test_L2_request_classifier.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 11 | `L2_domain/capability_and_gate` | `test_L2_capability_and_gate.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 12 | `L2_domain/error_script_engine` | `test_L2_error_script_engine.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 13 | `L2_domain/routing_selector` | `test_L2_routing_selector.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 14 | `L2_domain/billing_and_cost` | `test_L2_billing_and_cost.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 15 | `L2_domain/draft_ops_engine` | `test_L2_draft_ops_engine.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 16 | `L2_domain/draft_verify_commit` | `test_L2_draft_verify_commit.py` | `NOT_STARTED` |
| **Pha 3** | `L2_domain` | 17 | `L2_domain/assistant_ask_nl` | `test_L2_assistant_ask_nl.py` | `NOT_STARTED` |
| **Pha 4A** | `L4a_cli` | 18 | `L4a_cli/cli_runtime` | `test_L4a_cli_runtime.py` | `NOT_STARTED` |
| **Pha 4A** | `L4a_cli` | 19 | `L4a_cli/cli_catalog` | `test_L4a_cli_catalog.py` | `NOT_STARTED` |
| **Pha 4A** | `L4a_cli` | 20 | `L4a_cli/cli_clients` | `test_L4a_cli_clients.py` | `NOT_STARTED` |
| **Pha 4A** | `L4a_cli` | 21 | `L4a_cli/cli_routing_draft` | `test_L4a_cli_routing_draft.py` | `NOT_STARTED` |
| **Pha 4A** | `L4a_cli` | 22 | `L4a_cli/cli_logs_ask` | `test_L4a_cli_logs_ask.py` | `NOT_STARTED` |
| **Pha 4B** | `L3_protocol_bridge` | 23 | `L3_protocol_bridge/bridge_client_pool` | `test_L3_bridge_client_pool.py` | `NOT_STARTED` |
| **Pha 4B** | `L3_protocol_bridge` | 24 | `L3_protocol_bridge/inbound_adapter` | `test_L3_inbound_adapter.py` | `NOT_STARTED` |
| **Pha 4B** | `L3_protocol_bridge` | 25 | `L3_protocol_bridge/outbound_translator` | `test_L3_outbound_translator.py` | `NOT_STARTED` |
| **Pha 4B** | `L3_protocol_bridge` | 26 | `L3_protocol_bridge/upstream_http_executor` | `test_L3_upstream_http_executor.py` | `NOT_STARTED` |
| **Pha 4B** | `L3_protocol_bridge` | 27 | `L3_protocol_bridge/stream_and_response_bridge` | `test_L3_stream_and_response_bridge.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 28 | `L4b_http/http_health_sse` | `test_L4b_http_health_sse.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 29 | `L4b_http/http_catalog` | `test_L4b_http_catalog.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 30 | `L4b_http/http_clients` | `test_L4b_http_clients.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 31 | `L4b_http/http_routing` | `test_L4b_http_routing.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 32 | `L4b_http/http_logs_dashboard` | `test_L4b_http_logs_dashboard.py` | `NOT_STARTED` |
| **Pha 5** | `L4b_http` | 33 | `L4b_http/http_proxy` | `test_L4b_http_proxy.py` | `NOT_STARTED` |

---

## 3. Quy Trình 5 Bước Cứng Mỗi Atom & Tóm Tắt Luật `B1–B10`

**Mọi atom phải chạy tuần tự 5 bước (CẤM nhảy bước):**
1. **`SPECIFIED`:** Viết `app/atoms/<layer>/<atom>/ATOM.md` trước (I/O types, SQL/JSON/CLI contract, invariants, error cases).
2. **`TEST_RED`:** Viết `tests/atoms/test_<layer>_<atom>.py`, chạy `python -m pytest -v tests/atoms/test_<layer>_<atom>.py` và **xác nhận FAIL** do chưa có implementation.
3. **`IMPLEMENTED`:** Viết `atom.py` (kèm header `[ATOM]` 4 dòng đầu) + `__init__.py` (re-export tường minh).
4. **`TEST_GREEN`:** Chạy `python -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py` → `100% PASS` (số test > 0).
5. **`APPROVED`:** Cập nhật `ATOM.md` (`Status: APPROVED`, số test PASS thực, ngày giờ verify, phần chưa verify) và cập nhật bảng §2 trong `app/AGENTS.md`.

**Tóm tắt luật guard `B1–B10` (chi tiết tại `docs/backend/ATOM-DEV-GUIDE.md` §1):**
- `B1`: `atom.py ≤ 250` dòng (`L0–L3`, `L4a_cli`) · `≤ 120` dòng (`L4b_http`).
- `B2`: Mỗi atom folder chỉ có 3 file `ATOM.md`, `__init__.py`, `atom.py`.
- `B3`: 4 dòng đầu `atom.py` có `[ATOM]`, `Layer:`, `CLI:|Tool:`, `Tx:|Inputs:`.
- `B4`: DAG 1 chiều (`L0` ← `L1` ← `L2` ← `L4a_cli` & `L3_protocol_bridge` ← `L4b_http` ← `app/main.py`; cấm `L4a_cli` import `L4b_http` và ngược lại).
- `B5`: Cấm tên file/module mơ hồ (`utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py`).
- `B6`: `L1/repo_*` là `Tx: participant`, cấm gọi `.commit()` / `.rollback()`.
- `B7`: `22/22` tool IDs trong `SKILL.md` có ánh xạ đủ trong `L4a_cli/cli_routing_draft`.
- `B8`: Cấm test rỗng / exit 5 / monkeypatch method lên class.
- `B9`: `ATOM.md` ghi `APPROVED` phải có test tồn tại, ngày verify và số test PASS > 0.
- `B10`: Cấm sửa bất kỳ file nào trong `ui/`.

---

## 4. Lệnh Copy-Paste Vận Hành & Kiểm Thử

```powershell
cd d:\Code\nh-router

# Pha 0 — Dọn legacy selective (GIỮ NGUYÊN app/AGENTS.md và ui/, tests/test_design_spec.py!)
# Remove-Item app\__init__.py, app\config.py, app\main.py, app\cli, app\core, app\db, app\adapters, app\api -Recurse -Force
# Remove-Item tests\test_backend_*.py, tests\test_atomic_architecture.py, data\nh_router.db -Force
# pip install -e D:\Code\protocol-bridge

# Verify gói protocol-bridge đã cài
python -c "import protocol_bridge; print(protocol_bridge.__version__, len(protocol_bridge.__all__))"

# Verify UI/Docs guard (luôn PASS ở mọi pha)
python -m pytest -v tests/test_design_spec.py

# Verify 1 atom đang phát triển + Architecture Guard B1–B10
python -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py

# Verify Frontend KHÔNG bị ảnh hưởng (Pha 6)
cd d:\Code\nh-router\ui; npx vitest run; npm run build; cd d:\Code\nh-router

# Pha 6 — Chạy mock_lab black-box từ D:\Code\protocol-bridge (sau khi build xong L4b_http + app/main.py)
# $env:PYTHONPATH = "D:\Code\protocol-bridge;D:\Code\protocol-bridge\src"
# python -m mock_lab verify --list --external-only --json
```

---

## 5. Bảng Bẫy Đã Biết (Anti-Regression — Đọc Trước Khi Code)

| Vùng rủi ro | Cái ĐÃ TỪNG SAI / Bẫy hay gặp | Chuẩn ĐÚNG bắt buộc |
|---|---|---|
| **`RC01` Session Fingerprint** | Băm kèm `endpoint` → client đổi protocol giữa turn bị đứt session | Luôn ưu tiên header phiên / hint payload, fallback `protocol_bridge.compute_prefix_fingerprint(client_id, original_payload)` |
| **`RC02` `issuer_id`** | Dùng raw API key / OAuth token làm `issuer_id` hoặc gộp nhiều org chung 1 `issuer_id` | Dùng chuỗi phẳng ranh giới mật mã `f"{leg_id}:{cred_id}"` (ổn định khi OAuth refresh, đổi khi đổi account/key) |
| **`RC04` Loop & Exception** | Gọi `translate_request()` trước vòng lặp credential; hoặc failover khi gặp `StatelessGuardError` | Gọi `translate_request()` **bên trong** vòng `(leg x cred)`; gặp `(StatelessGuardError, InvalidProtocolPayloadError)` → dừng trả `400` ngay; chỉ `(CapabilityViolationError, UnsupportedFeatureError)` mới được chuyển leg |
| **`RC07` Headers & Suffix** | `{**base, **extra}` làm trùng `"Anthropic-Version"` với `"anthropic-version"`; mất flag `anthropic-beta`; quên `unalias_tools` hoặc `action_suffix` | Merge lowercase case-insensitive + union danh sách `anthropic-beta`; ghép `tx.action_suffix` cho Gemini; truyền `tool_alias_map` sang `unalias_tools` |
| **`RC08` / `RC09` Stream** | Pass-through SSE thô bỏ qua `create_stream_translator()`; hoặc vẫn commit sidecar dù có `event: error` / đứt TCP EOF | Luôn đi qua `create_stream_translator()` (Tap Mode khi `src == dst`), dùng `.feed_sse_bytes()`, gọi `.finalize()`, kiểm `tr.is_complete and tr.terminal_error is None` trước billing/commit |
| **`RC11` Recovery `400`** | Thấy HTTP `400` từ upstream là fail luôn leg không thử phục hồi chữ ký/prefix | Gọi `build_recovery_request(effective_tx, 400, err_body, ...)` cho cả stream & non-stream; retry tối đa `1` lần với `effective_tx = rec` |
| **`RC12` Token Billing** | Cộng `cached_tokens` chồng lên `input_tokens` vào `total_tokens` | `CanonicalUsage` là inclusive: `total_tokens = input_tokens + output_tokens`; `uncached_input = max(0, input_tokens - (cached_tokens or 0) - cache_write_tokens)` |
| **Tách 2 loại `capabilities_json`** | Trộn cờ Allow/Block cổng Studio (`TEXT/TOOL/VISION`) vào config của `protocol-bridge` → lỗi `unknown_capability_key` | Giữ `legs.capabilities_json` riêng cho Routing Gate của UI Studio; thêm cột **`protocol_capabilities_json`** riêng trên `providers` & `legs` cho `resolve_capabilities()` |
| **9 Điểm Khóa FE `ui/dist/`** | Đổi SSE thành `route_state_committed`; bắt buộc `draft_revision` ở `⌘K`; dùng `→` trong `path_summary`; trả `probe.models` dạng object | Phát đúng SSE `"routing_committed"`; cho phép `draft_revision` optional với `ui_admin`; `path_summary` phân tách `" -> "`; `probe` trả `models: list[str]`; xem đủ 9 điểm ở `BACKEND-REBUILD-PLAN.md` §3.2 |

---

## 6. Điều Kiện Dừng & Chưa Làm / Chưa Verify (`2026-11-22`)

- **Điều kiện dừng:** (1) `D:\Code\protocol-bridge` không import/cài được hoặc chữ ký SDK lệch `API-REFERENCE.md`; (2) `atom.py` vượt trần `250`/`120` dòng mà chưa tách atom; (3) `RouterConformanceHarness` hoặc `mock_lab` fail mã `RC01–RC12` sau `2` lần sửa; (4) `ui/dist/` lỗi JSON mismatch → báo rõ route + field lệch, cấm tự ý sửa `ui/`.
- **Chưa làm / Chưa verify (`2026-11-22`):**
  - Chưa chạy Pha 0 (`app/` vẫn còn `110` file `.py` cũ/mock; `data/nh_router.db` cũ chưa xóa; `protocol-bridge` chưa cài vào `C:\Python314\python.exe`).
  - `0/33` atoms được viết và kiểm thử.
  - Chưa verify runtime CLI `nhctl`, `ui/dist/` live REST/SSE, `RouterConformanceHarness` (`7/7`), và `mock_lab` (`39/39` External + `44/44` Internal).
