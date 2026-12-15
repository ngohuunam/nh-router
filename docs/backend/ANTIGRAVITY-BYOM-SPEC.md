# ANTIGRAVITY-BYOM-SPEC — Đặc Tả Kỹ Thuật Đưa Model Ngoài (API Key, Local LLM, ChatGPT Codex OAuth) Vào Google Antigravity

> **Version:** `v0.6.0` (mục tiêu triển khai trên nền `nh-router v0.5.22-greenfield` + `protocol-bridge v1.0.0`)
> **Status:** `SPECIFIED / PROPOSED` (chỉ mới lập spec & plan ngày `2026-12-02`, **CHƯA** triển khai code)
> **Date:** `2026-12-02`
> **Companion Implementation Plan:** `d:\Code\nh-router\docs\backend\ANTIGRAVITY-BYOM-IMPLEMENTATION-PLAN.md`
> **Reference Codebase (đã đối chiếu):** `D:\Github\agy-byom` (`v1.3.0`), `d:\Code\nh-router` (`130` Atom Folders `APPROVED`)
> **Tài liệu bắt buộc đọc kèm:** `d:\Code\nh-router\AGENTS.md`, `d:\Code\nh-router\app\AGENTS.md`, `d:\Code\nh-router\ui\AGENTS.md`, `d:\Code\nh-router\docs\backend\ATOM-DEV-GUIDE.md`, `d:\Code\nh-router\docs\backend\LOGGING-SPEC.md`, `d:\Code\nh-router\docs\backend\TURN-LIMIT-SPEC.md`, `d:\Code\nh-router\docs\design\UI-SPEC.md`, `d:\Code\nh-router\docs\design\COMPONENT-DEV-GUIDE.md`

---

## Mục Lục Nhanh (Dành cho AI Agent)
1. [§1. Mục tiêu, Phạm vi & Ranh giới An toàn (Antigravity Terms §6)](#1-mục-tiêu-phạm-vi--ranh-giới-an-toàn-antigravity-terms-6)
2. [§2. Kiến trúc Tổng thể & Luồng Dữ liệu](#2-kiến-trúc-tổng-thể--luồng-dữ-liệu)
3. [§3. Mô hình Dữ liệu, Migration SQLite & RAM Snapshot (`L1_persistence`)](#3-mô-hình-dữ-liệu-migration-sqlite--ram-snapshot-l1_persistence)
4. [§4. CloudCode / AICode Interception & Gemini Wire Safety (`L3` + `L4b`)](#4-cloudcode--aicode-interception--gemini-wire-safety-l3--l4b)
5. [§5. Đồng bộ 3 Bề mặt Google Antigravity (`App 2.0`, `IDE`, `CLI`)](#5-đồng-bộ-3-bề-mặt-google-antigravity-app-20-ide-cli)
6. [§6. ChatGPT Codex OAuth Pool & Local LLM Auto-Detect](#6-chatgpt-codex-oauth-pool--local-llm-auto-detect)
7. [§7. Bề mặt CLI (`nhctl`), REST API (`/api/*`) & Web UI (`ui/`)](#7-bề-mặt-cli-nhctl-rest-api-api--web-ui-ui)
8. [§8. Bẫy Đã Biết, Sai Lầm Đã Ghi Nhận & Điều Kiện Dừng](#8-bẫy-đã-biết-sai-lầm-đã-ghi-nhận--điều-kiện-dừng)
9. [§9. Mục "Chưa làm / Chưa verify"](#9-mục-chưa-làm--chưa-verify)

---

## 1. Mục tiêu, Phạm vi & Ranh giới An toàn (Antigravity Terms §6)

### 1.1. Bài toán & Giá trị cốt lõi
Cho phép người dùng đưa các model ngoài từ `nh-router`:
1. **API key riêng** (Anthropic, OpenAI, OpenAI Responses, OpenRouter, DeepSeek, Qwen, Z.ai, Kimi, Groq, Google AI Studio, custom relay...)
2. **Local LLM** (Ollama, LM Studio, vLLM, llama.cpp chạy trên loopback không cần API key)
3. **Tài khoản ChatGPT Free / Plus / Pro qua Codex OAuth** (PKCE S256 hoặc import `~/.codex/auth.json`, multi-account pool, xem quota trực tiếp `/backend-api/wham/usage`)

chạy trực tiếp bên trong **Google Antigravity chính chủ** trên cả 3 bề mặt (**Desktop App 2.0**, **Antigravity IDE**, **Antigravity CLI `agy`**) mà **không patch binary gốc** (`Antigravity.app`, `app.asar`, `language_server`), xuất hiện ngay cạnh Gemini/Claude gốc trong model picker và chọn được cho **Orchestrator**, **Executor** lẫn `/swarm` (kèm tùy chọn opt-in `--unlock-orchestrator` cho tier free).

### 1.2. Ranh giới An toàn & Tuân thủ Antigravity Terms §6
- **Không chạm OAuth Google gốc:** `nh-router` tuyệt đối **không** đọc, lưu, trích xuất hay tái sử dụng OAuth token Google của Antigravity. Mọi request tới Gemini/Claude/GPT gốc đi qua `handle_upstream_passthrough` mang nguyên header OAuth phiên làm việc của Antigravity.
- **Không sửa binary gốc:** Không sửa `Antigravity.exe`/`Antigravity.app`/`app.asar`/`language_server`. Chỉ dùng 3 cơ chế tích hợp chính thức phía client: env hook (`env.sh` / `launch-antigravity.cmd`), VS Code user settings (`jetski.cloudCodeUrl`, `codeiumDev.languageServerEnv`, `codeiumDev.disableOneLS`), và CLI `settings.json` (`customModelsConfig.customModels`).
- **Loopback-only & Zero-Prompt-Leak:** Cổng phục vụ chỉ lắng nghe loopback (`127.0.0.1` / `localhost` / `::1`); giữ nguyên Adaptive Zero-Content policy (`LOGGING-SPEC.md §5`) — không ghi prompt ra SQLite; toàn bộ secret mã hóa AEAD qua `L0_foundation/crypto_aead`.

### 1.3. Quy tắc Chọn Model Xuất Sang Antigravity (Opt-in Dedicated Legs)
> **Quyết định thiết kế đã chốt:** Người dùng tự tạo/cấu hình **Leg riêng cho Antigravity** thay vì tự động đẩy toàn bộ Leg trong catalog vào model picker.

- Một Leg chỉ xuất hiện trong danh sách inject của Antigravity (CloudCode `/v1internal:fetchAvailableModels`, experiment flags `orchestrator-model-roles`, và CLI `customModels`) khi thỏa mãn **đồng thời 4 điều kiện**:
  1. `provider.status == "active"`
  2. `leg.enabled == True`
  3. `leg.antigravity_config.enabled == True`
  4. Có ít nhất 1 credential usable hoặc provider có `extra.auth_optional == True` (cho Local LLM không key)
- **Tích hợp qua Client riêng:** `antigravity_settings.client_id` mặc định trỏ tới 1 Client chuyên dụng của `nh-router` (mặc định seed `cli-antigravity-byom`, tên `"Antigravity BYOM"` hoặc cho phép người dùng chọn Client có sẵn).
  - Lý do kiến trúc: `http_proxy` của `nh-router` yêu cầu token client hợp lệ; dùng 1 Client riêng giúp giữ nguyên `RoutingSnapshot`, Logs (`client_id`), Wire Trace, Turn Limits, Billing và Error Script của `nh-router` mà không phá vỡ bất biến xác thực proxy.
  - Khi đồng bộ IDE (`codeiumDev.languageServerEnv`) và Desktop Hook (`env.sh` / `.cmd`) hoặc CLI `settings.json`, `GEMINI_API_KEY` (hoặc `?key=`/`x-goog-api-key`) được gắn token của `client_id` này (lấy từ `clients.token_ciphertext` với quyền admin khi `ApplySync`, tuyệt đối không ghi ra log/telemetry).

---

## 2. Kiến trúc Tổng thể & Luồng Dữ liệu

```mermaid
flowchart LR
    subgraph AGY["Google Antigravity (App 2.0 / IDE / CLI)"]
        A1["Model Picker & Swarm\n(byom/<alias>, Orchestrator/Executor)"]
        A2["Native Gemini / Claude OAuth"]
    end

    subgraph NHR["nh-router (127.0.0.1:<port>)"]
        M["AdaptiveProxyPathMiddleware\n(chuẩn hóa /models/*, @effort)"]
        CC["L4b/http_cloudcode_proxy\n+ L3/cloudcode_proxy_upstream"]
        PX["L4b/http_proxy\n(:countTokens local + 4x4 Bridge)"]
        RT["L2/routing_selector\n(ưu tiên leg khớp requested_model)"]
        PB["L3/outbound_translator\n+ protocol-bridge 1.0.0\n+ L3/gemini_replay_cache"]
        CDX["L3/codex_token_refresh\n+ L3/codex_quota_client"]
    end

    subgraph UP["Upstreams"]
        U1["Google CloudCode / AICode\n(OAuth gốc passthrough)"]
        U2["BYOM API Keys\n(Anthropic / OpenAI / Responses / Gemini)"]
        U3["Local LLM\n(Ollama :11434 · LM Studio :1234 · vLLM :8000 · llama.cpp :8080)"]
        U4["ChatGPT Codex Backend\n(chatgpt.com/backend-api/codex/responses)"]
    end

    A1 -->|"CloudCode metadata\n/v1internal:fetchAvailableModels\n/v1internal:listExperiments\n/v1alpha:fetchConfig"| CC
    A2 -->|"Native :generateContent\n:streamGenerateContent"| CC
    CC -->|"Mutate chỉ 3 metadata endpoints\nPassthrough còn lại (allowlist)"| U1

    A1 -->|"BYOM gemini_v1beta\n/v1beta/models/<alias>[@effort]:..."| M
    M --> PX
    PX -->|":countTokens (ước lượng local)"| A1
    PX --> RT --> PB
    PB -->|"API key / custom relay"| U2
    PB -->|"auth_optional=true\nallow_loopback"| U3
    PB --> CDX -->|"Bearer + ChatGPT-Account-ID"| U4
```

### Nguyên tắc điều hướng BYOM Model từ Antigravity
1. Trong catalog inject, mỗi Leg Antigravity có:
   - `alias`: mặc định `antigravity_config.alias` (slug duy nhất, vd `"qwen4-max"` hoặc `"gpt-5.4"`).
   - Model key trên picker: `"byom/<alias>"` (hoặc `"byom/<alias>-low|medium|high|xhigh"` khi bật grouped thinking levels).
   - `modelUrl`: `"gemini-api://<alias>"` hoặc `"gemini-api://<alias>@<effort>"`.
2. Khi Antigravity gửi request tới `POST /v1beta/models/<alias>@<effort>:streamGenerateContent`:
   - `AdaptiveProxyPathMiddleware` (`http_proxy_path_adapter`) chuẩn hóa `/models/<m>:action` → `/v1beta/models/<m>:action`.
   - `inbound_adapter` tách `<alias>` và `explicit_effort` (`@low|medium|high|xhigh|minimal`) vào `InboundContext` (`model`, `reasoning_effort_override`) **không làm hỏng** `model_id` gốc của Leg.
   - `routing_candidate_picker` hỗ trợ khớp `requested_model` theo **ưu tiên**: `leg.antigravity_config.alias == requested_model` → `leg.model_id == requested_model` → fallback trong template của `client_id`.
   - Nếu `requested_model == "gemini-pro-orchestrator"` (khi `unlock_orchestrator == True`), router ánh xạ sang Leg đầu tiên có `role == "orchestrator"` trong `antigravity_config.roles`.

---

## 3. Mô hình Dữ liệu, Migration SQLite & RAM Snapshot (`L1_persistence`)

### 3.1. Thay đổi Schema SQLite (`20` bảng → `21` bảng)
Bám theo `d:\Code\nh-router\app\atoms\L1_persistence\schema_statements\atom.py` & `schema_ddl\atom.py`:

1. **Bảng mới `antigravity_settings` (singleton `id = 1`):**
   ```sql
   CREATE TABLE IF NOT EXISTS antigravity_settings (
       id INTEGER PRIMARY KEY CHECK (id = 1),
       enabled INTEGER NOT NULL DEFAULT 0,
       client_id TEXT NOT NULL DEFAULT '',
       unlock_orchestrator INTEGER NOT NULL DEFAULT 0,
       model_prefix TEXT NOT NULL DEFAULT '',
       cli_settings_path TEXT NOT NULL DEFAULT '',
       ide_settings_path TEXT NOT NULL DEFAULT '',
       preferred_cloudcode_url TEXT NOT NULL DEFAULT 'https://daily-cloudcode-pa.googleapis.com',
       updated_at REAL NOT NULL DEFAULT 0.0
   )
   ```
2. **Mở rộng bảng `legs` (migration `ALTER TABLE`, không cần rebuild table):**
   - Thêm cột: `antigravity_config_json TEXT NOT NULL DEFAULT '{}'`
   - Schema JSON chuẩn của `antigravity_config`:
     ```json
     {
       "enabled": true,
       "alias": "gpt-5-codex",
       "display_name": "GPT-5 Codex",
       "roles": ["orchestrator", "executor"],
       "thinking_efforts": ["low", "medium", "high"],
       "default_thinking": "high",
       "supports_images": true,
       "supports_video": false
     }
     ```
   - Ràng buộc validation (`repo_catalog_legs`):
     - Nếu `enabled == true`, `alias` phải là slug ASCII an toàn `[a-z0-9][a-z0-9._-]{0,95}` (không chứa `@`, `/`, khoảng trắng; mặc định sinh từ `leg.model_id` nếu bỏ trống) và **không được trùng `alias`** giữa các Leg đang bật `antigravity_config.enabled == true`.
     - `roles` chỉ nhận tập con của `{"orchestrator", "executor"}` (mặc định `["orchestrator", "executor"]`).
     - `thinking_efforts` chỉ nhận tập con của `{"minimal", "low", "medium", "high", "xhigh"}`.
3. **Mở rộng bảng `leg_credentials` (migration `ALTER TABLE`, không chạm `CHECK` constraint):**
   - Tái sử dụng triệt để các cột sẵn có: `cred_type = 'oauth'`, `secret_ciphertext` (access token), `oauth_refresh_ciphertext` (refresh token), `oauth_email`, `oauth_expires_at`, `status` (`active|cooldown|dead|reauth_required|disabled`), `cooldown_until`.
   - Thêm cột: `oauth_meta_json TEXT NOT NULL DEFAULT '{}'`
   - Nội dung `oauth_meta_json`:
     ```json
     {
       "auth_mode": "codex",
       "chatgpt_account_id": "acct_...",
       "plan_type": "plus",
       "subject": "user_...",
       "client_id": "app_EMoamEEZ73f0CkXaXp7hrann",
       "earliest_refresh_at": 1733120000.0
     }
     ```
   - Mở rộng `leg_credentials` có ảnh hưởng tới `LEG_CREDENTIALS_TARGET_COLS` và `LEG_CREDENTIALS_REBUILD_SQL` trong `schema_chain_ddl/atom.py`: phải bổ sung `oauth_meta_json` vào cả 2 nơi này để nâng cấp từ DB cũ `< 0.4.8` không làm mất cột.
4. **Hỗ trợ Local LLM không cần API key (`auth_optional`):**
   - Bảng `providers` hiện có `CHECK (auth_mode IN ('api_key', 'oauth', 'both'))`. Để **không phá vỡ** constraint/migration phức tạp, giữ nguyên `auth_mode = 'api_key'` ở SQL, và dùng trường `extra.auth_optional: true` (mặc định `false`) trong `providers.extra_json`.
   - Khi `provider.extra.auth_optional == True`:
     - `outbound_wire_headers.decrypt_credential_secret()` và `build_auth_headers()` cho phép `secret` rỗng (bỏ qua header `Authorization` / `x-api-key` khi không có credential).
     - `routing_overlay_view.iter_usable_credentials()` trả về 1 synthetic placeholder credential (`cred_id="none"`, `cred_type="none"`, `status="active"`) nếu Leg chưa gắn key nào, giúp Cổng AND (`capability_and_gate`) cho phép chạy Local LLM ngay lập tức.

### 3.2. Cập nhật RAM Snapshot (`snapshot_records` + `snapshot_ram_cache`)
- `SnapshotLeg` thêm `antigravity_config: Mapping[str, Any]`.
- `SnapshotCredential` thêm `oauth_meta: Mapping[str, Any]`.
- `RoutingSnapshot` thêm `antigravity_settings: SnapshotAntigravitySettings` (frozen dataclass: `enabled`, `client_id`, `unlock_orchestrator`, `model_prefix`, `cli_settings_path`, `ide_settings_path`, `preferred_cloudcode_url`).
- `RoutingSnapshot.resolve_antigravity_legs()`: trả về tuple các `(SnapshotProvider, SnapshotLeg)` đang active & `antigravity_config.get("enabled") is True`.

---

## 4. CloudCode / AICode Interception & Gemini Wire Safety (`L3` + `L4b`)

### 4.1. Allowlist Upstream & Endpoints được phép Mutate
- **Allowlist host bắt buộc (chống open-proxy/SSRF):**
  - CloudCode (`/v1internal:*`, `/v1internal/*`): chỉ chuyển tiếp tới `https://daily-cloudcode-pa.googleapis.com` và `https://cloudcode-pa.googleapis.com` (fallback nếu host primary trả `401/403/404/5xx`; ghi nhớ `preferred_cloudcode_url` khi `< 400`).
  - AICode (`/v1alpha:*`, `/v1alpha/*`, `/v1main:*`, `/v1main/*`): chỉ chuyển tiếp tới `https://aicode.googleapis.com`.
  - Test hook chỉ chấp nhận override qua `Settings` / app state trong test, không bao giờ nhận URL upstream từ header/query của client.
- **Chỉ mutate đúng 3 endpoints metadata (giữ nguyên toàn bộ traffic khác ở passthrough):**
  1. `POST /v1internal:fetchAvailableModels` → `inject_byom_models_into_catalog(doc, snapshot)`:
     - Cấp phát slot từ `MODEL_PLACEHOLDER_M334..M365` chưa bị chiếm trong `doc["models"]`.
     - Với Leg bật `reasoning` và có `>= 2` levels trong `thinking_efforts`, tạo `groupedModels["byom/<alias>"]` kèm các variant `byom/<alias>-<suffix>` (`low=1`, `medium=2`, `high=3`, `xhigh=4`), xếp `high` lên đầu `agentModelSorts` (`Recommended -> Models`).
     - Padding `catalog_max_tok = max_context + max(max_output, 40000)` để tránh Antigravity nén context sớm vì dự trữ 40K output reserve của host.
     - Nếu `unlock_orchestrator == True` và chưa có `"gemini-pro-orchestrator"` trong `doc["models"]`, inject entry placeholder `"gemini-pro-orchestrator"` trỏ tới `gemini-api://<first_orch_alias>[@high]` (opt-in cho free tiers).
  2. `POST /v1internal:listExperiments` → `inject_orchestrator_roles_into_experiments(doc, snapshot)`.
  3. `GET /v1alpha:fetchConfig` → `inject_orchestrator_roles_into_aicode_config(doc, snapshot)`.
     - Cả (2) và (3) cập nhật flag `"orchestrator-model-roles"` JSON `{"orchestrators": [...], "executors": [...]}`. Khi `unlock_orchestrator == True`, đưa các key `byom/<alias>` lên **đầu** danh sách (trở thành default planner/executor trong UI mà vẫn giữ model Google gốc ở phía sau để pin thủ công).

### 4.2. Passthrough Sanitizer & `:countTokens` Cục bộ
- **Passthrough Generation (`POST` kết thúc bằng `:generateContent`, `:streamGenerateContent`, `:countTokens` trên đường CloudCode/AICode):**
  - `sanitize_cloudcode_request_body(raw, content_encoding)`: fail-open (lỗi giải nén gzip / JSON trả nguyên bytes), chỉ quét `thoughtSignature` / `thought_signature` khớp `is_byom_synthetic_thought_signature(sig)` (tiền tố legacy `agy-openai-reasoning-v1:`, `agy-anthropic-sig-v1:`, `agy-raw-sig-v1:`); thay bằng `PLACEHOLDER_THOUGHT_SIGNATURE` trên `functionCall`/`function_call` hoặc xóa trên part khác. **Tuyệt đối không chạm** chữ ký Gemini native thật.
- **Local `:countTokens` (`POST /v1beta/models/{model:path}:countTokens` trong `http_proxy`):**
  - Ước lượng token cục bộ từ `systemInstruction`/`system_instruction` + `contents` + `tools` (`ceil(chars / 4)` + ước lượng media parts), trả HTTP `200 {"totalTokens": N}` ngay lập tức, không tốn quota/call upstream.

### 4.3. Bất biến `PlaceholderThoughtSignature` & Server-Side `ReplayCache`
- **Hằng số bắt buộc:**
  `PLACEHOLDER_THOUGHT_SIGNATURE = "c2tpcF90aG91Z2h0X3NpZ25hdHVyZV92YWxpZGF0b3I="` (base64 chuẩn của `"skip_thought_signature_validator"` — Antigravity Go protobuf client unmarshal `Part.thoughtSignature` thành `[]byte`, chuỗi thô không phải base64 sẽ fail `illegal base64 data`).
- **Quy tắc chống `HTTP 400 INVALID_THOUGHT_SIGNATURE`:**
  - Mọi response Gemini wire do `nh-router` phát ra (kể cả qua `protocol-bridge` hoặc lớp adapter `L3_protocol_bridge`) **KHÔNG BAO GIỜ** nhét replay blob riêng của OpenAI Responses / Anthropic vào `Part.thoughtSignature`; chỉ phát `PLACEHOLDER_THOUGHT_SIGNATURE`.
  - Dữ liệu replay (OpenAI Responses `encrypted_content` prefix hoặc Anthropic thinking signature) được lưu trong `L3_protocol_bridge/gemini_replay_cache` (in-memory thread-safe LRU có giới hạn `max_entries=4096`, `max_bytes=32 MiB`, `ttl=24h`, **zero disk persistence**).
  - Trước khi bổ sung hoặc thay đổi bất kỳ hành vi dịch `thoughtSignature` nào trong `D:\Code\protocol-bridge`, phải kiểm tra `D:\Code\protocol-bridge` trước; trường hợp `protocol-bridge` đã quản lý sidecar replay cho `gemini_v1beta` thì tái sử dụng `InMemoryLRUSidecar` và chỉ thêm lớp guard ở `L3/gemini_replay_cache` để đảm bảo 100% outgoing `thoughtSignature` là base64 hợp lệ / không rò blob lạ.

---

## 5. Đồng bộ 3 Bề mặt Google Antigravity (`App 2.0`, `IDE`, `CLI`)

Thực hiện trong `L2_domain/antigravity_surface_sync` + `antigravity_jsonc_merge`, dùng cross-process lock (tương tự `sqlite_lock_registry` / file lock) và chỉ đặt `settings_changed = True` khi bytes thực tế trên đĩa thay đổi:

| Bề mặt | Đường dẫn đích (theo OS) | Cơ chế & Khóa do `nh-router` quản lý | An toàn & Backup |
|---|---|---|---|
| **1. Desktop App 2.0** | **Windows:** `%NH_ROUTER_DATA_DIR%\antigravity\launch-antigravity.cmd`<br>**macOS/Linux:** `~/.config/nh-router/env.sh` + marker block `# >>> nh-router (Antigravity) >>>` trong `~/.zlogin`, `~/.zshrc`, `~/.bash_profile`/`~/.profile`, `~/.bashrc`, hoặc `~/.config/fish/conf.d/nh-router.fish` | Đặt `CLOUD_CODE_URL`, `GOOGLE_GEMINI_BASE_URL`, `AICODE_ENDPOINT_URL` trỏ `http://127.0.0.1:<port>`, `GEMINI_API_KEY=<client_token>` **chỉ khi** `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1` và `GET /health` trả `200`; **scrub sạch** trong child terminals (`ANTIGRAVITY_RESOLVING_ENVIRONMENT != 1`) | Không đụng shell config ngoài marker block; gỡ sạch khi `antigravity unsync` |
| **2. Antigravity IDE** | **Windows:** `%APPDATA%\Antigravity IDE\User\settings.json`<br>**macOS:** `~/Library/Application Support/Antigravity IDE/User/settings.json`<br>**Linux:** `$XDG_CONFIG_HOME/Antigravity IDE/User/settings.json` | JSONC parser (`//`, `/* */`, trailing commas) + merge 3 khóa:<br>- `jetski.cloudCodeUrl`: `http://127.0.0.1:<port>`<br>- `codeiumDev.disableOneLS`: `true` *(bắt buộc — nếu không Main process bỏ qua `languageServerEnv`)*<br>- `codeiumDev.languageServerEnv`: `GEMINI_API_KEY`, `GOOGLE_GEMINI_BASE_URL` | Backup `.nh-router.bak` `0600` trước khi sửa; **cấm** ghi đè `GEMINI_API_KEY` thật khác tiền tố token của `nh-router` hoặc `GOOGLE_GEMINI_BASE_URL` non-loopback; file JSONC hỏng để nguyên byte-for-byte và báo lỗi rõ |
| **3. Antigravity CLI (`agy`)** | `~/.gemini/antigravity-cli/settings.json` | Merge mảng `customModelsConfig.customModels`: các entry `gemini-api://http://127.0.0.1:<port>/models/<alias>` + `key=<client_token>` (hoặc qua env) kèm `label` | Backup `.nh-router.bak`; giữ nguyên các entry không thuộc prefix của `nh-router` |

> **Lưu ý đặc biệt cho Antigravity IDE (`disableOneLS`):** Trong Antigravity IDE, chế độ `"One LS"` mặc định spawn `language_server` từ Main process nên **bỏ qua hoàn toàn `codeiumDev.languageServerEnv`**, làm chat BYOM lỗi `"api key is required for Google AI backend"`. Vì vậy `ApplySync` bắt buộc đặt `"codeiumDev.disableOneLS": true` khi ghi `settings.json` của IDE và hoàn nguyên khi `RemoveSync`.

---

## 6. ChatGPT Codex OAuth Pool & Local LLM Auto-Detect

### 6.1. ChatGPT Codex OAuth (`L3/codex_oauth_flow`, `L3/codex_token_refresh`, `L3/codex_quota_client`)
- **Thông số chuẩn (khớp `D:\Github\agy-byom\internal\auth\codex.go`):**
  - Issuer: `https://auth.openai.com`
  - Client ID: `app_EMoamEEZ73f0CkXaXp7hrann`
  - Callback local: `http://127.0.0.1:1455/auth/callback` (redirect URI `http://localhost:1455/auth/callback`)
  - Scopes: `openid profile email offline_access` + PKCE `S256` + `state` ngẫu nhiên (`secrets.token_urlsafe`) + `nonce`
  - Codex Responses endpoint: `https://chatgpt.com/backend-api/codex/responses` (stream-only; khi client gửi non-stream thì thu thập SSE về JSON trả client)
  - Codex Models endpoint: `GET https://chatgpt.com/backend-api/codex/models?client_version=0.167.1`
  - Codex Usage endpoint: `GET https://chatgpt.com/backend-api/wham/usage`
- **Vòng đời Auth & Non-Blocking Sign-In:**
  1. `POST /api/oauth/chatgpt/start` (hoặc `nhctl oauth chatgpt login --leg <leg_id>`): tạo phiên login nền (`idle|starting|pending|success|error|cancelled`, TTL 10 phút), trả ngay `{status, login_url}` để Web UI mở tab mới hoặc CLI mở browser — **không block HTTP request** tránh proxy timeout.
  2. Callback nhận `code` & `state` → đổi token tại `token_endpoint` → verify JWT/OIDC claims (`iss`, `aud`/`azp`, `nonce`, `exp`) → mã hóa AEAD lưu `access_token` + `refresh_token` vào `leg_credentials` (`cred_type='oauth'`).
  3. **Import `~/.codex/auth.json`:** kiểm tra `lstat` từ chối symlink, giới hạn size `<= 1 MiB`, đọc `tokens.access_token` / `refresh_token` / `id_token` / `account_id`; nếu file chỉ chứa `OPENAI_API_KEY` (không có OAuth token) thì báo lỗi hướng dẫn rõ ràng thay vì im lặng.
  4. **Singleflight Refresh & Retry 401 (`Cache-Safe Priority #1`):** khóa theo `cred_id` (refresh tài khoản A không block tài khoản B), tôn trọng `earliest_refresh_at` và clock skew `5 phút`, force refresh 1 lần khi upstream trả `401`, đánh dấu `status='reauth_required'` nếu gặp `invalid_grant` / `refresh_token_reused` / `refresh_token_expired`.
- **Headers & Payload cho Codex Backend (`chatgpt.com/backend-api/codex`):**
  - Headers bắt buộc: `Authorization: Bearer <access_token>`, `originator: codex_cli_rs`, `User-Agent` (từ `0.8.17` ưu tiên Hook rồi chính sách Provider, chỉ dùng `codex_cli_rs/0.167.1` nếu chưa có UA), `version: 0.167.1`, `ChatGPT-Account-ID: <account_id>` (nếu có), `session_id: <session_id>`.
  - Payload OpenAI Responses tới Codex: luôn đặt `stream: true`, `store: false`, chuyển system prompt sang `instructions` (fallback `"You are a helpful coding assistant."` nếu rỗng), bỏ `max_output_tokens`, chuyển `input` message dùng `type: "message"` + `content: [{type: "input_text"|"output_text", text}]`, strip unicode property patterns khỏi tool schema nếu không hợp lệ.
- **Multi-Account Pool (Cache-Safe Priority #1):**
  - Tái sử dụng engine chọn Credential sẵn có của `nh-router` (`iter_usable_credentials`: sticky key đầu tiên đang `active`, chỉ chuyển key tiếp theo khi key hiện tại bị `cooldown`/`reauth_required`/`dead` hoặc đụng `turn_limit`).
  - Live quota API (`GET /api/oauth/chatgpt/usage` / `nhctl oauth chatgpt usage`): truy vấn `https://chatgpt.com/backend-api/wham/usage` song song tối đa 4 workers, cache trong RAM `60s`, tự retry refresh 1 lần khi `401`, chuẩn hóa cửa sổ quota (`5h`, `7d`, `30d`, `used_pct`, `remaining_pct`, `reset_at`, `limit_reached`).

### 6.2. Local LLM Auto-Detect (`L3/local_llm_detector`)
- Quét song song trên loopback (`127.0.0.1`, timeout `1.5s`, bỏ qua `allow_loopback_upstream` cho probe localhost chỉ đọc):
  1. **Ollama:** `http://127.0.0.1:11434` (`GET /api/tags` + `GET /v1/models` → `protocol="openai"`, `base_url="http://127.0.0.1:11434/v1"`, `extra.auth_optional=true`)
  2. **LM Studio:** `http://127.0.0.1:1234` (`GET /v1/models`)
  3. **vLLM:** `http://127.0.0.1:8000` (`GET /v1/models`)
  4. **llama.cpp server:** `http://127.0.0.1:8080` (`GET /v1/models` hoặc `GET /health`)
- Lưu ý cấu hình SSRF khi chạy Local LLM: với provider có `base_url` loopback, người dùng cần bật `NH_ALLOW_LOOPBACK_UPSTREAM=1` hoặc thêm host:port vào `ALLOWED_LOCAL_UPSTREAM_HOSTS` (CLI/UI hiển thị cảnh báo + hướng dẫn 1 dòng nếu chưa bật).

---

## 7. Bề mặt CLI (`nhctl`), REST API (`/api/*`) & Web UI (`ui/`)

### 7.1. CLI `nhctl` (`L4a_cli`, giữ nguyên parity 22 tools trong `cli_routing_draft`)
Mọi lệnh hỗ trợ `--json` và Semantic Exit Codes (`0,2,3,4,5,6,7`):
```powershell
cd d:\Code\nh-router

# 1. Antigravity Sync & Unlock Orchestrator
C:\Python314\python.exe -m app.cli antigravity status --json
C:\Python314\python.exe -m app.cli antigravity sync --client cli-antigravity-byom --unlock-orchestrator --json
C:\Python314\python.exe -m app.cli antigravity sync --unlock-orchestrator=false --json
C:\Python314\python.exe -m app.cli antigravity unsync --json

# 2. Cấu hình Leg riêng cho Antigravity
C:\Python314\python.exe -m app.cli leg add --provider prov-openai --name "GPT-5 Codex (AGY)" --model-id gpt-5-codex --antigravity-json '{"enabled":true,"alias":"gpt-5-codex","display_name":"GPT-5 Codex","roles":["orchestrator","executor"],"thinking_efforts":["low","medium","high"],"default_thinking":"high"}' --json
C:\Python314\python.exe -m app.cli leg update <leg_id> --antigravity-json '{"enabled":true,"alias":"qwen4-max"}' --json

# 3. ChatGPT Codex OAuth & Import ~/.codex/auth.json
C:\Python314\python.exe -m app.cli oauth chatgpt login --leg <leg_id> --json
C:\Python314\python.exe -m app.cli oauth chatgpt import-codex --leg <leg_id> --json
C:\Python314\python.exe -m app.cli oauth chatgpt status --leg <leg_id> --json
C:\Python314\python.exe -m app.cli oauth chatgpt usage --leg <leg_id> --force --json
C:\Python314\python.exe -m app.cli oauth chatgpt models --leg <leg_id> --json

# 4. Quét Local LLM (Ollama / LM Studio / vLLM / llama.cpp)
C:\Python314\python.exe -m app.cli catalog detect-local --json
C:\Python314\python.exe -m app.cli catalog detect-local --add --antigravity --json
```

### 7.2. REST API (`L4b_http`)
- **CloudCode / AICode Interception (`http_cloudcode_proxy`):**
  - `POST /v1internal:fetchAvailableModels`, `POST /v1internal:listExperiments`, `GET /v1alpha:fetchConfig`, và `ANY /v1internal/{rest:path}`, `ANY /v1alpha/{rest:path}`, `ANY /v1main/{rest:path}` (và `POST /v1internal:{action}`, `POST /v1alpha:{action}`, `POST /v1main:{action}`).
- **Data-Plane bổ sung (`http_proxy`):**
  - `POST /v1beta/models/{model:path}:countTokens`
  - `GET /v1beta/models` (trả danh sách model BYOM ở định dạng Gemini `models[]`)
- **Antigravity Control-Plane (`http_antigravity`, CSRF + `Permission.CATALOG_MUTATE` / `CATALOG_READ`):**
  - `GET /api/antigravity/status`
  - `POST /api/antigravity/sync` (body `{enabled?, client_id?, unlock_orchestrator?, model_prefix?, cli_settings_path?, ide_settings_path?}`)
  - `POST /api/antigravity/unsync`
- **ChatGPT OAuth Control-Plane (`http_oauth_chatgpt`):**
  - `POST /api/oauth/chatgpt/start` (body `{leg_id, existing_cred_id?, reconsent?}`)
  - `GET /api/oauth/chatgpt/status`
  - `POST /api/oauth/chatgpt/cancel`
  - `POST /api/oauth/chatgpt/import-codex` (body `{leg_id}`)
  - `GET /api/oauth/chatgpt/usage` (query `leg_id?`, `force?`)
  - `GET /api/oauth/chatgpt/models` (query `leg_id?`, `cred_id?`)
- **Local LLM Discovery (`http_catalog_probe`):**
  - `POST /api/catalog/detect-local` (query/body `add?: bool`, `antigravity?: bool`)

### 7.3. Giao diện Quản lý trên Web UI (`ui/`, Lit 3 Light DOM)
Bám đúng quy trình `d:\Code\nh-router\ui\AGENTS.md` và `COMPONENT-DEV-GUIDE.md`:
1. **Component mới `<nh-antigravity-sync-card>`** tại `ui/src/components/clients/antigravity-sync-card/` (tuân thủ đầy đủ 6 bước Atom-by-Atom: `spec.md` → test đỏ → `nh-antigravity-sync-card.ts` + `.styles.ts` → test xanh + Playwright → `APPROVED`), đặt ở đầu màn hình **Clients** (`screen-clients.ts`):
   - Hiển thị trạng thái 3 bề mặt (`Desktop App 2.0`, `Antigravity IDE`, `Antigravity CLI`), cảnh báo `settingsChanged` (chỉ nhắc khởi động lại Antigravity khi file trên đĩa thực sự đổi), chọn Client Antigravity BYOM, toggle `Unlock Orchestrator mode (free tiers)`, danh sách model BYOM đang xuất sang Antigravity, và nút `Đồng bộ ngay` / `Gỡ đồng bộ`.
2. **Màn hình Providers & Legs (`screen-providers.ts`, `screen-providers-dialogs.ts`):**
   - Nút **`Quét Local LLM`** trên thanh công cụ Providers gọi `POST /api/catalog/detect-local` và mở popover/dialog chọn runtime phát hiện được để thêm nhanh (có checkbox bật sẵn Antigravity).
   - Form Provider: thêm checkbox **`Không cần API key (Local LLM)`** (`extra.auth_optional`) và preset nhanh (`ChatGPT Codex`, `Ollama`, `LM Studio`, `vLLM`, `llama.cpp`).
   - Form Leg: thêm mục **`Google Antigravity (BYOM)`** gồm: switch `Xuất sang Antigravity`, `Alias`, `Display Name`, `Vai trò` (`Orchestrator` / `Executor`), `Mức Thinking` (`low`, `medium`, `high`, `xhigh`) và `Mặc định`.
   - Khối Credential của Leg (`<nh-oauth-row>` + `screen-providers.ts`): thêm nút **`Đăng nhập ChatGPT (Codex OAuth)`** (polling `GET /api/oauth/chatgpt/status`, hiển thị link fallback copy nếu popup không tự mở), nút **`Nhập ~/.codex/auth.json`**, và thanh **Quota ChatGPT trực tiếp (`5h` / `7d` + đếm ngược reset)** từ `/api/oauth/chatgpt/usage`.

---

## 8. Bẫy Đã Biết, Sai Lầm Đã Ghi Nhận & Điều Kiện Dừng

| ID | Bẫy / Sai lầm đã từng xảy ra (Verified) | Cách phòng tránh bắt buộc trong `nh-router` |
|---|---|---|
| **TRAP-01** | **Phát `thoughtSignature` synthetic trên Gemini wire → `HTTP 400 INVALID_THOUGHT_SIGNATURE`:** Khi chuyển giữa BYOM Executor và Gemini Orchestrator trong cùng phiên, Google từ chối chữ ký lạ. | Luôn chỉ phát `PLACEHOLDER_THOUGHT_SIGNATURE` base64 hợp lệ trên Gemini wire; lưu replay data trong RAM `gemini_replay_cache` / `InMemoryLRUSidecar`, tuyệt đối không nhét blob vào `thoughtSignature`. |
| **TRAP-02** | **IDE `One LS` bỏ qua `languageServerEnv`:** Antigravity IDE mặc định bật One LS khiến `GEMINI_API_KEY` không vào được language server (`"api key is required for Google AI backend"`). | Bắt buộc ghi `"codeiumDev.disableOneLS": true` cùng lúc với `jetski.cloudCodeUrl` và `codeiumDev.languageServerEnv` trong `settings.json` của IDE. |
| **TRAP-03** | **Đổi `auth_mode` `CHECK` constraint của SQLite bảng `providers`:** Làm hỏng migration DB cũ hoặc cần rebuild table rủi ro cao. | Giữ nguyên `CHECK (auth_mode IN ('api_key', 'oauth', 'both'))`, dùng `providers.extra_json.auth_optional = true` cho Local LLM không key. |
| **TRAP-04** | **Thêm tool ngoài làm gãy `test_b7_skill_tool_cli_parity`:** `test_arch_guard.py` khóa cứng đúng `EXPECTED_22_TOOLS` trong `cli_routing_draft/atom.py` & `SKILL.md`. | Đặt toàn bộ lệnh mới vào nhóm atom riêng (`cli_antigravity`, `cli_oauth_chatgpt`) và `cli_catalog_providers`; **KHÔNG** thêm tool ID giả vào `cli_routing_draft`. |
| **TRAP-05** | **Vi phạm trần dòng `L4b_http <= 120L` / `L0–L4a <= 250L` hoặc vi phạm DAG `Rule B4`:** Thêm route vào `http_proxy`/`http_catalog_probe` vượt 120 dòng sẽ fail `test_arch_guard.py`. | Tách router mới thành atom riêng (`http_cloudcode_proxy`, `http_antigravity`, `http_oauth_chatgpt`) và mount vào `app/main.py`; giữ `http_proxy` `<= 120L`. |
| **TRAP-06** | **`Rule B10` khóa `ui/`:** Khi chỉ phát triển Backend (`P0–P4`), chạy `test_arch_guard.py::test_b10_ui_untouched` sẽ fail nếu có file bẩn trong `ui/`. | Thực hiện xong toàn bộ Backend `P0–P4` rồi mới mở Pha `P5` cho `ui/` (hoặc cập nhật guard theo quy trình UI ở `P5`). |
| **TRAP-07** | **Shadow DOM hoặc thiếu `attribute: "kebab-case"` trong UI:** Vi phạm `ui/AGENTS.md` làm Playwright/agent không đọc được DOM. | Bắt buộc `createRenderRoot() { return this; }`, khai báo `attribute` tường minh cho prop camelCase, dùng CSS tokens ở `tokens.css`. |

### Điều kiện dừng bắt buộc khi triển khai
- **DỪNG NGAY** nếu `tests/atoms/test_arch_guard.py` fail ở `B1–B9` hoặc `test_b4_one_way_dag_and_no_http_sql`.
- **DỪNG NGAY** nếu phát hiện `handle_upstream_passthrough` làm biến đổi chữ ký `thoughtSignature` native của Google hoặc gửi OAuth token Google sang provider ngoài.
- **DỪNG NGAY** nếu `D:\Code\protocol-bridge` thiếu hỗ trợ cần thiết cho Codex Responses (`store=False`, `instructions`, `type="message"`) mà không có adapter rõ ràng ở `L3_protocol_bridge` — báo cáo cho người dùng trước khi chạm vào repo ngoài `d:\Code\nh-router`.

---

## 9. Mục "Chưa làm / Chưa verify"

- **Trạng thái hiện tại (`2026-12-02`):** Đây là tài liệu thiết kế **mới khởi tạo (`SPECIFIED / PROPOSED`)**.
- **Chưa làm:**
  - Chưa viết bất kỳ dòng code Python/TypeScript/SQLite migration nào cho tính năng Antigravity BYOM, ChatGPT Codex OAuth, hay Local LLM Auto-Detect trong `d:\Code\nh-router`.
  - Chưa tạo bảng `antigravity_settings` hoặc các cột `legs.antigravity_config_json`, `leg_credentials.oauth_meta_json`.
  - Chưa triển khai component `<nh-antigravity-sync-card>` trong `ui/` hay `D:/Code/nh-ui`.
- **Chưa verify:**
  - Chưa kiểm tra live với Antigravity Desktop App 2.0 / IDE / CLI `agy` thông qua `nh-router` (toàn bộ hành vi giao thức CloudCode/AICode & IDE settings dựa trên đọc mã nguồn `D:\Github\agy-byom` ngày `2026-12-02`).
  - Chưa chạy `pytest` hoặc `vitest` cho bản thiết kế `v0.6.0` này.
