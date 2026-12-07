# ATOM-DEV-GUIDE.md — Hướng Dẫn Kỹ Thuật Phát Triển Backend Micro-Atom (`v0.3.0-greenfield`)

> **Phiên bản:** `1.1-greenfield` | **Cập nhật:** `2026-11-23`  
> **Đối tượng:** AI Coding Agent & Reviewer làm việc trên **`87` Atom Folders (`87/87 APPROVED`)** trong `d:\Code\nh-router\app\atoms\` (tách sạch từ `33` folder gốc ở M7 Round 1 + bổ sung `L3_protocol_bridge/bridge_diagnostics`).  
> **Điểm vào phiên làm việc:** [`app/AGENTS.md`](../../app/AGENTS.md) · **Kế hoạch tổng:** [`docs/BACKEND-REBUILD-PLAN.md`](../BACKEND-REBUILD-PLAN.md).

---

## 1. Kiến Trúc Folder-per-Atom & `10` Quy Tắc Guard (`B1–B10`)

### 1.1. Quy ước 3 file trong 1 Atom Folder
Mỗi atom nằm tại `d:\Code\nh-router\app\atoms\<layer>\<atom_name>\` và **chỉ gồm đúng 3 file**:

```text
app/atoms/<layer>/<atom_name>/
├── ATOM.md       # Đặc tả I/O, invariants, edge-cases, trạng thái SPECIFIED -> APPROVED
├── __init__.py   # Re-export tường minh __all__ (không import *)
└── atom.py       # Mã nguồn thuần ≤ 250 dòng (≤ 120 dòng với L4b_http)
```

*(Nếu `atom.py` chạm ngưỡng trần hoặc ôm hơn 1 trách nhiệm nguyên tử → **tách thành 2 atom folder độc lập**, không tạo file phụ `.py` thứ tư trong cùng thư mục atom.)*

### 1.2. Header `[ATOM]` 4 Dòng Bắt Buộc Ở Đầu `atom.py` (`Rule B3`)

Guard AST (`tests/atoms/test_arch_guard.py`) kiểm tra 4 dòng đầu docstring module của mọi `atom.py`:

```python
"""[ATOM] <layer>/<atom_name> — <mô tả 1 dòng ngắn gọn>
Layer: <L0_foundation|L1_persistence|L2_domain|L3_protocol_bridge|L4a_cli|L4b_http>
CLI: <nhctl subcommand | none> | Tool: <skill_tool_id | none>
Tx: <owner|participant|none> | Inputs: <kiểu vào> -> Outputs: <kiểu ra>
"""
```

### 1.3. Quy Tắc Kiểm Tra Tự Động `B1–B10`

| Mã | Quy tắc | Ngưỡng / Ràng buộc kiểm tra bằng AST / Git |
|---|---|---|
| `B1` | **Trần kích thước** | `L0_foundation`, `L1_persistence`, `L2_domain`, `L3_protocol_bridge`, `L4a_cli`: `atom.py ≤ 250` dòng; `L4b_http`: `atom.py ≤ 120` dòng (chỉ map HTTP + auth + gọi L0–L3). |
| `B2` | **Đủ 3 file/atom** | Mọi thư mục con cấp 2 dưới `app/atoms/` có đủ `ATOM.md`, `__init__.py`, `atom.py`, không dư file `.py` ẩn. |
| `B3` | **Header 4 dòng `[ATOM]`** | Đủ 4 trường `[ATOM]`, `Layer:`, `CLI:` / `Tool:`, `Tx:` / `Inputs:` ở đầu file `atom.py`. |
| `B4` | **DAG một chiều** | `L0` ← `L1` ← `L2` ← (`L4a_cli`, `L3_protocol_bridge`) ← `L4b_http` ← `app/main.py`. Cấm `L4a_cli` import `L4b_http` ở module level; cấm `L4b_http` import `L4a_cli`; `L0` không import tầng trên. |
| `B5` | **Cấm tên file mơ hồ** | Không được tồn tại `utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py` trong `app/`. |
| `B6` | **Ranh giới Transaction** | Chỉ `sqlite_tx` và hàm có `Tx: owner` mới mở transaction; mọi hàm ghi DB trong `L1/repo_*` (`Tx: participant`) nhận `conn: sqlite3.Connection` và **cấm** gọi `.commit()` / `.rollback()`. |
| `B7` | **CLI Parity (`22/22`)** | Toàn bộ `22` tool IDs từ `skills/routing-studio-agent/SKILL.md` phải hiện diện trong `L4a_cli/cli_routing_draft`. |
| `B8` | **Cấm lách kích thước** | Cấm monkeypatch `setattr(cls, ...)` hoặc test rỗng / pytest exit code 5. |
| `B9` | **Trạng thái `ATOM.md` thật** | Đánh dấu `Status: APPROVED` bắt buộc phải có `tests/atoms/test_<layer>_<atom>.py`, `Verified At`, và số lượng test PASS > 0. |
| `B10` | **Bảo vệ `ui/`** | `git diff --name-only ui/` phải rỗng trong toàn bộ tiến trình rebuild Backend. |

---

## 2. Mẫu Chuẩn `ATOM.md` (Copy-Paste Cho Bước 1)

```markdown
# ATOM: <layer>/<atom_name>

Status: SPECIFIED
Layer: <L0_foundation|L1_persistence|L2_domain|L3_protocol_bridge|L4a_cli|L4b_http>
Tx: <owner|participant|none>
CLI: <nhctl ... | none>
Tool: <tool_id | none>
Test File: tests/atoms/test_<layer>_<atom_name>.py
Verified At: <YYYY-MM-DD HH:MM hoặc pending>

## 1. Trách Nhiệm Nguyên Tử
Mô tả ngắn đúng 1 trách nhiệm của atom này và các atom khác gọi tới nó.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Dataclasses / Functions xuất khẩu trong `__init__.py`
- Kiểu tham số & kiểu trả về tường minh

## 3. Bất Biến & Các Trường Hợp Lỗi
- Liệt kê invariants bắt buộc và exception / HTTP status / CLI exit code tương ứng.

## 4. Kết Quả Kiểm Chứng (Cập nhật tại Bước 5)
- Command: `python -m pytest -v tests/atoms/test_<layer>_<atom_name>.py tests/atoms/test_arch_guard.py`
- Passed: `0/0` (chỉ chuyển sang `APPROVED` sau khi chạy PASS thật > 0 tests)
- Chưa verify: ...
```

---

## 3. Chuẩn Viết Test Đỏ / Xanh (`tests/atoms/test_<layer>_<atom>.py`)

1. **Test Đỏ thật (Bước 2):** Viết test theo hợp đồng `ATOM.md` trước khi viết `atom.py`. Chạy `python -m pytest tests/atoms/test_<layer>_<atom>.py` và xác nhận fail vì module/hàm chưa tồn tại (`ImportError` hoặc `AssertionError`).
2. **Cô lập môi trường nhanh (`< 20s`/nhóm):**
   - **DB tests (`L1/L2`):** Dùng `tmp_path / "test.db"` mới tinh cho mỗi test case (bật `NH_ROUTER_SECRET_KEY` cố định hoặc helper key trong fixture test). Không dùng DB chia sẻ `data/nh_router.db`.
   - **Outbound HTTP (`L3`):** Dùng `httpx.MockTransport` cho unit test từng atom; để HTTP TCP thật cho `test_e2e_conformance.py` và `test_e2e_mock_lab.py` ở Pha 6.
   - **CLI tests (`L4a_cli`):** Gọi hàm in-process `run_cli([...])` cho 100% logic + tối đa `1` subprocess smoke test cho `python -m app.cli --help`.
   - **HTTP adapters (`L4b_http`):** Dùng FastAPI `TestClient` gắn app test + DB `tmp_path`, kiểm tra cả mã lỗi, header (`Cache-Control: no-store`), và hình dạng JSON chính xác khớp `ui/src/`.

---

## 4. Hợp Đồng Schema SQLite `v0.3.0` (`16` Bảng) & 4 Điều Chỉnh Greenfield

Kế thừa khung `16` bảng cốt lõi đã thiết kế cho UI tại `L1_persistence/schema_ddl` (`WAL` mode, `foreign_keys = ON`), áp dụng đúng **4 điều chỉnh bắt buộc** để tương thích đồng thời với **FE `ui/dist/`** và **`protocol-bridge 1.0.0`**:

### Danh sách `16` bảng chuẩn
1. `providers` · 2. `legs` · 3. `leg_credentials` · 4. `key_reveal_logs` · 5. `wallet_snapshots` · 6. `templates` · 7. `template_legs` · 8. `clients` · 9. `client_assignments` · 10. `routing_state_meta` · 11. `routing_drafts` · 12. `routing_versions` · 13. `sessions` · 14. `request_logs` · 15. `request_attempts` · 16. `log_tags`.

### Bốn điều chỉnh bắt buộc trong `schema_ddl`
1. **Enum `providers.protocol` khớp UI & SDK:**
   ```sql
   protocol TEXT NOT NULL CHECK (protocol IN ('openai', 'anthropic', 'openai_responses', 'gemini', 'gemini_v1beta', 'other'))
   ```
   Dropdown UI (`screen-providers-dialogs.ts`) gửi `'openai' | 'anthropic' | 'gemini' | 'other'`; CLI & conformance có thể dùng trực tiếp `'openai_responses' | 'gemini_v1beta'`. Tại `L3/bridge_client_pool`, ánh xạ `"gemini" -> "gemini_v1beta"` và `"other" -> "openai"` (trừ khi `protocol_capabilities_json` khai `"origin_protocol"` tường minh).
2. **Tách biệt `protocol_capabilities_json` khỏi `legs.capabilities_json`:**
   - Giữ nguyên `legs.capabilities_json` (và `catalog_capabilities_json`) cho **Routing Gate UI**: `{"TEXT":{"supported":true,"mode":"allow"}, "TOOL":..., "VISION":..., "IMAGE":..., "VIDEO":...}`.
   - Bổ sung cột **`protocol_capabilities_json TEXT NOT NULL DEFAULT '{}'`** trên **cả `providers` và `legs`** để lưu cấu hình `ProtocolCapabilities` cho `protocol_bridge.resolve_capabilities(prov_caps, leg_caps, ...)`. **Tuyệt đối không trộn 2 schema này** để tránh lỗi `unknown_capability_key` khi `validate_capability_layers(..., strict_config=True)`.
3. **Bổ sung cột Usage 4 chiều `RC12` trong `request_logs` & `request_attempts`:**
   - Ngoài `input_tokens`, `cached_tokens`, `output_tokens`, `total_tokens`, thêm **`cache_write_tokens INTEGER NOT NULL DEFAULT 0`** và **`reasoning_tokens INTEGER NOT NULL DEFAULT 0`** để khớp `CanonicalUsage`.
   - Bất biến: `total_tokens = input_tokens + output_tokens` (tính savings riêng từ `cached_tokens`, không cộng chồng lên `input_tokens`).
4. **Ranh giới `Tx:` & Bảo mật cột bí mật:**
   - `leg_credentials.secret_ciphertext` và `oauth_refresh_ciphertext` mã hóa AEAD qua `L0/crypto_aead`; `clients` lưu cả `token_hash` (tra cứu Proxy `O(1)`), `token_ciphertext` (chỉ giải mã khi `principal == ui_admin | agent_local_cli` ở `GET /api/clients`), và `token_masked`.
   - `request_logs` và `request_attempts` **không bao giờ** chứa `client_token` hay API key plaintext (`final_error_message`/`error_message` phải sanitize trước khi ghi).

---

## 5. Cẩm Nang Tích Hợp `protocol-bridge` (`1.0.0`) Cho `L3_protocol_bridge`

> Tham chiếu chuẩn gốc: [`D:\Code\protocol-bridge\docs\API-REFERENCE.md`](file:///D:/Code/protocol-bridge/docs/API-REFERENCE.md), [`ROUTER-CONFORMANCE-SPEC.md`](file:///D:/Code/protocol-bridge/docs/ROUTER-CONFORMANCE-SPEC.md), [`HOST-INTEGRATION-GUIDE.md`](file:///D:/Code/protocol-bridge/docs/HOST-INTEGRATION-GUIDE.md).

### 5.1. Danh sách API chuẩn `protocol_bridge` dùng trong `L3`

- **Phân giải & Kiểm chứng N-tầng (`bridge_client_pool`):**
  - `validate_capability_layers(provider_layer, leg_layer, model_id=target_model, strict_config=True)` — bắt lỗi typo khóa capability ngay lúc nạp/tạo catalog (`RC05`).
  - `resolve_capabilities(provider_layer, leg_layer, model_id=target_model, dst_proto=up_proto)` — tự kích hoạt **Protocol-Scoped Reset (`13` khóa)** khi `leg_layer` đổi `origin_protocol`.
  - Sidecar singleton app lifespan: `InMemoryLRUSidecar()` (`RC10` — `max_entries=4096`, `max_total_bytes=64 MiB`, `default_ttl_s=3600.0`).
- **Inbound & Session (`inbound_adapter`):**
  - Ánh xạ HTTP route → `src_proto`: `/v1/chat/completions` (`"openai"`), `/v1/messages` (`"anthropic"`), `/v1/responses` (`"openai_responses"`), `/v1beta/models/{m}:generateContent` & `:streamGenerateContent` (`"gemini_v1beta"`).
  - Xác định `session_id` (`RC01`): (1) header `X-Session-Id` / `X-Conversation-Id` / `X-Claude-Session-Id`; (2) trường ổn định (`prompt_cache_key`, `safety_identifier`, `metadata.session_id`, `metadata.user_id`); (3) fallback **`compute_prefix_fingerprint(client_id, original_payload)`**.
  - **Bất biến `RC03`:** `original_payload` giữ read-only tuyệt đối giữa các attempt failover; không sort `tools[]`.
- **Outbound Translation trong vòng `(leg x credential)` (`outbound_translator`):**
  - `issuer_id = f"{leg_id}:{cred_id}"` (`RC02` — tuyệt đối không nhét raw API key/OAuth access token).
  - Gọi `translate_request(original_payload, src_proto, up_proto, target_model=leg.model_id, issuer_id=issuer_id, session_id=session_id, sidecar=sidecar, capabilities=caps, stream=route_stream_flag)`.
  - Với route Gemini `:streamGenerateContent?alt=sse`, truyền `stream=True` (vì flag stream nằm ở URL, không nằm trong JSON body); route non-stream giữ `stream=None`.
  - **Phân loại Exception (`RC04`):**
    - Bắt `(StatelessGuardError, InvalidProtocolPayloadError)` → **dừng ngay**, trả `err.http_status` (`400`) + `err.to_error_dict()` (CẤM failover leg khác).
    - Bắt `(CapabilityViolationError, UnsupportedFeatureError)` → bỏ qua leg hiện tại, chuyển sang leg kế tiếp trong dây.
  - Dựng URL & Headers (`RC07`): ghép `tx.action_suffix` vào endpoint Gemini; merge `tx.extra_headers` **case-insensitive** (đè `"Anthropic-Version"` cũ) và gộp union dấu phẩy header `anthropic-beta`.
- **Thực thi HTTP, Recovery `400` & Streaming (`upstream_http_executor`, `stream_and_response_bridge`):**
  - Kiểm tra URL đích qua `L0/ssrf_net_guard` trước khi gọi `httpx` (chỉ cho loopback khi `NH_ALLOW_LOOPBACK_UPSTREAM=1`).
  - Upstream HTTP `400` (`RC11` — live/JSON thông thường trước khi gửi byte cho client): gọi `rec = build_recovery_request(effective_tx, 400, error_body, session_id=session_id, sidecar=sidecar, capabilities=caps)`. Nếu `rec is not None`, dựng lại URL/headers và retry tối đa **1 lần** với `effective_tx = rec` (giữ `rec.tool_alias_map`). Buffered recovery opt-in tắt `RC11` làm đổi payload: `bounded_send` thay `recovery_fn` bằng hàm trả `None`; transient đủ điều kiện retry cùng `(leg_id, cred_id)` một lần rồi fallback qua gate nếu còn budget chung, auth/quota/policy/invalid dừng. Live đã commit không retry mạng; xem [STREAM-RECOVERY](STREAM-RECOVERY.md).
  - **SSE Tap Mode & Bridge (`RC08`, `RC09`):** Dùng `create_stream_translator(up_proto, src_proto, model_id=target_model, issuer_id=issuer_id, session_id=session_id, sidecar=sidecar, unalias_tools=effective_tx.tool_alias_map, capabilities=caps, dst_capabilities=client_caps)`. Đẩy bytes qua `.feed_sse_bytes(chunk)` và kết thúc bằng `.finalize()`.
  - Kiểm tra `if not tr.is_complete or tr.terminal_error is not None:`: nếu chưa gửi byte HTTP 200 nào cho client → chuyển error script/failover; nếu đã stream ra socket client → đóng stream có lỗi, không failover ngầm sang leg khác và không ghi billing bẩn.
  - Khi caller `stream=False` nhưng `effective_tx.upstream_stream_required == True` (`RC08`): tiêu thụ SSE upstream qua `tr`, rồi đóng gói JSON bằng `ir_to_response(tr.get_canonical_response(), src_proto, usage=tr.get_usage(), model_id=target_model, issuer_id=issuer_id, session_id=session_id, sidecar=sidecar, capabilities=client_caps)`.
  - **Usage, Recovery, Stream & Structured Drift Diagnostics (`upstream_*`, `stream_*`, `bridge_diagnostics`):**
  - Usage non-stream: `translate_response(..., unalias_tools=effective_tx.tool_alias_map, capabilities=caps, dst_capabilities=client_caps, warnings=resp_warnings)` + `extract_canonical_usage(raw_body, up_proto)`.
  - **`5` điểm Structured Drift Diagnostics & Opt-In Logging (`L3/bridge_diagnostics`):**
    1. Opt-in `BridgeManagedLogHandler` + `BridgeJsonFormatter` gắn idempotent lên `logging.getLogger(LOGGER_NAME)` trong `app/main.py` lifespan (mức `NH_BRIDGE_LOG_LEVEL`, mặc định `WARNING`, giữ `NullHandler`, `propagate=False`; `_REQUEST_COERCION_CODES` không kèm `wire_shape` log ở `DEBUG`).
    2. Tuần tự hóa đầy đủ `DiagnosticWarning.to_dict()` (giữ `wire_shape`, `field`, `spec_ref`) qua `serialize_warnings` / `BridgedResponse.serialized_warnings()`.
    3. HTTP 200 thiếu container / non-JSON / JSON array hoặc `HTTP >= 400`: giữ raw `str`/`bytes` cho `redact_error_summary(status, raw_body, dst_proto=...)` và `summarize_wire_shape()`, theo dõi `any_leg_dispatched` để lỗi `502`/upstream không bị `CapabilityViolationError` từ leg skip che mất.
    4. SSE stream (`consume_upstream_stream`, `iter_live_sse_stream`): kiểm tra `has_explicit_non_sse_content_type` trước `create_stream_translator(...)` (trả `502` + `sse_non_sse_content_type`), thu thập `tr.warnings` trên mọi nhánh kết thúc không đếm trùng.
    5. Recovery & Sidecar: truyền `warnings=rec_warnings` vào `build_recovery_request(...)` và gọi `sidecar.drain_warnings()` cả ở cuối request/stream lẫn định kỳ trong `_retention_loop`.

### 5.2. Lệnh kiểm chứng `RouterConformanceHarness` & `mock_lab` (Pha 6)

```powershell
cd d:\Code\nh-router
$env:PYTHONPATH = "D:\Code\protocol-bridge;D:\Code\protocol-bridge\src"

# 1. Xem danh sách 39 kịch bản External Black-Box
python -m mock_lab verify --list --external-only --json

# 2. Chạy Mock Lab đen với nh-router đang chạy
python -m mock_lab serve --host 127.0.0.1 --port 0 --ready-file reports/mock_ready.json --json
python -m mock_lab verify --mock-url http://127.0.0.1:<MOCK_PORT> --router-url http://127.0.0.1:<ROUTER_PORT> --router-config D:\Code\protocol-bridge\mock_lab\router_config.example.json --out reports/protocol-verification --json
python -m mock_lab inspect --report reports/protocol-verification/report.json --only-failed --fail-on-error --json
```

---

## 6. Hợp Đồng Chi Tiết Hai Bề Mặt (`L4a_cli` & `L4b_http`)

### 6.1. Giao diện `L4a_cli` (`nhctl`)
- Output `--json`: `{"ok": bool, "command": str, "data": ..., "error": {"code": str, "message": str} | null, "next_suggested_commands": list[str]}`.
- Semantic Exit Codes: `0` (OK), `2` (validation/args), `3` (not found), `4` (conflict/lock/client enabled), `5` (auth/forbidden), `6` (upstream/network/SSRF), `7` (internal error).
- Dual-Mode notify: sau mọi thao tác ghi DB thành công ở CLI, gọi `POST http://127.0.0.1:<port>/api/internal/reload-snapshot` (header `X-Daemon-Token`, timeout `1.5s`); bỏ qua êm nếu Daemon không chạy (`daemon_synced: false`).

### 6.2. Khóa Cứng HTTP/SSE Cho `L4b_http` (`ui/dist/` Compatibility Checklist)

| Nhóm | Route & Method | Bất biến FE bắt buộc (`ui/src/`) |
|---|---|---|
| Health & SSE | `GET /health` · `POST /api/sse/ticket` · `GET /api/events?ticket=...` · `POST /api/internal/reload-snapshot` | Tên SSE events đúng từng ký tự: `"connected"`, `"snapshot_reloaded"`, **`"routing_committed"`**, `"request_logged"`; keep-alive `: keep-alive\n\n` mỗi `10s`. |
| Errors | Mọi 4xx / 5xx | Format FastAPI `{"detail": string | string[] | {"errors": string[], "message": string}}`. |
| Catalog / Providers | `GET /api/routing/catalog` · `POST\|PATCH\|DELETE /api/providers*` · `POST /api/providers/{id}/probe` · `POST\|PATCH\|DELETE /api/legs*` · `POST /api/legs/{id}/keys` · `DELETE /api/keys/{cred_id}` · `POST /api/keys/{cred_id}/reveal` · `POST /api/keys/{cred_id}/test` | `GET /api/routing/catalog` trả `{providers, legs}` (mỗi leg có `credentials[]`); `probe` trả `{ok, models?: list[str], balance?, error?}`; `reveal` nhận `{"confirmed": true}` trả `{secret}` kèm header `Cache-Control: no-store`. |
| Routing & Studio & `⌘K` | `GET /api/routing/state` · `POST /api/routing/undo` · `POST /api/routing/drafts` · `GET .../diff` · `POST .../ops` · `POST .../validate` · `POST .../simulate` · `POST .../commit` · `DELETE .../drafts/{id}` · `POST /api/assistant/ask` · `POST /api/agent/tool` | `ops` nhận cả alias `{client_id, type, template}` & `{client, request_type, template_id}`; `create_template`/`clone_template` trả `{draft_revision, template: {id, ...}, template_id}`; `commit` cho phép **`draft_revision` optional đối với `ui_admin`** (vì `⌘K` chỉ gửi `{base_version, summary}`); `simulate` trả `SimResult` (`final_status`, `outcome_category`, `path_summary`, `path_full`, `steps`); `ask` trả `AskResult`. |
| Clients | `GET\|POST /api/clients` · `PATCH\|DELETE /api/clients/{id}` · `POST /api/clients/{id}/rotate-token` | `GET /api/clients` giải mã `token` plaintext cho `ui_admin`, kèm `token_masked` & `assignments: {TEXT_TOOL, VISION, IMAGE, VIDEO}`; `DELETE` trả `409` nếu `enabled` hoặc `is_internal`. |
| Dashboard & Logs | `GET /api/dashboard/metrics` · `GET /api/logs/tags` · `GET /api/logs/requests` · `GET /api/logs/turns` · `GET /api/logs/requests/{id}` · `GET /api/logs/turns/{sid}/{tid}/requests` · `POST\|DELETE /api/logs/requests/{id}/tags*` · `GET /api/logs/export` | `metrics` đủ `kpis.{cache_hit, cost_today, errors_24h, cost_per_turn}`, `token_summary`, `live_activity`, `by_*`, `top_legs`, `recent_versions`, `chart_series`; `path_summary` phân tách hop bằng ASCII **`" -> "`** (`screen-logs.ts:70` gọi `.split("->")`). |
| Static UI SPA | `app/main.py` mount `/` | Mount mọi `/v1*`, `/v1beta*`, `/health`, `/api*` **trước**, sau đó mount `StaticFiles(directory="d:/Code/nh-router/ui/dist", html=True)` tại `"/"`. |

---

## 7. Trạng Thái Thực Thi & Kiểm Chứng (`2026-11-23`)

- **Đã hoàn tất & verify runtime (`M0–M6` + `M7 R1–R2` + Đồng bộ `protocol-bridge @ 66f168f`):** Đã cài `D:\Code\protocol-bridge` (`1.0.0`, `38` exports), triển khai đủ **`87/87` Atom Folders `APPROVED`** (`B1–B10` siết chặt cấm `;` packing, IIFE lambda, inline suite, dòng `> 140` cột và cycle nội tầng), `tests/atoms/test_arch_guard.py` + `tests/integration/test_mock_lab_external.py` (`39/39` External PASS) + `RouterConformanceHarness` (`7/7 + RC11` PASS) + `tests/e2e/` (`144/144` PASS) → tổng **`628/628` PASS** (`366.33s`, `2026-11-23`).
- **Tạm hoãn (`DEFERRED / OPTIONAL`):** M7 Quality Rounds 3–5 (xem `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` §IV).
