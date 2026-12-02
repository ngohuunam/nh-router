# ANTIGRAVITY-BYOM-IMPLEMENTATION-PLAN — Kế Hoạch Triển Khai Antigravity BYOM, ChatGPT Codex OAuth & Local LLM (`nh-router`)

> **Version:** `v0.6.0` (nền hiện tại: `nh-router v0.5.22-greenfield`, `130` Atom Folders `APPROVED` + `protocol-bridge v1.0.0`)
> **Status:** `PROPOSED / READY_FOR_P0` (khởi tạo `2026-12-02`, **CHƯA** triển khai code)
> **Date:** `2026-12-02`
> **Companion Specification (Authoritative):** `d:\Code\nh-router\docs\backend\ANTIGRAVITY-BYOM-SPEC.md`
> **Architecture Guards:** `d:\Code\nh-router\AGENTS.md`, `d:\Code\nh-router\app\AGENTS.md`, `d:\Code\nh-router\ui\AGENTS.md`, `d:\Code\nh-router\docs\backend\ATOM-DEV-GUIDE.md`, `d:\Code\nh-router\tests\atoms\test_arch_guard.py` (`B1–B10`)

---

## Mục Lục Nhanh (Dành cho AI Agent)
1. [§1. Lộ trình Triển khai 6 Pha (`P0–P5`) & Lệnh Kiểm Chứng Copy-Paste](#1-lộ-trình-triển-khai-6-pha-p0p5--lệnh-kiểm-chứng-copy-paste)
2. [§2. Phân rã Micro-Atom Chi Tiết (`B1–B10`, `L1`–`L4b`, `app/main.py`, `ui/`)](#2-phân-rã-micro-atom-chi-tiết-b1b10-l1l4b-appmainpy-ui)
3. [§3. Kế hoạch TDD, Schema Guard & E2E Tests](#3-kế-hoạch-tdd-schema-guard--e2e-tests)
4. [§4. Điều kiện Dừng, Dấu hiệu Hỏng & Ma trận Rủi ro](#4-điều-kiện-dừng-dấu-hiệu-hỏng--ma-trận-rủi-ro)
5. [§5. Mục "Chưa làm / Chưa verify" (Baseline `2026-12-02`)](#5-mục-chưa-làm--chưa-verify-baseline-2026-12-02)

---

## 1. Lộ trình Triển khai 6 Pha (`P0–P5`) & Lệnh Kiểm Chứng Copy-Paste

Mọi atom Backend tuân thủ chu trình TDD 5 bước (`SPECIFIED` → `TEST_RED` → `IMPLEMENTED` → `TEST_GREEN` → `APPROVED`), cấu trúc 3 file/folder (`ATOM.md`, `__init__.py`, `atom.py`), DAG 1 chiều 6 lớp (`L0 ← L1 ← L2 ← L3/L4a ← L4b ← app/main.py`), trần `<= 250L` (`L0–L4a`) và `<= 120L` (`L4b`), tối đa `140` cột/dòng, zero `;` packing (`Rule B1–B9`). Trong suốt `P0–P4`, giữ nguyên `ui/` sạch để pass `Rule B10`; chỉ mở khóa `ui/` ở `P5`.

| Pha | Tên Pha & Mục tiêu | Atoms Mới (`app/atoms/...`) | Atoms / Modules Sửa Đổi | Gate Hoàn tất Pha |
|---|---|---|---|---|
| **P0** | **Schema SQLite, Migration & RAM Snapshot** (`L1`) | `L1_persistence/repo_antigravity_settings` | `schema_chain_ddl`, `schema_statements`, `schema_ddl`, `snapshot_records`, `snapshot_ram_cache`, `repo_catalog_legs`, `repo_catalog_creds`, `repo_catalog_policy` | `EXPECTED_TABLES` (`20 → 21`), `DDL_STATEMENTS` (`44 → 45`), `_GREENFIELD_COLUMN_MIGRATIONS` (`33 → 35`); seed `cli-antigravity-byom` idempotent; validation `antigravity_config.alias` duy nhất & `LEG_CREDENTIALS_TARGET_COLS` đồng bộ `oauth_meta_json`; `test_L1_*.py` + `test_arch_guard.py` PASS. |
| **P1** | **CloudCode/AICode Proxy, Gemini Wire Safety & `:countTokens`** (`L3` + `L4b` + `app/main.py`) | `L3_protocol_bridge/gemini_replay_cache`, `L3_protocol_bridge/cloudcode_catalog_injector`, `L3_protocol_bridge/cloudcode_proxy_upstream`, `L4b_http/http_cloudcode_proxy` | `inbound_adapter` (tách `@<effort>`), `routing_candidate_picker` (khớp `antigravity_config.alias` & `gemini-pro-orchestrator`), `http_proxy` (`:countTokens`, `GET /v1beta/models`), `http_proxy_path_adapter` (cho phép `:countTokens`), `app/main.py` | 3 metadata endpoints inject đúng `byom/*` & `orchestrator-model-roles` + `--unlock-orchestrator`; traffic gốc đi passthrough chỉ gỡ synthetic signature legacy; Gemini wire luôn phát `PLACEHOLDER_THOUGHT_SIGNATURE` base64; `:countTokens` trả `200 {"totalTokens": N}` local; `test_arch_guard.py` PASS. |
| **P2** | **Antigravity 3-Surface Sync (`App 2.0`, `IDE`, `CLI`)** (`L2` + `L4a` + `L4b` + `app/main.py`) | `L2_domain/antigravity_jsonc_merge`, `L2_domain/antigravity_surface_sync`, `L4a_cli/cli_antigravity`, `L4b_http/http_antigravity` | `cli_runtime` (đăng ký `cli_antigravity`), `cli_catalog_legs_keys` (`--antigravity-json`), `http_catalog_legs` (truyền `antigravity_config`), `app/main.py` | `ApplySync` / `RemoveSync` byte-idempotent + `settings_changed` chính xác + backup `.nh-router.bak` + `codeiumDev.disableOneLS: true` cho IDE; CLI `nhctl antigravity status|sync|unsync --json` & REST `/api/antigravity/*` PASS; `cli_routing_draft` giữ nguyên 22 tools. |
| **P3** | **ChatGPT Codex OAuth Pool & Live Quota** (`L3` + `L4a` + `L4b` + `app/main.py`) | `L3_protocol_bridge/codex_oauth_flow`, `L3_protocol_bridge/codex_token_refresh`, `L3_protocol_bridge/codex_quota_client`, `L4a_cli/cli_oauth_chatgpt`, `L4b_http/http_oauth_chatgpt` | `cli_runtime`, `outbound_translator` / `outbound_wire_headers` (Codex headers & Responses payload adapter + 401 refresh hook), `upstream_attempt_io` (`oauth_meta`), `app/main.py` | PKCE S256 non-blocking login + polling, import `~/.codex/auth.json` (chặn symlink / file > 1MB), singleflight refresh + retry 401 1 lần, live quota `/backend-api/wham/usage` cache 60s, Codex SSE/non-stream translation PASS. |
| **P4** | **Local LLM Auto-Detect & `auth_optional`** (`L3` + `L4a` + `L4b`) | `L3_protocol_bridge/local_llm_detector` | `routing_overlay_view` (synthetic cred khi `auth_optional=true`), `outbound_wire_headers`, `outbound_translator`, `outbound_probe_and_pin`, `cli_catalog_providers` (`detect-local`), `http_catalog_probe` (`POST /api/catalog/detect-local`) | Quét song song `:11434` / `:1234` / `:8000` / `:8080` trong `<= 1.5s`; thêm nhanh provider Ollama/LM Studio/vLLM/llama.cpp không cần API key; probe/chat qua local provider PASS. |
| **P5** | **Web UI Management + Version Bump `v0.6.0` + Full Verification** (`ui/` + docs + root) | `ui/src/components/clients/antigravity-sync-card/` (`spec.md`, `nh-antigravity-sync-card.ts`, `nh-antigravity-sync-card.styles.ts`, `index.ts`) | `ui/src/screens/screen-clients.ts`, `ui/src/screens/screen-providers.ts`, `ui/src/screens/screen-providers-dialogs.ts`, `ui/src/components/providers/oauth-row/`, `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md` | `<nh-antigravity-sync-card>` đạt 6 bước Atom-by-Atom (Light DOM + Vitest + Playwright); form Provider/Leg có `auth_optional`, `antigravity_config`, `Detect Local`, `ChatGPT OAuth` + quota bars; `npm run build`, `vitest`, `pytest` full suite PASS `100%`; version `0.6.0` đồng bộ mọi nơi. |

### Lệnh Kiểm Chứng Copy-Paste Theo Pha (`PowerShell`, `cwd = d:\Code\nh-router`)

```powershell
# Pha P0 — Schema 21 bảng, Migrations, Snapshot & Antigravity Settings Repo
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_statements.py tests/atoms/test_L1_schema_ddl.py tests/atoms/test_L1_snapshot_records.py tests/atoms/test_L1_snapshot_ram_cache.py tests/atoms/test_L1_repo_catalog_legs.py tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L1_repo_antigravity_settings.py tests/atoms/test_arch_guard.py

# Pha P1 — CloudCode/AICode Interception, Gemini ReplayCache & :countTokens
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_gemini_replay_cache.py tests/atoms/test_L3_cloudcode_catalog_injector.py tests/atoms/test_L3_cloudcode_proxy_upstream.py tests/atoms/test_L3_inbound_adapter.py tests/atoms/test_L2_routing_candidate_picker.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_proxy_path_adapter.py tests/atoms/test_arch_guard.py

# Pha P2 — Antigravity 3-Surface Sync (App 2.0 / IDE / CLI)
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_antigravity_jsonc_merge.py tests/atoms/test_L2_antigravity_surface_sync.py tests/atoms/test_L4a_cli_antigravity.py tests/atoms/test_L4b_http_antigravity.py tests/atoms/test_arch_guard.py
C:\Python314\python.exe -m app.cli antigravity status --json

# Pha P3 — ChatGPT Codex OAuth Pool & Live Quota
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_codex_oauth_flow.py tests/atoms/test_L3_codex_token_refresh.py tests/atoms/test_L3_codex_quota_client.py tests/atoms/test_L4a_cli_oauth_chatgpt.py tests/atoms/test_L4b_http_oauth_chatgpt.py tests/atoms/test_arch_guard.py

# Pha P4 — Local LLM Auto-Detect & auth_optional
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_local_llm_detector.py tests/atoms/test_L3_outbound_wire_headers.py tests/atoms/test_L4a_cli_catalog_providers.py tests/atoms/test_L4b_http_catalog_probe.py tests/atoms/test_arch_guard.py
C:\Python314\python.exe -m app.cli catalog detect-local --json

# Pha P5 — Web UI + E2E Integration + Design Spec + Full Verification
cd d:\Code\nh-router\ui
npx vitest run
npm run build
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/integration/test_antigravity_byom_e2e.py tests/test_design_spec.py tests/atoms/test_arch_guard.py
```

---

## 2. Phân rã Micro-Atom Chi Tiết (`B1–B10`, `L1`–`L4b`, `app/main.py`, `ui/`)

### 2.1. Pha `P0` — Tầng `L1_persistence`

1. **`[MỚI]` `d:\Code\nh-router\app\atoms\L1_persistence\repo_antigravity_settings\`** (ngân sách `<= 160L <= 250L`)
   ```python
   """[ATOM] L1_persistence/repo_antigravity_settings — Singleton Antigravity sync settings CRUD and dedicated client bootstrap
   Layer: L1_persistence
   CLI: none | Tool: none
   Tx: participant | Inputs: sqlite3.Connection, Mapping -> Outputs: dict
   """
   ```
   - Exports (`__all__`): `DEFAULT_AGY_CLIENT_ID = "cli-antigravity-byom"`, `DEFAULT_AGY_CLIENT_NAME = "Antigravity BYOM"`, `get_antigravity_settings(conn) -> dict[str, Any]`, `update_antigravity_settings(conn, patch, *, now=None) -> dict[str, Any]`, `ensure_antigravity_client(conn, *, now=None) -> dict[str, Any]`.
   - `ensure_antigravity_client` tạo `cli-antigravity-byom` nếu chưa tồn tại (gán `TEXT_TOOL` tới template đầu tiên nếu có, hoặc trả client hiện có nếu đã chọn `client_id` tùy chỉnh).
2. **`[SỬA]` `schema_chain_ddl\atom.py`**, **`schema_statements\atom.py`**, **`schema_ddl\atom.py`**:
   - `schema_statements`: thêm `"antigravity_settings"` vào `EXPECTED_TABLES` (`21`), thêm DDL `CREATE TABLE IF NOT EXISTS antigravity_settings (...)` (`DDL_STATEMENTS`: `45`), thêm `("legs", "antigravity_config_json", "TEXT NOT NULL DEFAULT '{}'")` và `("leg_credentials", "oauth_meta_json", "TEXT NOT NULL DEFAULT '{}'")` vào `_GREENFIELD_COLUMN_MIGRATIONS` (`35`).
   - `schema_chain_ddl`: bổ sung `"oauth_meta_json"` vào `LEG_CREDENTIALS_TARGET_COLS` và `LEG_CREDENTIALS_REBUILD_SQL`.
   - `schema_ddl`: seed dòng `antigravity_settings(id=1)` idempotent trong `seed_defaults()`.
3. **`[SỬA]` `snapshot_records\atom.py`** & **`snapshot_ram_cache\atom.py`**:
   - Thêm `@dataclass(frozen=True, slots=True) class SnapshotAntigravitySettings`, field `antigravity_config` trên `SnapshotLeg`, field `oauth_meta` trên `SnapshotCredential`, method `RoutingSnapshot.resolve_antigravity_legs()`.
4. **`[SỬA]` `repo_catalog_legs\atom.py`**, **`repo_catalog_creds\atom.py`**, **`repo_catalog_policy\atom.py`**:
   - `_LEG_JSON` thêm `"antigravity_config_json": ("antigravity_config", {})`; hàm `_chk_agy_cfg(conn, leg_id, cfg, model_id)` kiểm tra slug `[a-z0-9][a-z0-9._-]{0,95}`, `roles`, `thinking_efforts`, và chống trùng `alias` giữa các Leg đang bật `antigravity_config.enabled == True`.
   - `repo_catalog_creds`: đọc/ghi `oauth_meta_json` (`_CRED_COLS` + `add_leg_credential` + `update_leg_credential` + `clone_leg_credential`).

### 2.2. Pha `P1` — Tầng `L3_protocol_bridge`, `L2_domain`, `L4b_http` & `app/main.py`

1. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\gemini_replay_cache\`** (ngân sách `<= 190L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/gemini_replay_cache — Thread-safe in-memory TTL LRU replay cache and thoughtSignature invariant guard
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: signature str, replay payloads -> Outputs: validated base64 signature, cached replay items
   """
   ```
   - Exports: `PLACEHOLDER_THOUGHT_SIGNATURE`, `is_placeholder_thought_signature`, `is_byom_synthetic_thought_signature`, `sanitize_cloudcode_request_body`, `GeminiReplayCache`, `get_default_replay_cache`.
2. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\cloudcode_catalog_injector\`** (ngân sách `<= 220L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/cloudcode_catalog_injector — Pure CloudCode catalog, orchestrator-model-roles, and local countTokens builders
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: CloudCode JSON doc, RoutingSnapshot -> Outputs: mutated catalog/experiments doc, local token count
   """
   ```
   - Exports: `inject_byom_models_into_catalog(doc, snapshot)`, `inject_orchestrator_roles_into_experiments(doc, snapshot)`, `inject_orchestrator_roles_into_aicode_config(doc, snapshot)`, `estimate_gemini_count_tokens(payload) -> int`, `build_gemini_models_list(snapshot) -> dict[str, Any]`.
3. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\cloudcode_proxy_upstream\`** (ngân sách `<= 210L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/cloudcode_proxy_upstream — Allowlisted CloudCode/AICode upstream forwarding and streaming passthrough
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: HTTP method, path, headers, body, RoutingSnapshot -> Outputs: upstream response / stream
   """
   ```
   - Allowlist cứng `("https://daily-cloudcode-pa.googleapis.com", "https://cloudcode-pa.googleapis.com")` và `("https://aicode.googleapis.com",)`. Thực hiện fallback host trên `401/403/404/5xx`, mutate JSON chỉ trên 3 endpoints metadata, passthrough streaming dùng `sanitize_cloudcode_request_body` fail-open.
4. **`[MỚI]` `d:\Code\nh-router\app\atoms\L4b_http\http_cloudcode_proxy\`** (ngân sách `<= 115L <= 120L`)
   ```python
   """[ATOM] L4b_http/http_cloudcode_proxy — CloudCode/AICode HTTP routes delegating to L3 cloudcode_proxy_upstream
   Layer: L4b_http
   CLI: none | Tool: none
   Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse | StreamingResponse
   """
   ```
   - Routes: `/v1internal:fetchAvailableModels`, `/v1internal:listExperiments`, `/v1alpha:fetchConfig`, `/{prefix:v1internal|v1alpha|v1main}:{action}`, `/{prefix:v1internal|v1alpha|v1main}/{rest:path}`.
5. **`[SỬA]` `inbound_adapter\atom.py`, `routing_candidate_picker\atom.py`, `http_proxy\atom.py`, `http_proxy_path_adapter\atom.py`, `app/main.py`:**
   - `inbound_adapter`: tách `<alias>@<effort>` trên route Gemini, gán `InboundContext.reasoning_effort_override` (`""` nếu không có).
   - `routing_candidate_picker`: khi `requested_model == "gemini-pro-orchestrator"` và `unlock_orchestrator == True`, ánh xạ sang alias orchestrator đầu tiên; `reorder_steps_for_requested_model` ưu tiên khớp `leg.antigravity_config.alias` rồi mới `leg.model_id`.
   - `http_proxy_path_adapter`: bổ sung `:countTokens` vào `_match_gemini_tail` và thêm nhánh `GET /v1beta/models`.
   - `http_proxy`: thêm route `POST /v1beta/models/{model:path}:countTokens` + `GET /v1beta/models` (giữ `<= 120L`, phần handler logic gọn vào `cloudcode_catalog_injector` / `http_cloudcode_proxy` nếu gần chạm trần 120L).

### 2.3. Pha `P2` — Tầng `L2_domain`, `L4a_cli`, `L4b_http` & `app/main.py`

1. **`[MỚI]` `d:\Code\nh-router\app\atoms\L2_domain\antigravity_jsonc_merge\`** (ngân sách `<= 210L <= 250L`)
   ```python
   """[ATOM] L2_domain/antigravity_jsonc_merge — JSONC parser, IDE/CLI settings merge, and atomic backup helper
   Layer: L2_domain
   CLI: none | Tool: none
   Tx: none | Inputs: file bytes, desired Antigravity entries -> Outputs: merged JSON bytes, bool changed
   """
   ```
   - Exports: `strip_jsonc`, `parse_jsonc_settings`, `merge_ide_settings_doc`, `unmerge_ide_settings_doc`, `merge_cli_settings_doc`, `unmerge_cli_settings_doc`, `write_file_with_backup_if_changed`.
2. **`[MỚI]` `d:\Code\nh-router\app\atoms\L2_domain\antigravity_surface_sync\`** (ngân sách `<= 230L <= 250L`)
   ```python
   """[ATOM] L2_domain/antigravity_surface_sync — Cross-platform App 2.0, IDE, and CLI Antigravity sync/unsync orchestrator
   Layer: L2_domain
   CLI: none | Tool: none
   Tx: none | Inputs: RoutingSnapshot, endpoint_base, client_token -> Outputs: AntigravitySyncStatus
   """
   ```
   - Exports: `get_antigravity_sync_status(snapshot, *, endpoint_base, data_dir)`, `apply_antigravity_sync(snapshot, *, endpoint_base, client_token, data_dir)`, `remove_antigravity_sync(snapshot, *, endpoint_base, data_dir)`.
3. **`[MỚI]` `d:\Code\nh-router\app\atoms\L4a_cli\cli_antigravity\`** (ngân sách `<= 180L <= 250L`)
   ```python
   """[ATOM] L4a_cli/cli_antigravity — CLI subcommands for nhctl antigravity status, sync, and unsync
   Layer: L4a_cli
   CLI: nhctl antigravity status|sync|unsync | Tool: none
   Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
   """
   ```
4. **`[MỚI]` `d:\Code\nh-router\app\atoms\L4b_http\http_antigravity\`** (ngân sách `<= 110L <= 120L`)
   ```python
   """[ATOM] L4b_http/http_antigravity — HTTP endpoints for Antigravity sync status, apply, and remove
   Layer: L4b_http
   CLI: none | Tool: none
   Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse
   """
   ```

### 2.4. Pha `P3` — Tầng `L3_protocol_bridge`, `L4a_cli`, `L4b_http` & `app/main.py`

1. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\codex_oauth_flow\`** (ngân sách `<= 240L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/codex_oauth_flow — ChatGPT Codex PKCE S256 non-blocking sign-in and ~/.codex/auth.json importer
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: leg_id, PKCE callback params, codex auth path -> Outputs: SignInStatus, parsed OAuth tokens
   """
   ```
   - Chứa `CodexOAuthManager` (chỉ có tối đa 1 flow chạy nền, `127.0.0.1:1455/auth/callback`), JWT claims parser (`chatgpt_account_id`, `plan_type`, `email`, `sub`, `exp`), `import_codex_auth_file()` (`lstat` chặn symlink, `size <= 1 MiB`).
2. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\codex_token_refresh\`** (ngân sách `<= 210L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/codex_token_refresh — Per-credential singleflight Codex token refresh and upstream wire adapter
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: SnapshotCredential, Responses payload -> Outputs: fresh access token, Codex-normalized wire
   """
   ```
   - Khóa `threading.Lock` / `asyncio.Lock` riêng theo `cred_id`, tôn trọng `earliest_refresh_at` & `clock_skew=300s`, hàm `adapt_codex_responses_wire(payload, session_id, account_id, access_token)` (chuẩn hóa `instructions`, `stream=True`, `store=False`, xóa `max_output_tokens`, gắn `originator`/`User-Agent`/`ChatGPT-Account-ID`/`session_id`).
3. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\codex_quota_client\`** (ngân sách `<= 190L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/codex_quota_client — Live ChatGPT /backend-api/wham/usage and Codex /models fetcher with 60s cache
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: OAuth credentials, force flag -> Outputs: normalized quota windows and Codex models
   """
   ```
4. **`[MỚI]` `d:\Code\nh-router\app\atoms\L4a_cli\cli_oauth_chatgpt\`** (ngân sách `<= 210L <= 250L`)
   - Subcommands: `nhctl oauth chatgpt login|import-codex|status|usage|models`.
5. **`[MỚI]` `d:\Code\nh-router\app\atoms\L4b_http\http_oauth_chatgpt\`** (ngân sách `<= 115L <= 120L`)
   - Routes: `POST /api/oauth/chatgpt/start`, `GET /api/oauth/chatgpt/status`, `POST /api/oauth/chatgpt/cancel`, `POST /api/oauth/chatgpt/import-codex`, `GET /api/oauth/chatgpt/usage`, `GET /api/oauth/chatgpt/models`.

### 2.5. Pha `P4` — Tầng `L3_protocol_bridge`, `L2_domain`, `L4a_cli`, `L4b_http`

1. **`[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\local_llm_detector\`** (ngân sách `<= 180L <= 250L`)
   ```python
   """[ATOM] L3_protocol_bridge/local_llm_detector — Parallel localhost probe for Ollama, LM Studio, vLLM, and llama.cpp
   Layer: L3_protocol_bridge
   CLI: none | Tool: none
   Tx: none | Inputs: timeout_s -> Outputs: list of DetectedLocalRuntime dicts
   """
   ```
2. **`[SỬA]` `routing_overlay_view\atom.py`, `outbound_wire_headers\atom.py`, `outbound_translator\atom.py`, `outbound_probe_and_pin\atom.py`:** hỗ trợ `provider.extra.get("auth_optional") is True`.
3. **`[SỬA]` `cli_catalog_providers\atom.py` & `http_catalog_probe\atom.py`:** thêm `nhctl catalog detect-local [--add] [--antigravity] --json` và `POST /api/catalog/detect-local`.

### 2.6. Pha `P5` — Web UI (`ui/`), `D:/Code/nh-ui` (nếu cần), Version `0.6.0` & Docs
1. **Component mới `<nh-antigravity-sync-card>`** tại `d:\Code\nh-router\ui\src\components\clients\antigravity-sync-card\`:
   - `spec.md` (props `status`, `clients`, `busy`; events `nh-agy-sync`, `nh-agy-unsync`, `nh-agy-client-change`, `nh-agy-unlock-toggle`; a11y + `modern-web-guidance`)
   - `nh-antigravity-sync-card.ts` (Light DOM `createRenderRoot() { return this; }`, `<= 250L`)
   - `nh-antigravity-sync-card.styles.ts` (CSS tokens từ `tokens.css`, prefix `.nh-agy-sync`)
   - `index.ts`
   - Unit test: `d:\Code\nh-router\ui\src\__tests__\nh-antigravity-sync-card.test.ts`
2. **Tích hợp vào Screens (`ui/src/screens/`):**
   - `screen-clients.ts`: nạp `/api/antigravity/status`, gắn `<nh-antigravity-sync-card>`.
   - `screen-providers.ts` & `screen-providers-dialogs.ts`:
     - Nút `Quét Local LLM` + dialog chọn runtime tạo Provider (`auth_optional: true`) + Leg.
     - Form Leg: section `Google Antigravity (BYOM)` (`enabled`, `alias`, `display_name`, `roles`, `thinking_efforts`, `default_thinking`).
     - Panel OAuth trong Provider/Leg: nút `Đăng nhập ChatGPT (Codex)` (poll `/api/oauth/chatgpt/status`), `Nhập ~/.codex/auth.json`, `Tải danh sách model Codex`, và hiển thị thanh quota `5h`/`7d` kèm thời gian reset.
3. **Đồng bộ Version & Docs (`0.5.22 → 0.6.0`):**
   - Cập nhật đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json` → `0.6.0`.
   - Rebuild `cd d:\Code\nh-router\ui && npm run build`.
   - Cập nhật `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `docs/design/COMPONENT-DEV-GUIDE.md`.

---

## 3. Kế hoạch TDD, Schema Guard & E2E Tests

- **Atom Tests Mới (`tests/atoms/`):**
  - `P0`: `tests/atoms/test_L1_repo_antigravity_settings.py`
  - `P1`: `tests/atoms/test_L3_gemini_replay_cache.py`, `tests/atoms/test_L3_cloudcode_catalog_injector.py`, `tests/atoms/test_L3_cloudcode_proxy_upstream.py`, `tests/atoms/test_L4b_http_cloudcode_proxy.py`
  - `P2`: `tests/atoms/test_L2_antigravity_jsonc_merge.py`, `tests/atoms/test_L2_antigravity_surface_sync.py`, `tests/atoms/test_L4a_cli_antigravity.py`, `tests/atoms/test_L4b_http_antigravity.py`
  - `P3`: `tests/atoms/test_L3_codex_oauth_flow.py`, `tests/atoms/test_L3_codex_token_refresh.py`, `tests/atoms/test_L3_codex_quota_client.py`, `tests/atoms/test_L4a_cli_oauth_chatgpt.py`, `tests/atoms/test_L4b_http_oauth_chatgpt.py`
  - `P4`: `tests/atoms/test_L3_local_llm_detector.py`
- **Cập nhật Test hiện có:**
  - `tests/atoms/test_L1_schema_statements.py`: cập nhật số bảng `20 -> 21`, `DDL_STATEMENTS` `44 -> 45`, `_GREENFIELD_COLUMN_MIGRATIONS` `33 -> 35`, assert `"antigravity_settings"`, `"antigravity_config_json"`, `"oauth_meta_json"`.
  - `tests/atoms/test_L1_schema_ddl.py`: thêm test nâng cấp từ DB legacy (`< 0.6.0`) đảm bảo `antigravity_settings` được tạo & seed và `leg_credentials` giữ nguyên `oauth_meta_json` sau rebuild.
- **Integration Test Mới (`tests/integration/`):**
  - `tests/integration/test_antigravity_byom_e2e.py`: mô phỏng vòng đời đầy đủ (tạo provider `auth_optional` + provider Codex OAuth + Leg có `antigravity_config`, sync 3 surfaces vào `tmp_path`, gọi `/v1internal:fetchAvailableModels` + `/v1internal:listExperiments` + `/v1alpha:fetchConfig` với `unlock_orchestrator=True/False`, gọi `/v1beta/models/<alias>@high:streamGenerateContent` + `:countTokens`, chuyển qua lại giữa BYOM và CloudCode passthrough xác nhận không lọt synthetic `thoughtSignature`).
- **UI Tests (`ui/src/__tests__/`):**
  - `ui/src/__tests__/nh-antigravity-sync-card.test.ts` (xác nhận `shadowRoot === null`, props/events, a11y).
  - Bổ sung case vào `ui/src/__tests__/screens.test.ts` cho form `antigravity_config`, `auth_optional`, `detect-local`, và nút ChatGPT OAuth.

---

## 4. Điều kiện Dừng, Dấu hiệu Hỏng & Ma trận Rủi ro

| Pha | Dấu hiệu hỏng / Điều kiện dừng ngay | Hành động khắc phục |
|---|---|---|
| **P0** | `test_L1_schema_statements.py` hoặc `test_L1_schema_ddl.py` lệch số lượng bảng/cột; rebuild `leg_credentials` làm rớt `oauth_meta_json`. | Kiểm tra lại `LEG_CREDENTIALS_TARGET_COLS` & `LEG_CREDENTIALS_REBUILD_SQL` trong `schema_chain_ddl`. |
| **P1** | `http_proxy` vượt quá `120L`; `protocol-bridge` từ chối hoặc phát `thoughtSignature` không phải base64; passthrough làm sai lệch chữ ký Gemini native. | Tách helper về `L3/cloudcode_catalog_injector`; khóa adapter kiểm tra `is_byom_synthetic_thought_signature`. |
| **P2** | `ApplySync` ghi đè `GEMINI_API_KEY` thật của user hoặc quên đặt `codeiumDev.disableOneLS: true`; `test_b7_skill_tool_cli_parity` fail. | Không sửa `cli_routing_draft`; viết test unit cho trường hợp user có sẵn `GEMINI_API_KEY` riêng trong IDE `settings.json`. |
| **P3** | Port `1455` đang bận khi chạy test song song; `httpx` retry vô hạn khi `401`; lộ access/refresh token vào log `diagnostic_events` hoặc response JSON. | Test dùng mock/ephemeral server (`port=0` qua helper cấu hình callback trong test); luôn đưa token mới vào `_ACTIVE_SECRETS` trước khi log/HTTP. |
| **P4** | `detect-local` bị block bởi `ssrf_net_guard` hoặc chờ timeout > 2s từng cổng tuần tự. | Dùng `asyncio.gather` probe timeout `1.5s` cố định chỉ cho danh sách loopback định sẵn (`127.0.0.1` ports `11434, 1234, 8000, 8080`). |
| **P5** | `test_b10_ui_untouched` chạy giữa chừng khi chưa mở Pha `P5`; Playwright báo tràn ngang trên mobile `390px` hoặc `Lit` warning. | Giữ `ui/` sạch qua `P0–P4`; tuân thủ đúng `ui/AGENTS.md` §3–§4 khi làm `P5`. |

---

## 5. Mục "Chưa làm / Chưa verify" (Baseline `2026-12-02`)

- **Chưa làm:**
  - Chưa triển khai bất kỳ Pha nào từ `P0` đến `P5` (tất cả 16 atom folders mới, 4 file UI của `<nh-antigravity-sync-card>`, và các bản sửa đổi atom/screen hiện có đều đang ở trạng thái `PROPOSED`).
  - Chưa xác định xem `D:\Code\protocol-bridge` có cần thêm option `CodexBackend` (`instructions` / `store=False` / `type="message"`) trực tiếp trong SDK hay xử lý hoàn toàn tại lớp `L3/codex_token_refresh` + `outbound_translator` — **sẽ kiểm tra `D:\Code\protocol-bridge` ở đầu Pha `P3` trước khi viết code**.
- **Chưa verify:**
  - Chưa chạy `pytest`, `vitest`, `npm run build` hay Playwright cho các thay đổi `v0.6.0` (vì chưa viết code).
  - Chưa test live với Google Antigravity App 2.0 / IDE / CLI `agy` và endpoint thật của `auth.openai.com` / `chatgpt.com/backend-api/codex` thông qua `nh-router`.
