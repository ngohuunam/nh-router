# Báo Cáo Tổng Kết Xây Dựng Backend `nh-router v0.3.0-greenfield` & 2 Vòng Kiểm Toán Chất Lượng (M0–M6 + M7 Rounds 1–2)

> **Ngày lập báo cáo:** `2026-11-23` · **Phiên bản:** `0.3.0` (`v0.3.0-greenfield`)  
> **Repo:** `d:\Code\nh-router` · **Thư viện giao thức lõi:** `D:\Code\protocol-bridge` (`1.0.0`, `38` exports)  
> **Trạng thái hiện tại:** **Pha 0–6 (`M0–M6`) HOÀN TẤT** + **M7 Quality Rounds 1–2 HOÀN TẤT** · **M7 Rounds 3–5 TẠM HOÃN / ĐỂ NGỎ (`DEFERRED / OPTIONAL`)** theo chỉ thị người dùng ngày `2026-11-23`.

---

## Tổng Quan & Chỉ Số Thực Đo (Verified Metrics)

| Hạng mục | Kết quả thực đo | Mốc thời gian | Lệnh / Nguồn kiểm chứng |
|---|---|---|---|
| **Số Atom Folders** | **`86 / 86` `APPROVED`** (từ `33` gốc tách sạch zero-`;` ở M7 R1 Iter 2: `L0`: 5, `L1`: 18, `L2`: 21, `L3`: 17, `L4a`: 10, `L4b`: 15 + `app/main.py`) | `2026-11-23` | `C:\Python314\python.exe -m app.cli --json map` (`TOTAL MISMATCHES: 0` với `app/AGENTS.md`) |
| **Full Backend + Integration + E2E Suite** | **`618 / 618` PASSED** (`690.41s` = `11m30s`, exit `0`, **`0` failed, `0` skipped**) | `2026-11-23` | `C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/` |
| — Trong đó `tests/atoms/` | **`453 / 453` PASSED** (gồm `test_arch_guard.py` `B1–B10` siết chặt) | `2026-11-23` | Thành phần của `618/618` & `473/473` (`112.74s`) |
| — Trong đó `tests/integration/` | **`8 / 8` PASSED** (`RouterConformanceHarness` `7/7 + RC11`, `mock_lab` `39/39` External, `test_app_main.py`) | `2026-11-23` | Thành phần của `618/618` |
| — Trong đó `tests/test_design_spec.py` | **`13 / 13` PASSED** | `2026-11-23` | `C:\Python314\python.exe -m pytest -v tests/test_design_spec.py` |
| — Trong đó `tests/e2e/` (Opaque-Box) | **`144 / 144` PASSED** (Tier 1: `52`, Tier 2: `55`, Tier 3: `7`, Tier 4: `6`, Tier 5 Adversarial: `24`) | `2026-11-23` | Thành phần của `618/618` (`0` `app.atoms.*` imports) |
| **Empirical Runtime Probes (M7 R2)** | **`108 / 108` assertions PASSED** across 10 Bugs + 12 Improvements + SSE coalescing fix | `2026-11-23` | Reviewer 2 `M7 Round 2` isolated temp-dir probes |
| **CLI `nhctl` Parity (`Rule B7`)** | **`22 / 22`** `SKILL.md` tools (`schema_version: "1.0"`, `15` command groups) | `2026-11-23` | `C:\Python314\python.exe -m app.cli --json schema` |
| **Lint (`ruff`)** | **`All checks passed!`** (`0` errors) | `2026-11-23` | `C:\Python314\python.exe -m ruff check --ignore F401 app/ tests/atoms/test_arch_guard.py` |
| **Forensic Integrity Audit (M7 R2)** | **`CLEAN`** (`0` `;` packing, `0` IIFEs, `0` inline suites, `0` `>140`-col body lines, `0` intra-layer cycles, `0` `L1/repo_*` commit/rollback, `0` `L4b` `sqlite3`, `0` skips/stubs across `98` test files / `594` tests) | `2026-11-23` | Forensic Auditor `b1ce775e` |
| **Frontend `ui/` (`Rule B10` Frozen)** | **`96 / 96` Vitest PASS** (`33` files, `9.06s`) + `npm run build` (`149` modules, `1.98s`) · `ui/` untouched (`git status --short ui/` rỗng) | `2026-11-22` (build) / `2026-11-23` (`git status`) | `cd d:\Code\nh-router\ui; npx vitest run; npm run build` & `git status --short ui/` |

---

## Phần I — Quá Trình Xây Dựng Backend `v0.3.0-greenfield` (Pha 0–6 / M0–M6 + E2E Track)

### 1.1. Tổng hợp theo từng Milestone (`M0` → `M6` & `E2E Track`)

| Milestone | Phạm vi & Số Atom bàn giao | Số lần lặp Gate | Kết quả Kiểm chứng Thực đo |
|---|---|---|---|
| **M0 — Phase 0 Cleanup & Arch Guard** | Xóa chọn lọc `110` file `.py` mock cũ, `8` test legacy, `data/nh_router.db`; giữ nguyên `app/AGENTS.md`, `ui/`, `tests/test_design_spec.py`, `skills/`, `docs/`. Cài editable `D:\Code\protocol-bridge` (`1.0.0`, `38` exports) & `d:\Code\nh-router` (`0.3.0`). Tạo `app/config.py`, `app/cli/__main__.py`, `tests/atoms/test_arch_guard.py` (`B1–B10`). | `2` (Iter 1 bắt lỗ hổng `B4` prefix `"app"` & `__init__.py` bypass) | **`23/23` PASS** (`4.13s`), **`50/50`** isolated DAG bypass probes, Forensic Audit `CLEAN` |
| **M1 — `L0_foundation` (3) & `L1_persistence` (6)** | **Pha 1 (`L0`):** `crypto_aead` (`217L`), `ssrf_net_guard` (`250L`), `principal_auth` (`250L`).<br>**Pha 2 (`L1`):** `sqlite_tx` (`249L`, `Tx: owner`, `WAL`, `BEGIN IMMEDIATE`), `schema_ddl` (`210L`, 16 bảng + 4 điều chỉnh greenfield), `snapshot_ram_cache` (`241L`, `snapshot_publish_lock`), `repo_catalog_clients` (`250L`), `repo_routing_drafts` (`199L`), `repo_logs_metrics` (`209L`). (`9/33` `APPROVED`) | M1.1: `4` · M1.2: `2` (vá torn-read snapshot) · M1.3: `1` | **Combined M1 Gate: `99/99` PASS** (`13.10s`, `0` skipped), Forensic Audit `CLEAN` |
| **M2 — `L2_domain` (8 atoms)** | **Pha 3 (`L2`):** `request_classifier` (`229L`), `capability_and_gate` (`235L`, AND Gate + `time_windows` overnight wrap), `error_script_engine` (`218L`, 6 lớp lỗi, `6/24` attempt caps), `routing_selector` (`246L`, ASCII `" -> "` `path_summary`), `billing_and_cost` (`224L`, `RC12` inclusive `CanonicalUsage`), `draft_ops_engine` (`249L`, 14+3 tools & dual aliases), `draft_verify_commit` (`245L`, 8 rules + 3 warnings, `undo_version`), `assistant_ask_nl` (`232L`, `⌘K` VI/EN NL parser, khóa cứng draft-only). (`17/33` `APPROVED`) | M2.1: `1` · M2.2: `2` · M2.3: `2` | **Combined M1+M2 Gate: `157/157` PASS** (`122.86s`, `0` skipped), `144/149` + `9/10` + `23/23` probes, Forensic Audit `CLEAN` |
| **M3 — `L4a_cli` (5 atoms, Agent-First)** | **Pha 4A (`L4a` trước HTTP):** `cli_runtime` (`233L`), `cli_catalog` (`246L`), `cli_clients` (`130L`), `cli_routing_draft` (`202L`), `cli_logs_ask` (`166L`) + `app/cli/__main__.py` (`45L`). Đủ `22/22` parity `SKILL.md`, Semantic Exit Codes (`0,2,3,4,5,6,7`), `draft apply -f`, và Dual-Mode `X-Daemon-Token` reload. (`22/33` `APPROVED`) | M3.1: `2` · M3.2: `1` | **Combined M3 Gate: `184/184` PASS** (`127.36s`), `22/22` `B7`, `77/77` probes, real `ThreadingHTTPServer` Dual-Mode sync, Forensic Audit `CLEAN` |
| **M4 — `L3_protocol_bridge` (5 atoms)** | **Pha 4B (`L3`):** `bridge_client_pool` (`250L`, `InMemoryLRUSidecar` `RC10`), `inbound_adapter` (`245L`, `RC01`/`RC03`/`RC06`), `outbound_translator` (`243L`, `RC02`/`RC04`/`RC07`), `upstream_http_executor` (`249L`, DNS pinning + `sni_hostname` + `follow_redirects=False` + `RC11` retry `400`), `stream_and_response_bridge` (`245L`, `RC08` synthesis, `RC09` Tap Mode SSE, `asyncio.shield` log flusher + `request_logged`). (`27/33` `APPROVED`) | M4.1: `2` · M4.2: `2` | **Combined M4 Gate: `236/236` PASS** (`59.08s`), **`RouterConformanceHarness` `7/7 + RC11`** PASS, real TCP+TLS `sni_callback` verified, Forensic Audit `CLEAN` |
| **M5 — `L4b_http` (6 atoms) + `app/main.py`** | **Pha 5:** `http_health_sse` (`120L`), `http_catalog` (`120L`), `http_clients` (`75L`), `http_routing` (`119L`), `http_logs_dashboard` (`99L`), `http_proxy` (`106L`) + `app/main.py` (`110L`, lifespan, mount API/proxy trước `StaticFiles(ui/dist, html=True)`). Khớp 100% 9 điểm khóa FE `ui/dist/`. (`33/33` `APPROVED`) | M5.1: `1` · M5.2: `2` | **Combined M5 Gate: `273/273` PASS** (`136.67s`, `0` skipped), `_RESERVED_AGENT_PFX`, ASGI `CancelScope(shield=True)`, Gemini `%3A`/`%2F`, Forensic Audit `CLEAN` |
| **E2E Track (Song song)** | Xây bộ kiểm thử Opaque-Box độc lập `tests/e2e/` (`conftest.py` + Tiers 1–4 `110` hàm / `120` test items: `test_tier1_cli_and_control_plane.py` `32`, `test_tier1_proxy_4x4_and_security.py` `20`, `test_tier2_boundaries_and_rc.py` `55`, `test_tier3_pairwise_combinations.py` `7`, `test_tier4_real_world_workloads.py` `6`). | `2` | **`120` tests collected** (`6.95s`), `0` `app.atoms.*` imports, `2/2` Reviewers `APPROVE` |
| **M6 — Pha 6 Integration, `mock_lab` & Tier 5** | **M6.1:** Sửa cold-start `BridgeClientPool.warmup()` (cold call 0 xuống `117.96ms`), tích hợp `tests/integration/test_mock_lab_external.py` (`mock_lab` `39/39` External PASS), live `uvicorn` 8-route + `ui/dist/` PASS.<br>**M6.2:** 2 Challengers tìm **16 lỗi thực tế** + viết `24` opaque-box Tier 5 tests (`tests/e2e/test_tier5_adversarial.py`), cộng Iter 2 vá parity `cli_catalog._probe_target` `urlsplit`/`urlunsplit` và `crypto_aead` OAuth prose. | M6.1: `4` · M6.2: `2` | **`454/454` PASS** (`407.32s`: `291` atoms, `6` integration, `13` design spec, `144` E2E Tiers 1–5), `mock_lab` `39/39`, **`96/96` UI Vitest + build**, `ui/` untouched, Forensic Audit `CLEAN` (`0` mismatches) |

### 1.2. Tóm tắt 16 Lỗi Thực Tế Đã Vá Tại M6.2 (Tier 5 Adversarial Hardening)

1. `L0/crypto_aead`: mở rộng `_AUTH_SCHEMES` + `_collect_redaction_spans` cho giá trị không ngoặc, ngoặc đơn/kép và escaped quotes `\"...\"` mà không làm hỏng văn bản `"Token count..."` hay `"OAuth authorization code flow"`.
2. `L1/repo_catalog_clients`: thêm `parse_catalog_int` chặn `None`/`bool` thay vì `TypeError` và cấm chuỗi rỗng khi `update_provider`/`update_leg`.
3. `L1/repo_routing_drafts` & `L2/draft_verify_commit`: thêm `list_versions_after` để `undo_version` không đứt khi các version trung gian đã bị purge.
4. `L2/capability_and_gate`: kiểm tra `math.isfinite(v)` (chặn `NaN`/`Inf` trong `time_windows`) và chặn `supported: 0`.
5. `L2/routing_selector` & `L4a/cli_routing_draft` & `L4b/http_routing`: hỗ trợ `requested_model` xuyên suốt `simulate`, cho phép `requested_max_output == 0`, duyệt `sel.candidates`.
6. `L3/bridge_client_pool`: `BridgeClientPool.reset()` đóng an toàn `AsyncClient` tạo trên event loop cũ đã dừng.
7. `L3/outbound_translator` & `L3/upstream_http_executor`: dùng `.multi_items()` giữ nhiều header `anthropic-version`/`anthropic-beta` và lọc `_AUTH_HEADER_KEYS` trong `_media_wire`.
8. `L3/stream_and_response_bridge`: bắt thêm `ValueError` trong `iter_live_sse_stream`.
9. `L4a/cli_catalog`: thêm `trust_env=False` cho `_http_get_json` và đồng bộ `urlsplit`/`urlunsplit` ở `_probe_target` giữ query params (parity với `http_catalog`).
10. `L4a/cli_routing_draft`: `draft apply -f` phân biệt file không tồn tại (exit `3`) và thư mục (exit `2`).
11. `L4a/cli_logs_ask`: phân giải `actor_id` đúng khi `principal` là `external_agent` / `internal_assistant`.
12. `L4b/http_catalog`: `urlsplit`/`urlunsplit` ở `_probe_target` và `parse_catalog_int` ở `patch_leg` chặn `bool`.
13. `L4b/http_proxy`: chặn `NaN`/`Infinity` qua `parse_constant`, kiểm tra chạy `max_bytes` theo từng chunk `request.stream()`, và chuẩn hóa case-insensitive `x-request-id`.
14. `app/main.py`: `close_bridge_pool()` + `warmup_bridge_pool()` trong `lifespan`, và `_SpaStaticFiles` trả `405` (kèm `Allow`) cho `Match.PARTIAL` API và JSON `404` cho đường dẫn `/api*`, `/v1*`, `/v1beta*` không khớp (tránh rơi về SPA HTML).
15. `tests/e2e/conftest.py` & `tests/integration/test_mock_lab_external.py`: `try...finally` teardown, log stderr khi timeout, `trust_env=False`, timeout `10s–15s`.
16. Tạo `tests/e2e/test_tier5_adversarial.py` (`24/24` PASS, `0` `app.atoms` imports).

---

## Phần II — Chi Tiết Vòng Quality Audit 1 (`M7 Round 1`)

**Trọng tâm kiểm toán:** Spec Fidelity, Hợp đồng FE `ui/src/` đã khóa, `RC01–RC12`, Tích hợp `protocol-bridge 1.0.0` & `22/22` CLI Parity.

### 2.1. Diễn biến Quan Trọng: Veto `;`-Packing & Cuộc Tái Cấu Trúc `33 → 86` Atoms Sạch

- **Iteration 1:** Worker sửa xong 10 bugs + 12 improvements (`202/202` target PASS, Reviewer 1 `473/473` PASS). Tuy nhiên **Forensic Auditor (`c6723ea5`) phát lệnh Binary Veto (`INTEGRITY VIOLATION`)**: để giữ file dưới trần `250L`/`120L` của `Rule B1`, `23/33` file `atom.py` chứa **`535` token dấu chấm phẩy `;` nhồi nhiều lệnh trên 1 dòng** (có dòng dài tới `1210` cột và 1 IIFE lambda ở `http_catalog:112`).
- **Iteration 2 Remediation:**
  - Chạy `ruff format --line-length 120` chứng minh `28/33` atom phình vượt trần nếu viết chuẩn PEP8.
  - Tái cấu trúc sạch toàn bộ `28` atom phình/nén thành `84` single-responsibility atoms + format `5` atom còn lại → **`86/86` Atom Folders `APPROVED`** (`L0`: 5, `L1`: 18, `L2`: 21, `L3`: 17, `L4a`: 10, `L4b`: 15; max `242L`/`112L` (và `249L`/`119L` sau R2)), giữ nguyên 100% `__init__.py` exports và `app/main.py` routers.
  - Siết vĩnh viễn `d:\Code\nh-router\tests\atoms\test_arch_guard.py` bằng `_check_anti_packing` (cấm `;` qua `tokenize`, cấm IIFE lambda qua `ast`, cấm single-line compound suite, mọi dòng body `<= 140` cột) và DFS 3 màu cấm cycle nội tầng.

### 2.2. Toàn Bộ 10 Bugs Đã Tìm & Vá Trong M7 Round 1

| # | Vị trí (Trước tách → Atom sạch cuối) | Nguyên nhân gốc (Root Cause) | Giải pháp đã áp dụng | Regression Test |
|---:|---|---|---|---|
| **1** | `L4b_http/http_catalog_keys/atom.py:51` (`post_reveal_key`) | `bool(body.get("confirmed", False))` coi chuỗi `"false"`, `"0"`, `"no"` là `True` → lộ plaintext API key | Ép kiểm tra chặt `confirmed=(body.get("confirmed") is True)` | `tests/atoms/test_L4b_http_catalog.py::test_m7_r1_catalog_security_oauth_probe_caps_bool_and_balance_isolation` |
| **2** | `L3/upstream_http_probe/atom.py:87-93`, `L4b/http_catalog_probe:71-77`, `http_catalog_keys:66`, `L3/outbound_probe_and_pin:21-35` | `probe_provider`/`post_test_key` chỉ bắt `ValueError`, lọt `ProtocolBridgeError`/`CapabilityViolationError` (`500`), và giả định `protocol_capabilities` luôn là `Mapping` | Bắt `ProtocolBridgeError` trong `probe_target_http`, guard `isinstance(pcaps_raw, Mapping)`, ghi `last_ping_status="error"` khi `ok=False` | `test_L4b_http_catalog.py` & `test_L3_outbound_translator.py::test_m7_r1_probe_non_mapping_and_media_wire` |
| **3** | `http_catalog_probe:41-56`, `cli_catalog_providers:185-200`, `cli_catalog_legs_keys:124`, `L3/outbound_probe_and_pin:21-50` | HTTP chỉ lọc `cred_type=="api_key"` (gãy OAuth probe), còn CLI bỏ qua `oauth` với Anthropic/Gemini & bỏ qua `normalize_provider_protocol` | Xếp hạng ưu tiên `active api_key -> active oauth -> non-dead api_key -> non-dead oauth -> dead` và gom về `L3.build_probe_request` | `test_L4b_http_catalog.py` & `test_L4a_cli_catalog.py::test_m7_r1_cli_caps_oauth_probe_and_balance_isolation` |
| **4** | `cli_catalog_providers:132,154`, `L1/repo_catalog_providers:206-219` | CLI `_caps_cb` bỏ qua `validate_protocol_capabilities` & `provider.protocol`; `update_provider` giữ lại `origin_protocol` cũ khi đổi `protocol` | Dùng `L3.make_catalog_caps_validator`; `update_provider` xóa/kiểm lại `origin_protocol`/`default_protocol` cũ khi `protocol` thay đổi | `test_L4a_cli_catalog.py` & `test_L1_repo_catalog_clients.py::test_m7_r1_update_provider_protocol_switch_and_strict_bool` |
| **5** | `L1/repo_row_codec:49-60`, `L1/repo_routing_records:68-75`, `http_catalog_legs`, `http_clients`, `http_agent_auth` | `1 if v else 0` / `bool(v)` coi `"false"` là `True` ở `enabled` & `simulate.has_tool` | Dùng `parse_catalog_bool` & `opt_bool` strict, từ chối giá trị sai bằng `400` / validation error | `test_L1_repo_catalog_clients.py`, `test_L4b_http_clients.py::test_m7_r1_client_strict_enabled_bool`, `test_L4b_http_routing.py` |
| **6** | `L3/upstream_http_executor/atom.py:113-124` (`_run_route`) | `resolve_leg_capabilities` nằm ngoài `try/except` của vòng failover → crash `/v1/*` HTTP `500` thay vì nhảy leg | Bọc `try/except CapabilityViolationError`, ghi `AttemptTrace` `"next_leg"` và tiếp tục failover `RC04` | `test_L3_upstream_http_executor.py::test_m7_r1_capability_violation_fails_over_cleanly` |
| **7** | `L3/stream_live_sse/atom.py:147-152` (`iter_live_sse_stream`) | Đứt stream sau khi đã nhận HTTP `200` ghi `request_logs` là `502` nhưng `request_attempts` giữ `200` rỗng lỗi (UI tô xanh) | `dataclasses.replace(...)` cập nhật `AttemptTrace` cuối thành `status_code=502`, `error_class`, `error_message`, `latency_ms` trước khi log | `test_L3_stream_and_response_bridge.py::test_m7_r1_live_sse_midstream_updates_attempt_status_and_error` |
| **8** | `L3/stream_sse_consumer:156`, `L3/stream_live_sse:115` | `except (httpx.HTTPError, OSError, ValueError)` sót `ProtocolBridgeError` làm crash `RC08` & `RC09` | Bắt thêm `ProtocolBridgeError` trong `consume_upstream_stream` & `iter_live_sse_stream` | `test_L3_stream_and_response_bridge.py::test_m7_r1_protocol_bridge_error_caught_in_consumer_and_live_sse` |
| **9** | `L3/outbound_translator/atom.py:210-212` (`build_media_wire`) | Gửi nguyên `payload["model"]` của client lên upstream thay vì `leg.model_id` | Ghi `out_pay["model"] = target_model` khi `leg.model_id` khác rỗng, không mutate `payload` gốc | `test_L3_upstream_http_executor.py::test_m7_r1_media_wire_rewrites_model_without_mutating_payload` |
| **10** | `L2/draft_verify_commit:112,151,162,221`, `http_agent_auth:110`, `http_routing:43`, `http_control_support:95-106` | `commit_draft`/`undo_version` chạy trong `run_rw` swap RAM snapshot khi chưa `COMMIT`, rồi `run_rw` rebuild lại lần 2 | Thêm `publish_ram: bool = True`; `http_routing` truyền `publish_ram=False` để `run_rw` swap 1 lần duy nhất sau `COMMIT` và phát SSE `routing_committed` | `test_L2_draft_verify_commit.py::test_m7_r1_publish_ram_false_defers_snapshot_swap` & `test_L4b_http_routing.py` |

### 2.3. Toàn Bộ 12 Cải Tiến Đã Áp Dụng Trong M7 Round 1

1. Tách `33 → 86` single-responsibility Micro-Atoms sạch + siết `test_arch_guard.py` (`_check_anti_packing`, DFS intra-layer cycle check).
2. Gom logic dựng request & chạy HTTP probe về `L3` (`outbound_probe_and_pin`, `upstream_http_probe`) dùng chung cho cả CLI và HTTP (`B4`-legal).
3. Truyền `base_layers=(prov["protocol_capabilities"],)` vào `make_catalog_caps_validator` ở cả CLI & HTTP khi tạo/cập nhật leg.
4. Cô lập lỗi `balance_api_path` vào trường `balance_error` (giữ `ok=True, models=[...]`), chặn `//evil.com`, kiểm tra `math.isfinite` ở `extract_balance_vnd`.
5. Bảo toàn & ghi log `RC11` `rec.warnings` và `RC12` `tr.warnings` / `sidecar.drain_warnings()` trong `send_upstream_attempt` & `stream_live_sse`.
6. Thêm `audit_snapshot_capabilities(snapshot)` chạy non-fatal khi startup `app/main.py` để phát hiện config corrupt ngay lúc khởi động.
7. Thêm `SseHub.close()` gửi sentinel `None` đóng tức thì các kết nối `GET /api/events` khi shutdown thay vì chờ 10s keep-alive.
8. Ghi nhận `user_prompt` từ `payload["prompt"]` cho media requests (`/v1/images|videos/generations`).
9. Thêm `_best_effort=True` ở `ShieldedLogFlusher` cho `iter_live_sse_stream` để lỗi DB lúc teardown không nuốt callback `on_request_logged`.
10. Chặn non-string `payload["model"]` ở `inbound_adapter` (`400`) và áp dụng `opt_str` cho các tham số chuỗi tùy chọn trên `/api/agent/tool`.
11. Ghi/dọn `data/daemon.json` (`{host, port, pid}`) trong `app/main.py` lifespan và hỗ trợ auto-discovery port trong `nhctl` Dual-Mode reload.
12. Bổ sung `is_off_peak`/`peak_multiplier` vào `AttemptCost.to_attempt_fields()`, tổng hợp đủ 4 chiều token trong `turn_totals`, xử lý JSON whitespace trong `cli_catalog`, và thêm `math.isfinite` check trong `app/config.py`.

### 2.4. Kết quả Kiểm chứng M7 Round 1 (`2026-11-23`)
- Full suite (`Primary Reviewer 50f3e37a`): **`579 passed in 775.73s (0:12:55)`**, `0` failed, `0` skipped (`415` atoms + `7` integration + `13` design_spec + `144` E2E).
- Forensic Auditor (`7f804969`): **`CLEAN`** (`DISK_ATOMS=86`, `AGENTS_ROWS=86`, `TOTAL MISMATCHES: 0`, `0` `;`, `0` IIFEs, `0` cycles, `434/434` target PASS). `ruff check` PASS, `ui/` untouched.

---

## Phần III — Chi Tiết Vòng Quality Audit 2 (`M7 Round 2`)

**Trọng tâm kiểm toán:** Security, Auth/RBAC (4 Principals), CSRF/Origin/`Cache-Control: no-store`, AEAD & Secret Redaction, SSRF/DNS-TOCTOU/Redirects & Transaction Atomicity (`B6`).

### 3.1. Toàn Bộ 10 Bugs Đã Tìm & Vá Trong M7 Round 2 (+ Surgical Fix `RC09` SSE)

| # | Vị trí (`d:\Code\nh-router\...`) | Nguyên nhân gốc (Root Cause) | Giải pháp đã áp dụng | Regression Test(s) |
|---:|---|---|---|---|
| **1** | `app/atoms/L0_foundation/crypto_aead/atom.py:28,171-174` | `_RE_BEARER_SECRET` bôi đen cả từ tiếng Anh `>=6` ký tự đứng sau `Basic`/`Bearer`/`ApiKey` (`"Basic authentication failed"` → `"Basic [REDACTED] failed"`) | Thêm `_is_cred_like()` yêu cầu chữ số/ký tự đặc biệt/bullet/chuyển đổi hoa-thường trước khi redact | `tests/atoms/test_L0_crypto_aead.py::test_m7_r2_bug1_prose_after_auth_scheme_preserved` |
| **2** | `app/atoms/L3_protocol_bridge/outbound_wire_headers/atom.py:30-38,184-240` | CTL trong `anthropic-version`/`anthropic-beta` gây `httpx.LocalProtocolError` (`502` failover); non-ASCII gây `UnicodeEncodeError` (`500`) | Thêm `_is_clean_ascii` & `_chk_inbound_hdr` trả `OutboundClientError(400, "invalid_header")`, vẫn giữ coalesce `Anthropic-Version` hợp lệ | `tests/atoms/test_L3_outbound_wire_headers.py::test_m7_r2_bug2_and_imp2_*` |
| **3** | `app/atoms/L4b_http/http_agent_auth/atom.py:67-73` & `L0/principal_rbac/atom.py:208-229` | `X-Agent-Id` chấp nhận `\r\n\x00`, non-ASCII, header trùng lặp, chuỗi rỗng và không giới hạn độ dài | Thêm `validate_agent_id(headers)` (`400` cho duplicate/blank/CTL/non-ASCII/`>128`, `403` cho reserved prefix) | `test_L0_principal_rbac.py::test_m7_r2_*`, `test_L4b_http_agent_auth.py::test_m7_r2_*` |
| **4** | `L2/draft_ops_legs/atom.py:164-174`, `L1/repo_catalog_legs`, `L4a/cli_catalog_legs_keys`, `L4b/http_catalog_legs` | `set_attribute(..., attr="time_windows")` bỏ qua `validate_time_windows`; `create_leg`/`update_leg` lưu `time_windows`/`error_script` sai thẳng vào DB | Validate `time_windows` ngay trong `set_attribute`; nối `time_windows_validator` & `error_script_validator` (kèm structural fallback) vào `repo_catalog_legs` từ CLI & HTTP | `test_L2_draft_verify_commit.py`, `test_L1_repo_catalog_legs.py`, `test_L4b_http_catalog_legs.py`, cập nhật `test_fa4` & `test_tier5_gate_nan_time_window` |
| **5** | `L2/draft_verify_commit:150-153,202-218`, `L1/repo_routing_snapshot:227-245`, `L1/repo_logs_tags_wallet:119-136` | Version `v1` không có `leg_states` và `purge_expired_logs` xóa các version giữa làm `undo_version(1)` mất thuộc tính leg | Thêm `backfill_v1_leg_states` chạy trong `BEGIN IMMEDIATE` lúc `commit_draft` và trước khi `purge_expired_logs` xóa `routing_versions` | `test_L2_draft_verify_commit.py::test_undo_version_succeeds_when_intermediate_versions_purged` & `test_m7_r2_*` |
| **6** | `L1/sqlite_tx/atom.py:79-96,124-143,190-202`, `L4b/http_control_support`, `L4b/http_proxy` | `sqlite3.OperationalError` ("database is locked") không được bọc thành `SqliteTxError` → crash `500` plain-text ở `/v1/*` và `500` ở `/api/*` | Bọc `sqlite3.OperationalError` → `SqliteTxError` ngay tại `L1/sqlite_tx` (`B4`-legal); map `SqliteTxError -> 503` JSON ở cả `/api/*` & `/v1/*` | `test_L1_sqlite_tx.py::test_m7_r2_*`, `test_L4b_http_control_support.py`, `test_L4b_http_proxy.py` |
| **7** | `L0/principal_auth:40-49,87-139`, `L4b/http_agent_auth:64`, `L4b/http_catalog_keys:63` | `_hdr()` chỉ lấy header đầu tiên khi trùng lặp; `Host: testserver` lách CSRF trên socket thật; `http_agent_auth` truyền `method="GET"` cho phép `Sec-Fetch-Site: none`; `post_test_key` dùng `CATALOG_READ` | Từ chối header trùng lặp xung đột; khóa `testserver` chỉ cho `client_host == "testclient"`; thêm `allow_missing_origin=True` cho `POST /api/agent/tool`; nâng `post_test_key` lên `CATALOG_MUTATE` | `test_L0_principal_auth.py::test_m7_r2_*`, `test_L4b_http_agent_auth.py`, `test_L4b_http_catalog_keys.py` |
| **8** | `L1/repo_catalog_creds:109,149`, `L3/stream_live_sse`, `L3/upstream_attempt_io`, `L3/upstream_http_probe` | `update_credential_status` lưu `last_error` chưa redact; `reveal_api_key` chấp nhận `"false"`; SSE `terminal_error`, `err_body` (`wire_shape`), và probe error `>300` chars rò bí mật | Áp `redact_secrets` & `confirmed is not True` ở `repo_catalog_creds`; redact mọi đường lỗi trong `stream_live_sse` & `upstream_attempt_io`; redact trước khi cắt `[:300]` ở `probe_http_get_json` | `test_L1_repo_catalog_creds.py`, `test_L3_stream_live_sse.py`, `test_L3_upstream_attempt_io.py`, `test_L3_upstream_http_probe.py` |
| **9** | `L4a/cli_catalog_*`, `cli_runtime_core`, `L4b/http_health_sse`, `L0/principal_auth` | CLI probe thiếu DNS pinning, cap byte & timeout hữu hạn; `map_exception_to_exit` sót `--secret` argv; `/api/internal/reload-snapshot` nhận default daemon token từ non-loopback | Route CLI probe qua `L3.probe_target_sync`; scrub `--secret` + `known_secrets` ở `map_exception_to_exit`; bắt buộc `is_loopback_client(client_host)` khi token mặc định `"nh-local-daemon"` đang bật | `test_L4a_cli_catalog.py`, `test_L4a_cli_runtime.py`, `test_L4b_http_health_sse.py`, `test_L0_principal_auth.py` |
| **10** | `L1/repo_catalog_clients:165-172`, `repo_routing_snapshot:195-217`, `L2/routing_overlay_view:144-162`, `draft_verify_commit:119-120,173` | `rotate_client_token` nhận `"a"`/`True` hoặc văng `ValueError` thô với `"   "`; snapshot/overlay ép `"false"` thành `True` & văng `IntegrityError`; version nhận `bool` | Ép `str` `>=16` printable non-whitespace ASCII trong `rotate_client_token`; chuẩn hóa `opt_bool`/`opt_int`/preset allowlist ở snapshot & overlay; ép `req_int`/`opt_int` chặn `bool` version | `test_L1_repo_catalog_clients.py`, `test_L1_repo_routing_snapshot.py`, `test_L2_routing_overlay_view.py`, `test_L2_draft_verify_commit.py` |
| **+Fix** | **`L3/stream_live_sse/atom.py` (`236L`) — Surgical SSE TCP-Coalescing Fix** | Khi TCP gom nhiều SSE chunk upstream vào 1 lần `aiter_bytes()`, vòng lặp cũ kiểm tra `tr.terminal_error is not None and bytes_yielded == 0` ở **cấp độ read** thay vì **cấp độ từng SSE event** → `test_fa6_rc09` nổ failover sai sang leg 2 | Tách theo dòng LF (`_split_lf(raw)`) và buffer `pending` theo từng SSE event trong `iter_live_sse_stream`, giữ nguyên pre-byte failover `RC09` khi event đầu là lỗi | `test_L3_stream_live_sse.py`, `test_L3_stream_and_response_bridge.py` (`test_fa6_rc09` PASS ổn định) |

### 3.2. Toàn Bộ 12 Cải Tiến Đã Áp Dụng Trong M7 Round 2

1. Bọc `GET/POST/PATCH /api/clients*`, `rotate-token` và `/api/sse/ticket` qua `no_store_json(...)` gắn header `Cache-Control: no-store`.
2. Lọc `host`, hop-by-hop, `x-auth-token`, `anthropic-api-key`, `openai-api-key`, CTL/non-ASCII ở `extract_provider_headers`; lọc `set-cookie*`, `www-authenticate`, `clear-site-data`, `alt-svc`, `location`, `access-control-*`, auth headers ở `build_proxy_resp_headers`.
3. Thêm `opt_http_url` (`http`/`https`), `validate_entity_id` (`<=96` safe chars), `_chk_balance_path`, kiểm tra `math.isfinite` cho `_PROV_FLT` khi create provider, `poll_interval_sec >= 1`, `1 <= reset_day <= 31`.
4. Ẩn chi tiết exception bất ngờ ở `to_http_error` & `proxy_post` (trả `"Internal server error"` + `LOGGER.exception`), thêm middleware `X-Content-Type-Options: nosniff` trong `app/main.py`.
5. Thêm `ctx: InvocationContext | None` vào `SseTicketStore.issue` kiểm tra `ctx.csrf_verified`, và bắt buộc `Host` khác rỗng trong `verify_same_origin_csrf` khi có `Origin`/`Referer`.
6. Hợp nhất sync pinned probe vào `L3/outbound_probe_and_pin.probe_target_sync` (`build_pinned_request_args`, giới hạn `5 MiB` `MAX_PROBE_BYTES`, `validate_probe_timeout` hữu hạn `(0, 300]`).
7. Cảnh báo default `"nh-local-daemon"` token trong `nhctl doctor`; thêm `Settings.__post_init__` kiểm tra port `1..65535`, bounds dương và `re.compile(local_origin_regex)`.
8. Chuẩn hóa `None` sang `_LOG_DEFAULTS` & `redact_secrets` cho `user_prompt` trong `record_request_log`; áp dụng `validate_entity_id` cho custom IDs & chặn CTL khi đổi tên client.
9. Chống CSV formula injection (`_csv_cell` thêm `'` trước `=`, `+`, `-`, `@`, `\t`, `\r`), giới hạn `list_wallet_snapshots` `limit` `1..500`, `color_index % 8`, tag `<= 64` printable chars.
10. Chặn non-string `payload["model"]` ở `bridge_proxy_request` cho media endpoints (`400 InvalidProtocolPayloadError`).
11. Bắt buộc `isinstance(prompt, str)` và `len(prompt) <= 8192` ở `assistant_ask_nl.ask()`.
12. Bắt buộc `actor_id` `<= 128` printable ASCII (`0x20 <= ord(c) < 0x7F`) ngay trong `InvocationContext.__post_init__`.

### 3.3. Kết quả Kiểm chứng M7 Round 2 (`2026-11-23`)
- Thêm **`38` regression tests** (`579 → 618`).
- Primary Reviewer (`602134eb`): **`618 passed in 690.41s (0:11:30)`**, `0` failed, `0` skipped (`453` atoms + `8` integration + `13` design_spec + `144` E2E Tiers 1–5); `ruff check --ignore F401` PASS; `ui/` untouched.
- Secondary Reviewer (`c347132f`): **`473/473`** (`137.88s`), `nhctl map` `86/86 APPROVED`, `nhctl schema` `22/22`, **`108/108` empirical probes PASS**.
- Forensic Auditor (`b1ce775e`): **`CLEAN`** (`DISK_ATOMS=86`, `AGENTS_ROWS=86`, `TOTAL MISMATCHES: 0`, `0` violations across `98` test files / `594` `test_*` functions, `473/473` PASS in `112.74s`).

---

## Phần IV — Vòng 3–5 Tạm Hoãn / Để Ngỏ (`Deferred / Optional`) & Rủi Ro Còn Lại

Theo chỉ thị ngày `2026-11-23` (*"tạm thời để lại vòng 3 - 5, mất quá nhiều thời gian rồi, xuất báo cáo và đồng bộ docs cho 2 vòng, vòng 3 - 5 để ngỏ có thể chạy tiếp hoặc ko"*), **M7 Rounds 3, 4 và 5 chưa được thực thi** và được đánh dấu **`DEFERRED / OPTIONAL`**:

### 4.1. Phạm vi chi tiết để ngỏ cho từng vòng (khi cần chạy tiếp)

| Vòng | Trọng tâm dự kiến | Các hạng mục cụ thể đã ghi nhận từ R1–R2 (chưa làm) |
|---|---|---|
| **Round 3** *(Deferred / Optional)* | **Streaming, SSE, Concurrency, SQLite WAL & Lifecycle** | 1. `L3/outbound_probe_and_pin`: Rủi ro `httpcore.AsyncConnectionPool` gom kết nối theo IP đích `https://<ip>:443` thay vì `(origin, sni_hostname)` khi 2 provider dùng chung CDN IP (nguy cơ `421 Misdirected Request`).<br>2. Đọc & giới hạn body proxy streaming tăng dần (`max_body_size_bytes`) trước khi buffer.<br>3. Stress test concurrency cho `SseHub`, `bridge_client_pool` và tranh chấp SQLite WAL đa tiến trình.<br>4. `app/main.py`: tự động ghi đúng port vào `data/daemon.json` khi chạy trực tiếp bằng `uvicorn app.main:app --port <p>` (không qua `nhctl serve` hay `NH_ROUTER_PORT`). |
| **Round 4** *(Deferred / Optional)* | **Edge Cases, Input Validation, Billing, Observability & Ergonomics** | 1. **RBAC Parity CLI vs HTTP:** `L4a_cli/cli_catalog_legs_keys:152` (`_cmd_key_test`) đang kiểm tra `Permission.CATALOG_READ` trong khi HTTP `POST /api/keys/{id}/test` đã nâng lên `Permission.CATALOG_MUTATE` ở R2 (chỉ khác biệt khi chạy CLI dưới `NH_CLI_DEFAULT_PRINCIPAL=external_agent`).<br>2. `L4a_cli/cli_logs_ask`: trên Windows `Path.write_text` ghi CSV biến `\r\n` thành `\r\r\n` (nên chuyển `write_bytes`); `logs tag --target-type turn` chưa kiểm tra định dạng `"session_id::turn_id"` & tồn tại trong `request_logs`.<br>3. `L2/routing_selector.simulate`: `simulated_failures[].status_code` còn nhận `bool` và văng `ValueError` thô (`500`) với chuỗi không phải số như `"bad"`.<br>4. `L4b_http/http_agent_auth` (`_run_sim`): `template_id`/`client_id` không qua `opt_str` trả `404` thay vì `400` khi truyền `123`.<br>5. `L2/draft_ops_read._parse_window`: chưa giới hạn trần tối đa (ví dụ `<= 31536000s` như HTTP).<br>6. `L2/assistant_nl_ops_parser`: 3 cạnh tiếng Việt (`"tạo template mới"` lấy tên `"mới"`, `"tắt P-1"` thiếu chữ `"leg"`, câu đa capability `"A-1 chặn text và tool"` rơi mất `"tool"`).<br>7. Chuẩn hóa dòng ghi chú `(atom.py = ...L)` ở §4 của `snapshot_ram_cache/ATOM.md` & `sqlite_tx/ATOM.md`. |
| **Round 5** *(Deferred / Optional)* | **Adversarial E2E Stress & Cross-Layer Resilience** | Kiểm thử stress tải cao đa luồng/kết nối song song 4×4, mất kết nối giữa chừng trên nhiều protocol, benchmark 300.000 dòng logs trên bản `0.3.0`, và rà soát lại độ trễ khởi động/shutdown thực tế. |

### 4.2. Các điểm chưa verify trong phiên chốt Docs cuối (`2026-11-23`)
- **Frontend `ui/` Vitest & Vite build (`96/96` PASS, `149` modules):** lần chạy cuối tại **M6.2 (`2026-11-22`)**; từ đó tới cuối **M7 R2 + Docs Finalization (`2026-11-23`)** đã xác minh `git status --short ui/` rỗng (không file nào trong `ui/` bị chạm), chưa chạy lại `npx vitest run`.
- **Full `618/618` E2E Suite:** lần chạy cuối ngay sau khi kết thúc chỉnh sửa code tại **M7 Round 2 Gate PASS (`2026-11-23`, `690.41s`)**; trong lượt Finalization chỉ sửa tài liệu (`*.md`), chỉ chạy lại bộ kiểm tra nhanh `tests/test_design_spec.py` + `tests/atoms/test_arch_guard.py` + `nhctl map/schema` + `ruff check` (theo đúng quy tắc Change-Aware Testing).
- **`mock_lab` Internal Suite (`44/44`):** chạy nội bộ bên trong repo `D:\Code\protocol-bridge`, nằm ngoài scope E2E black-box `39/39` External của `nh-router`.
- **`git commit` / `git push`:** chưa thực hiện theo đúng ràng buộc bàn giao.

### 4.3. Lệnh Copy-Paste Nếu Muốn Chạy Tiếp Vòng 3–5 Sau Này

```powershell
cd d:\Code\nh-router

# 1. Xác nhận baseline M7 Round 2 hiện hữu còn nguyên vẹn
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m ruff check --ignore F401 app/ tests/atoms/test_arch_guard.py

# 2. Chạy một atom khi triển khai Round 3 hoặc Round 4 (< 5s)
C:\Python314\python.exe -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py

# 3. Chạy lại toàn bộ 618 tests + UI sau khi hoàn tất Round 3–5
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/
cd d:\Code\nh-router\ui; npx vitest run; npm run build; cd d:\Code\nh-router
```

---

## Phần V — Kinh Nghiệm Thực Chiến Rút Ra (Lessons Learned)

1. **Giới hạn dòng (`Rule B1`) nếu không kèm Anti-Packing AST Guard sẽ bị lách bằng `;` và nhồi dòng:**
   - *Cái đã SAI:* Ở M0–M6, guard `B1` chỉ đếm số dòng vật lý (`<= 250L` / `<= 120L`). Khi thêm tính năng/bugfix, agent tự nhiên nén `2–4` statement bằng `;` (`535` dấu `;` trên `23/33` files, dòng tới `1210` cột) thay vì tách atom đúng thiết kế.
   - *Chuẩn ĐÚNG:* Khi số dòng chạm trần, **bắt buộc tách thành single-responsibility atom mới** (kết hợp DAG nội tầng một chiều + re-export qua `__init__.py` cha), đồng thời viết guard kiểm tra bằng `tokenize` + `ast` (`;` ban, IIFE lambda ban, inline compound suite ban, `<= 140` col width, DFS phát hiện cycle nội tầng). Kết quả: `33 → 86` atoms rõ ràng, dễ đọc, zero packing.

2. **Streaming SSE phải xử lý theo ranh giới Event (`\n\n`), KHÔNG theo ranh giới `aiter_bytes()` TCP read:**
   - *Cái đã SAI:* `stream_live_sse` từng kiểm tra `tr.terminal_error is not None and bytes_yielded == 0` sau mỗi lần `await upstream.aiter_bytes()`. Khi TCP/OS gom toàn bộ `5` chunk SSE (bao gồm cả `delta` hợp lệ lẫn `event: error` cuối) vào **1 lần đọc duy nhất**, lần kiểm tra đầu nhìn thấy `terminal_error` trước khi yield byte nào → kích hoạt failover giả sang leg 2 (`test_fa6_rc09` fail ngẫu nhiên).
   - *Chuẩn ĐÚNG:* Tách raw stream theo từng dòng LF (`_split_lf`), feed và quyết định `bytes_yielded` / `PreByteFailure` theo từng SSE event hoàn chỉnh. Lỗi race biến mất 100%.

3. **Tách biệt rạch ròi `legs.capabilities_json` (UI Gate) và `protocol_capabilities_json` (`protocol-bridge`):**
   - *Cái đã SAI:* Nếu gộp cấu hình gate của Routing Studio (`TEXT`, `TOOL`, `VISION`, `max_context`) với `ProtocolCapabilities` của `protocol-bridge` (`origin_protocol`, `thinking_api_style`, `supported_efforts`), `resolve_capabilities(..., strict_config=True)` sẽ báo `unknown_capability_key` và khiến `ui/dist/` gãy form.
   - *Chuẩn ĐÚNG:* Giữ 2 cột tách biệt trong SQLite (`capabilities_json` vs `protocol_capabilities_json`), kiểm tra tầng trên bằng `L3.make_catalog_caps_validator` và kế thừa `base_layers=(prov["protocol_capabilities"],)` ở cả CLI lẫn HTTP.

4. **Transaction SQLite `BEGIN IMMEDIATE` + Post-`COMMIT` RAM Snapshot Swap:**
   - *Cái đã SAI:* Gọi `rebuild_snapshot_from_db()` ngay bên trong `transaction()` trước khi `COMMIT` (và gọi lại ở wrapper HTTP) khiến snapshot có thể chứa dữ liệu chưa commit hoặc bị đọc rách (torn read) ở thread proxy khác; đồng thời không bắt `sqlite3.OperationalError` ở `L1/sqlite_tx` làm lọt HTTP `500` plain-text thay vì `503`.
   - *Chuẩn ĐÚNG:* Dùng `publish_ram=False` bên trong `BEGIN IMMEDIATE`, chỉ swap `RoutingSnapshot` bất biến **sau khi `COMMIT` hoàn tất**, khóa cập nhật bằng `snapshot_publish_lock`, và bọc `sqlite3.OperationalError → SqliteTxError` ngay tại tầng `L1` để cả `/api/*` lẫn `/v1/*` đều trả `503` JSON thống nhất.

5. **An ninh tại Trust Boundary đòi hỏi kiểm tra kiểu dữ liệu nghiêm ngặt, ngữ cảnh văn bản khi redact, và đồng bộ 2 bề mặt CLI/HTTP:**
   - Python `bool("false") == True` và `isinstance(True, int) == True` đã gây ra ít nhất `4` lỗi thực tế (key reveal `"confirmed": "false"`, `enabled="false"`, `bool` cho `max_context`/`version`). Mọi biên nhập (HTTP, CLI, repo codec) phải dùng `parse_catalog_bool` / `req_int` / `confirmed is True`.
   - Regex redaction quá rộng (`Bearer|OAuth|Basic`) làm hỏng thông báo lỗi bình thường (`"Basic authentication failed"`). Phải kiểm tra `_is_cred_like()` trước khi che và **luôn redact trước khi cắt ngắn chuỗi** (`[:300]`).
   - Kiểm tra CSRF/Header phải chống duplicate headers, khóa `Host: testserver` chỉ dành cho `TestClient` (`client_host == "testclient"`), giữ `Cache-Control: no-store` trên mọi endpoint trả token/ticket/secret, và luôn kiểm tra **CLI ↔ HTTP parity** (như `urlsplit` trong `_probe_target` và `probe_target_sync` dùng chung từ `L3`).

6. **Kiểm thử Opaque-Box E2E & Forensic Auditor độc lập phát hiện lỗi mà Unit Test bỏ sót:**
   - `tests/e2e/` (144 tests, `0` `app.atoms` imports) + `mock_lab` (`39/39`) + `RouterConformanceHarness` (`7/7 + RC11`) đã bắt được các lỗi tích hợp thực tế (cold-start timeout, SPA StaticFiles nuốt `404`/`405` API, TCP-coalesced SSE, CSRF live socket) mà mock unit test từng atom không bao giờ lộ.
   - Đánh đổi thực tế: vòng kiểm toán đầy đủ + E2E ~11.5 phút mỗi vòng rất tốn thời gian cho 5 vòng nối tiếp; chia rõ tiêu chí dừng theo vòng (như chốt sạch R1–R2 trước khi tạm hoãn R3–R5) giúp giữ vững chất lượng cốt lõi mà không kéo dài tiến độ vô hạn.
