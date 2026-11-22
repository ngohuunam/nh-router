# BACKEND-PLAN.md — Kế Hoạch & Đặc Tả Kỹ Thuật Backend NH Router (`0.2.0-plan-rev3`)

> [!WARNING]
> **[LEGACY / SUPERSEDED — 2026-11-22]:** Tài liệu này thuộc kế hoạch Backend mock `0.2.0` cũ (kế thừa `smart-ai-router` / `norm_atoms`).  
> Khi tái thiết Backend greenfield `v0.3.0` (`protocol-bridge 1.0.0`), **nguồn sự thật hiện hành** là: [`docs/BACKEND-REBUILD-PLAN.md`](BACKEND-REBUILD-PLAN.md), [`docs/backend/ATOM-DEV-GUIDE.md`](backend/ATOM-DEV-GUIDE.md) và [`app/AGENTS.md`](../app/AGENTS.md). File này chỉ giữ lại để tham chiếu DDL 16 bảng gốc và bảo toàn kiểm thử lịch sử `tests/test_design_spec.py`.

**Phiên bản kế hoạch:** `0.2.0-plan-rev3`  
**Ngày lập:** `2026-11-20` (vá `BR-01..10`, `BI-01..10`, đồng bộ kiến trúc Micro-Atom ≤ 250 dòng & CLI Agent-First `nhctl`)  
**Trạng thái:** Bản thiết kế hoàn chỉnh đã đóng các lỗ hổng bảo mật/đồng bộ/hợp đồng thiết kế, đồng bộ với `docs/ATOMIC-ARCHITECTURE-RULES.md`, sẵn sàng cho bước review cuối và triển khai mã nguồn `app/`.  
**Repo mục tiêu:** `d:\Code\nh-router`  
**Repo kế thừa (nguồn các module `GIỮ`):** `D:\Code\smart-ai-router` (phiên bản `2.7.77`, đã audit ở `d:\Code\nh-router\docs\BACKEND-AUDIT-2026-11-20.md`)

---

## Mục đích tài liệu (dành cho AI Agent Review & Triển khai)

Tài liệu này là **hợp đồng thiết kế nghiệp vụ & dữ liệu** của Backend `nh-router` (Python + FastAPI + SQLite + CLI `nhctl`), đi cặp với `d:\Code\nh-router\docs\ATOMIC-ARCHITECTURE-RULES.md` (quy chuẩn cắt Micro-Atom ≤ 250 dòng & CLI Agent-First). Một AI Agent chưa biết ngữ cảnh phiên trước có thể đọc trọn file này để:
1. Hiểu rõ kiến trúc Data Plane + Control Plane, mô hình phân quyền, bảo mật và đồng bộ dữ liệu.
2. Đối chiếu mọi yêu cầu từ bộ UI đã duyệt (`UI-SPEC.md`, `COMPONENTS.md`) và Agent Skill (`skills/routing-studio-agent/SKILL.md`).
3. Kiểm chứng rằng toàn bộ 10 lỗi/rủi ro thiết kế (`BR-01`..`BR-10`) và 10 cải tiến (`BI-01`..`BI-10`) từ `docs/BACKEND-AUDIT-2026-11-20.md §5` đã được xử lý triệt để trước khi viết code vào `d:\Code\nh-router\app\`.

### Tài liệu nguồn sự thật liên quan (đường dẫn tuyệt đối)
- Quy chuẩn kiến trúc Micro-Atom & CLI Agent-First (`nhctl`): `d:\Code\nh-router\docs\ATOMIC-ARCHITECTURE-RULES.md`
- Quy tắc nạp tự động cho Agent ở gốc repo: `d:\Code\nh-router\AGENTS.md`
- Đặc tả tổng thể: `d:\Code\nh-router\SPEC.md`
- Quyết định kiến trúc đã chốt: `d:\Code\nh-router\docs\DESIGN.md`
- Audit backend cũ & Phụ lục review Agent Z: `d:\Code\nh-router\docs\BACKEND-AUDIT-2026-11-20.md`
- Thông số 5 màn hình UI & hộp lệnh ⌘K: `d:\Code\nh-router\docs\design\UI-SPEC.md`
- Đặc tả 31 component dùng chung (`A`–`AE`): `d:\Code\nh-router\docs\design\COMPONENTS.md`
- Bề mặt tool cho agent & hộp lệnh ⌘K: `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md`

---

## 1. Bảng Đối Chiếu Kế Thừa Từ `smart-ai-router` v2.7.77 (Đo ngày `2026-11-20`)

Nguyên tắc lõi của `nh-router`: **Router chỉ định tuyến và ghi log siêu dữ liệu, không quản lý hay cắt xén context**.  
Kiểm kê trực tiếp trên cây `D:\Code\smart-ai-router\app\` ngày `2026-11-20` cho ra phán quyết rõ ràng cho từng nhóm module:

| Nhóm module | Đường dẫn tuyệt đối & kích thước thật tại repo cũ | Phán quyết | Ghi chú kỹ thuật & lý do |
|---|---|---|---|
| **Chuẩn hóa giao thức (Norm Atoms)** | `D:\Code\smart-ai-router\app\adapters\norm_atoms\anthropic_to_openai.py` (13.550 B)<br>`openai_to_anthropic.py` (17.736 B)<br>`openai_responses.py` (24.173 B)<br>`stream_translators.py` (12.188 B) | **GIỮ & BỌC LẠI** | Bê sang `d:\Code\nh-router\app\adapters\norm_atoms\`. Giữ nguyên chuyển đổi 2 chiều Anthropic ↔ OpenAI Chat ↔ OpenAI Responses và stream translators. |
| **Quản lý kết nối & Stream (B92–B95)** | `D:\Code\smart-ai-router\app\adapters\upstream_atoms\http_and_headers.py` (14.278 B)<br>`stream_capacity.py` (5.624 B)<br>`stream_graceful_close.py` (2.591 B)<br>`stream_executor.py` (35.444 B)<br>`non_stream_executor.py` (26.611 B)<br>`media_executor.py` (14.417 B)<br>B92 Uvicorn shutdown bridge trong `D:\Code\smart-ai-router\app\main.py` | **GIỮ LÕI STREAMING, TÁCH KHỎI ROUTER CŨ** | Kế thừa nguyên vẹn shared `httpx.AsyncClient` pool, `stream_slot()` + `release_attempt()` (B95 chống rò `CLOSE-WAIT`), `graceful_close_chunks()` (B73 đóng stream an toàn sau byte đầu tiên), và B92 shutdown bridge tránh treo 13 phút khi SSE đang mở. Bọc kiểm tra `validate_outbound_url` (BR-03) và thay phần chọn đường/failover bằng `routing_engine` & `error_script_runner` mới. |
| **Nhận diện cạn ví & OAuth refresh wait** | `D:\Code\smart-ai-router\app\adapters\upstream_atoms\failover_policy.py` (19.928 B) | **GIỮ BÀI HỌC, VIẾT LẠI ENGINE** | Giữ `_is_insufficient_funds` / `_is_insufficient_funds_from_text` (B28/BUG-01), tham số tham chiếu `_SHORT_COOLDOWN_WAIT_S = 15.0`, `_OAUTH_REFRESH_WAIT_S = 120.0`, `_OAUTH_POLL_INTERVAL_S = 3.0`, đồng bộ OAuth pool trước khi gọi (B78). Bỏ cơ chế failover toàn cục cũ, tách rõ scope key vs provider quota (BR-10). |
| **Tính chi phí, dự báo cache & Wallet Probe** | `D:\Code\smart-ai-router\app\core\pm_atoms\cost_calculator.py` (25.177 B)<br>`wallet_probe.py` (29.386 B)<br>`session_tracker.py` (15.622 B) | **GIỮ & MỞ RỘNG** | Giữ công thức tính `cost_vnd`, `official_cost_vnd`, `saved_vnd`, đối soát hóa đơn, `compute_session_fingerprint` (B10 seed dùng `client_id`), `compute_prefix_hash`, `extract_active_user_prompt` (B17/B27), `_wallet_numbers_from_body` (đọc `available_vnd`/`required_vnd` từ 402), và tỷ giá quy đổi đo thật từ 403 hóa đơn B31/B68 (`1 Credit = 1 CNY = 0.149925 USD`). Ghi hạch toán ở cấp attempt (BI-05) và mở rộng lên cấp Provider (`topup` + `subscription`). |
| **7 Client Harness Adapters** | `D:\Code\smart-ai-router\app\core\harness_atoms\*` (`claude_code`, `cline`, `codex`, `hermes`, `qwen`, `mausbot`, `generic`)<br>`D:\Code\smart-ai-router\app\api\client_harness_endpoints.py` (10.892 B) | **BỎ HOÀN TOÀN** | **Chốt ngày `2026-11-20`:** Không dùng harness adapter can thiệp cấu hình ứng dụng client. Client trong `nh-router` chỉ là thực thể định danh bằng token (`sk-client-...`) ở trang Clients (`UI-SPEC §15`) và gán 4 ô loại request. |
| **Router động & Dashboard cũ** | `D:\Code\smart-ai-router\app\core\router_atoms\*`<br>`D:\Code\smart-ai-router\app\static\*`<br>Cấu hình chia đôi `providers.json` + SQLite (`BA-01`) | **BỎ HOÀN TOÀN** | Làm mới 100% theo mô hình dây khai báo (template), cổng thuộc tính AND, kịch bản lỗi từng leg, bản nháp/commit có `version`, UI Lit (`tokens.css`). |

---

## 2. Đã Nói SAI / Giả Định Cũ Lệch → Quyết Định Chuẩn (Anti-Regression)

Mọi agent triển khai hoặc review bắt buộc đối chiếu 8 điểm chốt dưới đây để không lặp lại lỗi của bản cũ hoặc hiểu sai spec UI:

| # | Giả định cũ / Dễ hiểu nhầm (SAI) | Quy chuẩn bắt buộc của NH Router (ĐÚNG) | Nguồn |
|---|---|---|---|
| 1 | Lưu Provider/Key trong `providers.json` và Client/Log trong SQLite (`BA-01`). | **Một nguồn sự thật duy nhất trong SQLite** (13 bảng chính + bảng audit/tag, WAL mode, không sinh `.bak`/`.tmp`). | `BACKEND-AUDIT §3.14` |
| 2 | Cần giữ 7 client harness adapters (`harness_atoms`) để hỗ trợ Claude Code, Cline, Codex... | **BỎ hẳn `harness_atoms`**. Mọi client gọi qua chuẩn OpenAI/Anthropic kèm Bearer token của client; chỉ chuẩn hóa giao thức ở `norm_atoms`. | Chốt User `2026-11-20` |
| 3 | Token của client là bí mật cần che dạng `sk-••••••••x7f2` và ghi lịch sử xem (hoặc lưu trần vào logs/export). | **Dung hòa `BR-02` với `UI-SPEC §15`:** Chỉ **API key của Provider** mới là bí mật chuẩn `COMPONENTS §R` (che còn 4 ký tự cuối, hiện tối đa 30s chỉ cho `ui_admin` sau xác nhận + ghi `key_reveal_logs`, không bao giờ trả full key cho agent/OAuth). Còn **Token của Client** KHÔNG phải bí mật ở màn hình Clients cho `ui_admin` (`UI-SPEC §15`: xem/sao chép tự do, không xác nhận, không lịch sử xem) — **NHƯNG để tránh rò rỉ (`BR-02`)**: DB lưu `token_hash` (tra cứu O(1)) + `token_ciphertext` (chỉ giải mã khi `ui_admin` đọc trang Clients), **bỏ hoàn toàn cột `client_token` khỏi `request_logs`, file export, SSE và context trả cho Agent/Assistant**. | `UI-SPEC §15`, `COMPONENTS §R`, `BR-02` |
| 4 | Mọi chỉnh sửa trên web UI đều phải vào bản nháp (`draft`). | Trang **Providers & Keys** (thêm/sửa/bật-tắt/xóa Provider, Leg, Key) lưu **trực tiếp vào catalog** (kèm tăng `entity_revision`). Chỉ **Routing Studio** (template, thứ tự lane, leg trong dây, cổng thuộc tính, kịch bản lỗi) và **ma trận gán / sửa / xóa client đã tắt ở trang Clients** mới đi qua `draft → validate → simulate → commit`. | `UI-SPEC §10, §12, §13, §15`, `BR-07` |
| 5 | Cổng chặn (`gate_blocked`), lỗi `4xx` do client gửi sai, hoặc leg đầu lỗi nhưng leg sau cứu được đều tính vào "Lỗi 24h" và nhuộm đỏ dòng log. | **4 trạng thái tách biệt:** (a) Cổng chặn → nhảy êm leg kế, ghi `attempt_kind='gate_blocked'`, hiện `⛔ cổng: ...`, **KHÔNG tính lỗi**; (b) `4xx` phía client → badge xám trung tính, **KHÔNG tính lỗi router**; (c) Failover cứu được (`recovered`) → nền trắng bình thường, badge 200, dấu `✕` chỉ ở cột Đường đi; (d) Thất bại cuối cùng (`final_error`) → mới nhuộm đỏ và tính vào KPI lỗi router. | `UI-SPEC §14, §17` |
| 6 | Gặp `stream_error` (upstream đứt sau khi đã đẩy chunk đầu tiên về client) thì `retry` hoặc `next_leg`. | **Cấm retry hoặc failover sau khi stream đã phát byte/chunk đầu tiên (`stream_started=True`)** vì sẽ ghép nối hai câu trả lời vào cùng một luồng. Preset chuẩn đặt `stream_error → [stop]` (gọi `graceful_close_chunks` B73 rồi dừng); nếu `validate`/`set_error_script` thấy `retry` ở `stream_error` phải phát cảnh báo đỏ rõ nghĩa. | `UI-SPEC §11`, `stream_graceful_close.py` |
| 7 | Hộp lệnh ngôn ngữ tự nhiên `⌘K` phân tích xong thì áp dụng thẳng vào router (hoặc chỉ chặn bằng HTTP header). | Hộp lệnh `⌘K` chạy qua client nội bộ `"Assistant"` (gắn tag `"lệnh-ui"`), gọi trực tiếp service nội bộ với `InvocationContext(principal="internal_assistant")` — **server từ chối cứng (`403`)** `commit`, `undo_version`, `reveal_key` và direct catalog mutation (`BR-05`). Mọi đề xuất luôn dừng ở **bản nháp** (`draft_proposal`) chờ `ui_admin` bấm **Commit**. | `DESIGN §4`, `UI-SPEC §16`, `BR-05` |
| 8 | Giữ log 14 ngày và trả toàn bộ danh sách log/request con một lần về frontend. | Giữ log **60 ngày** (`LOG_RETENTION_DAYS = 60`). Logs bắt buộc phân trang phía server (`25/50/100`, max `200`). Chi tiết `attempts` lazy-load theo `request_id`. Ở chế độ Theo lượt prompt, mở rộng lượt chỉ nạp **theo đợt 10 request con** (`offset`, `limit=10`) kèm dòng tổng đầu vùng mở rộng. | `UI-SPEC §14`, `COMPONENTS §W, §AD` |

---

### 2.1. Ma trận Phân quyền Control Plane & Trust Boundaries (`BR-01`, `BR-03`, `BR-04`, `BR-05`)

Mọi lời gọi vào `ControlPlaneService`, `CatalogService`, `LogsService` và SSE đều bắt buộc đi kèm đối tượng `InvocationContext` do tầng Auth tạo ra từ credential đã xác thực (**không bao giờ tin tham số `actor` hay header giả mạo do client tự khai**):

```python
@dataclass(frozen=True)
class InvocationContext:
    principal: Literal["proxy_client", "ui_admin", "external_agent", "internal_assistant"]
    actor_id: str                  # vd: "ui:loopback", "agent:claude-mcp", "assistant:cmdk", "client:cli-cline"
    csrf_verified: bool = False    # True khi qua kiểm tra Origin/Sec-Fetch-Site hoặc Bearer token
```

#### Bảng phân quyền Deny-by-Default (`BR-01`, `BR-05`)

| Nhóm thao tác / API / Tool | `proxy_client` | `ui_admin` | `external_agent` | `internal_assistant` (`⌘K`) |
|---|---|---|---|---|
| Data Plane `/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1/images/*`, `/v1/videos/*`, `/v1/models` | **ALLOW** (nếu client enabled) | **DENY (403)** (dùng token client) | **DENY (403)** | **ALLOW nội bộ** (chỉ client `Assistant`, `max_depth=1`) |
| Đọc trạng thái/thống kê (`get_route_state`, `list_catalog` masked, `get_leg_stats`, Dashboard, Logs, Export) | **DENY (403)** | **ALLOW** | **ALLOW** (chỉ masked/aggregated, **không** trả client token) | **ALLOW** (chỉ query tra cứu, không trả secret/token) |
| Xem danh sách Client kèm full `client.token` (`GET /api/clients`) | **DENY (403)** | **ALLOW** (`UI-SPEC §15`) | **DENY (403)** (chỉ nhận `token_masked`) | **DENY (403)** |
| Tạo/sửa bản nháp (`create_draft`, `create_template`, `clone_template`, `assign_template`, `add_leg`, `set_attribute`, `set_error_script`, `validate`, `simulate`, `diff`, `discard_draft`) | **DENY (403)** | **ALLOW** (mọi draft hoặc own) | **ALLOW** (chỉ draft có `owner_principal == actor_id`) | **ALLOW** (chỉ draft có `owner_principal == actor_id`) |
| Chốt thay đổi & Hoàn tác (`commit`, `undo_version`) | **DENY (403)** | **ALLOW** (`csrf_verified=True`) | **ALLOW** (với `commit` trên own draft; **DENY** `undo_version` nếu chưa cấu hình cho agent) | **CẤM CỨNG (403)** (`BR-05`) |
| Quản trị Catalog trực tiếp (`/api/providers*`, `/api/legs*`, `/api/keys*` trừ reveal, thêm/rotate/toggle client) | **DENY (403)** | **ALLOW** (`csrf_verified=True`) | **DENY (403)** (chỉ sửa cổng/script qua draft) | **CẤM CỨNG (403)** (`BR-05`) |
| Mở khóa bí mật API Key (`POST /api/keys/{cred_id}/reveal`) | **DENY (403)** | **ALLOW** (`confirmed=True`, chỉ `api_key`, `Cache-Control: no-store`, ghi `key_reveal_logs`) | **CẤM CỨNG (403)** | **CẤM CỨNG (403)** |
| Cấp ticket & kết nối SSE (`/api/events/ticket`, `/api/events`) | **DENY (403)** | **ALLOW** | **ALLOW** (read-only events, không chứa secret/token) | **DENY (403)** |

**Bảo vệ bổ sung cho trình duyệt (`ui_admin`):**
- Nếu `ROUTER_MASTER_KEY` được thiết lập: mọi `/api/*` yêu cầu Bearer `ROUTER_MASTER_KEY` hoặc session cookie `HttpOnly; SameSite=Strict`.
- Khi chạy local loopback không bật `ROUTER_MASTER_KEY`: mọi request thay đổi trạng thái (`POST`, `PUT`, `PATCH`, `DELETE`) trên `/api/*` **bắt buộc vượt qua Same-Origin/CSRF Guard** (`Origin` hoặc `Referer` khớp `LOCAL_ORIGIN_REGEX`, và `Sec-Fetch-Site` ∈ `{"same-origin", "none"}` nếu có).

#### Chính sách Outbound URL & Chống SSRF (`BR-03`)
Mọi URL rời khỏi máy chủ (`providers.base_url`, `balance_api_path`, `test-connection`, `remote-models`, `refresh-balance`, OAuth token endpoint) bắt buộc đi qua hàm `validate_outbound_url(url)`:
1. Chỉ cho phép scheme `https` (hoặc `http` nếu bật `ALLOW_INSECURE_LOCAL_UPSTREAM=true` trong `config.py`).
2. Phân giải DNS trước khi mở socket (`socket.getaddrinfo`) và kiểm tra mọi IP trả về bằng `ipaddress`: chặn toàn bộ `is_loopback`, `is_private`, `is_link_local` (bao gồm metadata cloud `169.254.169.254`), `is_multicast`, `is_reserved` — **ngoại trừ** các host nằm rõ trong whitelist `ALLOWED_LOCAL_UPSTREAM_HOSTS` (vd `localhost`, `127.0.0.1` cho Ollama/LM Studio cục bộ khi admin cho phép tường minh).
3. Ép `follow_redirects=False` trong `httpx.AsyncClient` cho mọi lời gọi mang credential (`Authorization`, `x-api-key`) để không bị redirect rò API key sang origin khác.
4. Nếu `PUT /api/providers/{id}` làm thay đổi scheme+host+port của `base_url` sang một origin khác, bắt buộc re-validate hoặc đánh dấu cảnh báo/vô hiệu hóa việc dùng lại credential cũ nếu người dùng chưa xác nhận.

#### Bảo vệ Bí mật tại chỗ & OAuth (`BR-04`)
1. `leg_credentials.secret_ciphertext`, `leg_credentials.oauth_refresh_ciphertext` và `clients.token_ciphertext` được mã hóa bằng **Authenticated Encryption (AES-256-GCM hoặc Fernet)** sử dụng khóa `NH_ROUTER_SECRET_KEY` nạp từ biến môi trường hoặc OS Keyring (**tuyệt đối không lưu khóa giải mã trong file SQLite**).
2. `POST /api/keys/{cred_id}/reveal`:
   - Chỉ cho `principal == "ui_admin"` với `confirmed=True`.
   - Từ chối HTTP `400/403` nếu `cred_type == "oauth"` (`COMPONENTS §U`: không bao giờ hiển thị OAuth token trong UI hay cho agent).
   - Đặt header `Cache-Control: no-store, no-cache, max-age=0` và `Pragma: no-cache`, ghi `key_reveal_logs(cred_id, leg_id, actor=ctx.actor_id, confirmed=1, revealed_at=now)`.
3. Luồng OAuth kết nối tài khoản provider: dùng `state` CSPRNG (32 bytes, TTL 10 phút, gắn với `actor_id`), `PKCE (code_challenge_method=S256)`, kiểm tra callback khớp `state` và hỗ trợ `revoke`/ngắt kết nối đặt lại `status='reauth_required'` + xóa ciphertext.

---

## 3. Kiến Trúc Tổng Thể & Mô Hình Đồng Bộ (Concurrency Model & Snapshot Publication)

```mermaid
flowchart TD
    subgraph Callers["Coding Agents & Bề mặt điều khiển (Authenticated Principals)"]
        CA["Coding Agents (principal: proxy_client)"]
        UI["Routing Studio UI (principal: ui_admin + CSRF Guard)"]
        AG["External Agent (principal: external_agent)"]
        CMD["Hộp lệnh ⌘K (principal: internal_assistant — Draft Only)"]
    end

    subgraph DataPlane["Data Plane (Proxy Runtime — Đọc In-Memory Snapshot O(1))"]
        AUTH["1. Auth & Client Guard (SHA-256 Token Lookup, chặn nếu client tắt)"]
        CLS["2. Input Classifier (TEXT_TOOL / VISION / IMAGE / VIDEO + max_output_tokens)"]
        MAT["3. Slot Resolver (Client × RequestType → Template; chưa nối → trả 422 ngay)"]
        GATE["4. Leg Attribute AND Gate (Active, Quota, Creds, Cap, Context, Output, Time Window)"]
        EXEC["5. Upstream Executor (SSRF Guard + Norm Atoms + B94/B95 Stream Capacity + B73 Graceful Close)"]
        ERR["6. Per-Leg Error Script Runner (Scope Key vs Provider Quota + Cursor Semantics)"]
        LOG["7. Shielded Async Attempt & Log Writer (No client_token + Redacted Errors)"]
    end

    subgraph ControlPlane["Control Plane (Unified Service Layer + Permission Matrix)"]
        CAT["Catalog Service (Providers, Legs, Creds, Wallet Probe — Bump entity_revision)"]
        DRF["Draft / Validate / Simulate / Diff / Commit / Undo Service (Optimistic Lock)"]
        ANL["Dashboard KPIs, Logs (60d, Request/Turn, Tags, Export)"]
        SSE["SSE Event Bus (/api/events + Heartbeat 10s + Single-Use Ticket)"]
    end

    DB[("SQLite WAL (Single Source of Truth)")]
    SNAP[("In-Memory Immutable RoutingSnapshot (version N, catalog_rev M)")]

    CA --> AUTH --> CLS --> MAT --> GATE
    MAT -. "Đọc snapshot không khóa" .-> SNAP
    GATE -- "Pass" --> EXEC
    GATE -- "Block (ghi gate_blocked, nhảy êm)" --> GATE
    EXEC -- "200 OK" --> LOG
    EXEC -- "Lỗi" --> ERR
    ERR -- "retry / next_key" --> EXEC
    ERR -- "next_leg" --> GATE
    ERR -- "stop / hết dây" --> LOG

    UI & AG & CMD --> DRF
    UI --> CAT & ANL
    DRF -- "Tx Commit → Atomic Swap" --> SNAP
    CAT -- "Tx Commit → Atomic Swap" --> SNAP
    DRF & CAT & LOG & ANL <--> DB
    DRF & CAT & LOG --> SSE --> UI
```

### Giao thức Xuất bản Transaction-to-Snapshot (`BI-02`) & Đồng bộ SQLite
1. **Kết nối SQLite**: Mở với `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000; PRAGMA auto_vacuum=INCREMENTAL;`. Dùng `threading.RLock()` cho các giao dịch ghi cấu hình/draft và hàng đợi ghi log có `drain_on_shutdown`.
2. **Thứ tự xuất bản bắt buộc (`DB Commit → Snapshot Publish → SSE Emit → HTTP ACK`)**:
   - Mọi mutation (`commit`, `undo`, hoặc direct save ở Providers & Keys) chạy bên trong `BEGIN IMMEDIATE` transaction.
   - Sau khi `conn.commit()` thành công (nâng `routing_version` hoặc `catalog_revision`), bên dưới `snapshot_publish_lock`, xây dựng `RoutingSnapshot` mới bất biến (immutable dataclass).
   - Chỉ hoán đổi con trỏ nếu `(new_version, new_catalog_rev) > (current.version, current.catalog_rev)` (chống đảo thứ tự).
   - Nếu quá trình dựng snapshot từ dữ liệu trong RAM gặp lỗi ngoại lệ, bắt buộc thực hiện `rebuild_snapshot_from_db()` đọc lại toàn bộ từ SQLite trước khi trả lỗi hoặc tiếp tục phục vụ — tuyệt đối không để snapshot lệch DB.
   - Sau khi snapshot mới đã có hiệu lực cho Data Plane, mới đẩy sự kiện vào hàng đợi SSE (`event_id` tăng đơn điệu) và trả response HTTP.
   - Khi khởi động ứng dụng (`lifespan` startup), luôn nạp `RoutingSnapshot` từ SQLite và dọn các trạng thái tạm hết hạn (vd `cooldown_until < now` → `active`).

---

## 4. Thiết Kế Schema SQLite Hợp Nhất (13 Bảng Chính + Bảng Audit/Tag — DDL Đầy Đủ)

Tệp triển khai dự kiến: `d:\Code\nh-router\app\db\schema.py`.

```sql
-- 1. Nhà cung cấp (lưu trực tiếp từ trang Providers & Keys)
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,                              -- vd: "prov-a"
    name TEXT UNIQUE NOT NULL,                        -- vd: "Provider A"
    prefix TEXT NOT NULL,                             -- vd: "A" -> sinh leg ID A-1, A-2...
    base_url TEXT NOT NULL,
    protocol TEXT NOT NULL CHECK (protocol IN ('openai', 'anthropic', 'gemini', 'other')),
    auth_mode TEXT NOT NULL CHECK (auth_mode IN ('api_key', 'oauth', 'both')),
    billing_mode TEXT NOT NULL CHECK (billing_mode IN ('topup', 'subscription')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
    -- Topup wallet fields (UI-SPEC §12, §13.1)
    balance_api_path TEXT NOT NULL DEFAULT '',
    poll_interval_sec INTEGER NOT NULL DEFAULT 300,
    topup_url TEXT NOT NULL DEFAULT '',
    last_balance_vnd REAL,
    last_balance_raw TEXT NOT NULL DEFAULT '',
    last_balance_at REAL,
    -- Subscription quota fields (UI-SPEC §12, §13.1)
    plan_name TEXT NOT NULL DEFAULT '',
    quota_unit TEXT NOT NULL DEFAULT 'tokens' CHECK (quota_unit IN ('requests', 'tokens')),
    quota_limit REAL NOT NULL DEFAULT 0,
    quota_used_api REAL,
    quota_source_note TEXT NOT NULL DEFAULT '',
    quota_used_at REAL,
    reset_day INTEGER NOT NULL DEFAULT 1,
    manage_url TEXT NOT NULL DEFAULT '',
    quota_exhausted_until REAL NOT NULL DEFAULT 0,    -- > now() khi subscription hết hạn mức kỳ (bỏ qua tới ngày reset)
    -- Health ping gần nhất
    last_ping_ms REAL,
    last_ping_status TEXT NOT NULL DEFAULT '',
    last_ping_at REAL,
    extra_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- 2. Leg = Provider + Model + thuộc tính cổng + kịch bản lỗi (có entity_revision chống xung đột BR-07)
CREATE TABLE IF NOT EXISTS legs (
    id TEXT PRIMARY KEY,                              -- ổn định, không theo vị trí (vd: "A-1", "B-1")
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    model_id TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    entity_revision INTEGER NOT NULL DEFAULT 1,       -- tăng mỗi khi sửa trực tiếp catalog hoặc commit override
    key_generation INTEGER NOT NULL DEFAULT 1,        -- tăng mỗi khi thêm/xóa/rotate credential của leg (BR-10)
    -- Capabilities mặc định (catalog) & cấu hình cổng Allow/Block hiện hành:
    -- {"TEXT":{"supported":true,"mode":"allow"},"TOOL":{"supported":true,"mode":"allow"},...}
    catalog_capabilities_json TEXT NOT NULL,
    capabilities_json TEXT NOT NULL,
    max_context INTEGER NOT NULL DEFAULT 128000,
    allow_context_up_to INTEGER NOT NULL DEFAULT 128000,
    max_output INTEGER NOT NULL DEFAULT 8192,
    allow_output_up_to INTEGER NOT NULL DEFAULT 8192,
    -- Khung giờ giá: [{"id":"peak","label":"Cao điểm","start_hour":8,"end_hour":17,"tz_offset":7,"modifier":2.0,"mode":"allow"}]
    time_windows_json TEXT NOT NULL DEFAULT '[]',
    error_script_preset TEXT NOT NULL DEFAULT 'standard' CHECK (error_script_preset IN ('standard', 'persistent', 'fail_fast', 'custom')),
    -- Kịch bản lỗi 6 lớp: {"5xx":[...],"429":[...],"timeout":[...],"stream_error":[...],"key_exhausted":[...],"4xx":[...]}
    error_script_json TEXT NOT NULL,
    -- Đơn giá: {"currency":"USD","input_per_1m":3.0,"cached_per_1m":0.3,"output_per_1m":15.0,"flat_per_request_vnd":0.0}
    pricing_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_legs_provider ON legs(provider_id);

-- 3. Thông tin đăng nhập của Leg: API key hoặc tài khoản OAuth
-- Đã vá BR-08 (bỏ provider_id dư thừa -> suy ra qua legs) & BR-04 (mã hóa secret_ciphertext)
CREATE TABLE IF NOT EXISTS leg_credentials (
    id TEXT PRIMARY KEY,
    leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE CASCADE,
    cred_type TEXT NOT NULL CHECK (cred_type IN ('api_key', 'oauth')),
    label TEXT NOT NULL,
    secret_ciphertext TEXT NOT NULL,                  -- Mã hóa AEAD bằng NH_ROUTER_SECRET_KEY ngoài SQLite
    masked_value TEXT NOT NULL,                       -- luôn dạng "sk-••••••••x7f2" (4 ký tự cuối; OAuth = "")
    key_fingerprint TEXT NOT NULL,                    -- sha256 rút gọn để khớp lọc Logs & đối soát
    key_generation INTEGER NOT NULL DEFAULT 1,        -- chống stale failover đánh chết nhầm key vừa rotate (BR-10)
    oauth_email TEXT NOT NULL DEFAULT '',
    oauth_refresh_ciphertext TEXT NOT NULL DEFAULT '',-- Mã hóa AEAD; KHÔNG bao giờ trả qua UI hay Agent
    oauth_expires_at REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cooldown', 'dead', 'reauth_required')),
    cooldown_until REAL NOT NULL DEFAULT 0,
    last_used_at REAL,
    total_requests INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_creds_leg ON leg_credentials(leg_id, sort_order);
CREATE INDEX IF NOT EXISTS idx_creds_fp ON leg_credentials(key_fingerprint);

-- 4. Lịch sử mở khóa xem API key đầy đủ (COMPONENTS §R)
CREATE TABLE IF NOT EXISTS key_reveal_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cred_id TEXT NOT NULL,
    leg_id TEXT NOT NULL,
    actor TEXT NOT NULL,                              -- lấy từ ctx.actor_id đã xác thực
    confirmed INTEGER NOT NULL DEFAULT 1,
    revealed_at REAL NOT NULL
);

-- 5. Biến động số dư ví Provider (UI-SPEC §12)
CREATE TABLE IF NOT EXISTS wallet_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
    timestamp REAL NOT NULL,
    balance_vnd REAL NOT NULL,
    delta_vnd REAL NOT NULL DEFAULT 0.0,
    is_anomaly INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_wallet_prov_ts ON wallet_snapshots(provider_id, timestamp DESC);

-- 6. Template dây (1 template = 1 dây; sort_order = thứ tự chồng lane trên Studio)
CREATE TABLE IF NOT EXISTS templates (
    id TEXT PRIMARY KEY,                              -- vd: "tpl-chuan"
    name TEXT UNIQUE NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- 7. Danh sách leg có thứ tự trong từng template (PRIMARY KEY chặn trùng leg trong cùng dây)
CREATE TABLE IF NOT EXISTS template_legs (
    template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE RESTRICT,
    position INTEGER NOT NULL,
    PRIMARY KEY (template_id, leg_id)
);
CREATE INDEX IF NOT EXISTS idx_tpl_legs_pos ON template_legs(template_id, position);

-- 8. Client (ứng dụng gọi router)
-- Dung hòa BR-02 & UI-SPEC §15: tra cứu auth qua token_hash, trang Clients ui_admin giải mã token_ciphertext
CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY,                              -- vd: "cli-claude-code", "cli-assistant"
    name TEXT UNIQUE NOT NULL,
    token_hash TEXT UNIQUE NOT NULL,                  -- sha256(raw_token) dùng tra cứu Proxy O(1)
    token_ciphertext TEXT NOT NULL,                   -- mã hóa AEAD; chỉ giải mã cho ui_admin ở trang Clients (UI-SPEC §15)
    token_masked TEXT NOT NULL,                       -- dạng "sk-client-••••9f3a" cho bảng & non-admin view
    enabled INTEGER NOT NULL DEFAULT 1,
    is_internal INTEGER NOT NULL DEFAULT 0,           -- 1 cho client nội bộ "Assistant" của ⌘K
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- 9. Ma trận gán Client × Loại request -> Template (TEXT_TOOL bắt buộc)
CREATE TABLE IF NOT EXISTS client_assignments (
    client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
    template_id TEXT REFERENCES templates(id) ON DELETE RESTRICT,
    PRIMARY KEY (client_id, request_type)
);

-- 10. Trạng thái phiên bản, Bản nháp & Lịch sử Commit/Hoàn tác (vá BR-06, BR-07)
CREATE TABLE IF NOT EXISTS routing_state_meta (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    current_version INTEGER NOT NULL DEFAULT 1,
    catalog_revision INTEGER NOT NULL DEFAULT 1,      -- tăng mỗi khi catalog thay đổi trực tiếp
    updated_at REAL NOT NULL,
    updated_by TEXT NOT NULL DEFAULT 'system',
    summary TEXT NOT NULL DEFAULT 'Khởi tạo mặc định'
);

CREATE TABLE IF NOT EXISTS routing_drafts (
    draft_id TEXT PRIMARY KEY,
    base_version INTEGER NOT NULL,
    draft_revision INTEGER NOT NULL DEFAULT 1,        -- tăng mỗi khi áp op vào draft (BR-06)
    owner_principal TEXT NOT NULL,                    -- actor sở hữu draft (BR-01)
    state_json TEXT NOT NULL,                         -- leg_overrides lưu field-level delta + base_entity_revision (BR-07)
    ops_json TEXT NOT NULL DEFAULT '[]',              -- Nhật ký các thao tác đã áp vào nháp
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'committed', 'discarded', 'invalidated')),
    created_by TEXT NOT NULL DEFAULT 'user',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS routing_versions (
    version INTEGER PRIMARY KEY,
    snapshot_json TEXT NOT NULL,                      -- CHỈ chứa cấu hình định tuyến (KHÔNG chứa token/secret)
    diff_summary TEXT NOT NULL,
    diff_lines_json TEXT NOT NULL DEFAULT '[]',
    committed_by TEXT NOT NULL,
    committed_at REAL NOT NULL
);

-- 11. Phiên & Theo dõi lượt prompt (kế thừa session_tracker v2.7.77)
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    prefix_hash TEXT NOT NULL DEFAULT '',
    last_prompt_tokens INTEGER NOT NULL DEFAULT 0,
    last_output_tokens INTEGER NOT NULL DEFAULT 0,
    is_stale INTEGER NOT NULL DEFAULT 0,
    consecutive_errors INTEGER NOT NULL DEFAULT 0,
    total_requests INTEGER NOT NULL DEFAULT 0,
    last_active_ts REAL NOT NULL,
    turn_counter INTEGER NOT NULL DEFAULT 0,
    last_user_prompt_hash TEXT NOT NULL DEFAULT '',
    last_turn_id TEXT NOT NULL DEFAULT ''
);

-- 12. Nhật ký Request (giữ 60 ngày — đã vá BR-02 bỏ client_token & BI-08 turn_id không bao giờ rỗng)
CREATE TABLE IF NOT EXISTS request_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id TEXT UNIQUE NOT NULL,
    timestamp REAL NOT NULL,
    session_id TEXT NOT NULL,                         -- không rỗng (fallback 'sess_' || request_id)
    turn_id TEXT NOT NULL,                            -- không rỗng (fallback 'single_' || request_id, tránh gộp nhầm BI-08)
    client_id TEXT NOT NULL DEFAULT '',
    client_label TEXT NOT NULL DEFAULT '',            -- snapshot tên tại lúc chạy để lọc được kể cả sau khi xóa client
    request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
    template_id TEXT NOT NULL DEFAULT '',
    template_name TEXT NOT NULL DEFAULT '',
    provider_id TEXT NOT NULL DEFAULT '',
    leg_id TEXT NOT NULL DEFAULT '',
    model_id TEXT NOT NULL DEFAULT '',
    protocol TEXT NOT NULL DEFAULT '',
    config_version INTEGER NOT NULL DEFAULT 1,
    path_summary TEXT NOT NULL DEFAULT '',            -- tối đa 3 leg rút gọn (COMPONENTS §V): "A-1 ✕ 5xx → B-1"
    path_full TEXT NOT NULL DEFAULT '',               -- chuỗi đầy đủ toàn bộ chặng
    outcome_category TEXT NOT NULL CHECK (
        outcome_category IN ('success', 'recovered', 'final_error', 'client_4xx', 'gate_blocked_all', 'client_disabled', 'unassigned_type')
    ),
    status_code INTEGER NOT NULL DEFAULT 200,
    final_error_class TEXT NOT NULL DEFAULT '',
    final_error_message TEXT NOT NULL DEFAULT '',     -- ĐÃ SANITIZE che mọi secret/Bearer token
    input_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    predicted_cached_tokens INTEGER NOT NULL DEFAULT -1,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_vnd REAL NOT NULL DEFAULT 0.0,               -- Tổng cost_vnd từ mọi request_attempts (BI-05)
    official_cost_vnd REAL NOT NULL DEFAULT 0.0,
    saved_vnd REAL NOT NULL DEFAULT 0.0,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    key_fingerprint TEXT NOT NULL DEFAULT '',
    key_masked TEXT NOT NULL DEFAULT '',
    is_off_peak INTEGER NOT NULL DEFAULT 0,
    peak_multiplier REAL NOT NULL DEFAULT 1.0,
    verification_status TEXT NOT NULL DEFAULT 'unverified' CHECK (verification_status IN ('matched', 'mismatch', 'unverified')),
    verification_note TEXT NOT NULL DEFAULT '',
    provider_request_id TEXT NOT NULL DEFAULT '',
    client_request_id TEXT NOT NULL DEFAULT '',
    prefix_hash TEXT NOT NULL DEFAULT '',
    since_prev_request_s REAL NOT NULL DEFAULT -1.0,
    user_prompt TEXT NOT NULL DEFAULT '',
    route_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_logs_ts ON request_logs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_turn ON request_logs(session_id, turn_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_client_ts ON request_logs(client_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_leg_ts ON request_logs(leg_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_outcome_ts ON request_logs(outcome_category, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_logs_vstatus ON request_logs(verification_status);

-- 13. Nhật ký từng lần thử / cổng chặn + Hạch toán chi phí cấp Attempt (BI-05)
CREATE TABLE IF NOT EXISTS request_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_log_id INTEGER NOT NULL REFERENCES request_logs(id) ON DELETE CASCADE,
    attempt_no INTEGER NOT NULL,
    leg_id TEXT NOT NULL,
    provider_id TEXT NOT NULL DEFAULT '',
    model_id TEXT NOT NULL DEFAULT '',
    key_fingerprint TEXT NOT NULL DEFAULT '',
    key_masked TEXT NOT NULL DEFAULT '',
    attempt_kind TEXT NOT NULL CHECK (attempt_kind IN ('gate_blocked', 'upstream_call')),
    gate_reason TEXT NOT NULL DEFAULT '',             -- vd: "TEXT Block", "Context 210k > 200k"
    status_code INTEGER NOT NULL DEFAULT 0,
    error_class TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',           -- ĐÃ SANITIZE che mọi secret/Bearer token
    script_action TEXT NOT NULL DEFAULT '',           -- vd: "5xx → Thử lại ×1", "→ chuyển Leg kế"
    input_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_vnd REAL NOT NULL DEFAULT 0.0,               -- Hạch toán thật của attempt này (kể cả khi sau đó failover)
    official_cost_vnd REAL NOT NULL DEFAULT 0.0,
    saved_vnd REAL NOT NULL DEFAULT 0.0,
    applied_pricing_json TEXT NOT NULL DEFAULT '{}',  -- Snapshot đơn giá & multiplier lúc chạy attempt
    provider_request_id TEXT NOT NULL DEFAULT '',
    billing_certainty TEXT NOT NULL DEFAULT 'exact' CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled')),
    latency_ms REAL NOT NULL DEFAULT 0.0,
    timestamp REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attempts_log ON request_attempts(request_log_id, attempt_no);

-- Bảng phụ trợ Tag cho Request & Lượt prompt (COMPONENTS §Y)
CREATE TABLE IF NOT EXISTS log_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL CHECK (target_type IN ('request', 'turn')),
    target_id TEXT NOT NULL,                          -- request_id hoặc "<session_id>::<turn_id>"
    tag TEXT NOT NULL,
    color_index INTEGER NOT NULL DEFAULT 0,           -- 0..7 bảng 8 màu cố định của UI
    created_at REAL NOT NULL,
    UNIQUE(target_type, target_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_tags_target ON log_tags(target_type, target_id);
CREATE INDEX IF NOT EXISTS idx_tags_tag ON log_tags(tag);
```

---

## 5. Đặc Tả Thuật Toán Lõi (Data Plane & Control Plane)

### 5.1. Phân loại đầu vào (`app/core/classifier.py` — đã vá `BR-09`)

Dùng chung một `RequestProfile` typed cho cả live proxy và `simulate()`:

```python
@dataclass(frozen=True)
class RequestProfile:
    request_type: Literal["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"]
    required_capabilities: frozenset[str]
    estimated_context_tokens: int
    requested_max_output: Optional[int]   # None = không khai báo; 0 = khai báo tường minh = 0 (BR-09)
    has_tool: bool

def classify_request(endpoint_path: str, payload: dict) -> RequestProfile:
    if "/images/generations" in endpoint_path:
        return RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)
    if "/videos/generations" in endpoint_path:
        return RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)

    has_image = _payload_contains_image(payload)  # image_url, type=="image", type=="input_image", source.type=="base64"
    has_tool = bool(payload.get("tools") or payload.get("functions"))
    if has_image:
        caps = frozenset({"VISION"} | ({"TOOL"} if has_tool else set()))
        req_type = "VISION"
    else:
        caps = frozenset({"TEXT"} | ({"TOOL"} if has_tool else set()))
        req_type = "TEXT_TOOL"

    # BR-09: Đọc đủ max_output_tokens (OpenAI Responses API), max_completion_tokens, và max_tokens
    raw_max_out = None
    for key in ("max_output_tokens", "max_completion_tokens", "max_tokens"):
        if key in payload and payload[key] is not None:
            raw_max_out = int(payload[key])
            break

    return RequestProfile(
        request_type=req_type,
        required_capabilities=caps,
        estimated_context_tokens=_estimate_tokens(payload),
        requested_max_output=raw_max_out,
        has_tool=has_tool,
    )
```

### 5.2. Tra dây & Xử lý các lỗi đầu vào (trước khi vào cổng leg)
1. **Xác thực Client Token** (`sha256(bearer)` tra trong `snapshot.token_hash_map`): không tìm thấy client → trả HTTP `401`.
2. **Client bị tắt (`client.enabled == False`)**: từ chối ngay HTTP `403`, ghi `request_logs` với `outcome_category = 'client_disabled'` (không tính vào lỗi router theo `UI-SPEC §15`).
3. **Ô `(client_id, request_type)` chưa nối template (`template_id is None`)**: trả lỗi ngay HTTP `422` (`"Loại request <type> chưa được nối template cho client <name>"`), ghi log `outcome_category = 'unassigned_type'` (`DESIGN §1`, `UI-SPEC §15`).

### 5.3. Cổng thuộc tính AND Gate & Khung giờ giá (`app/core/gate_evaluator.py` — đã vá `BI-04`, `BI-07`)

Dùng chung hàm `evaluate_leg_gate(leg, provider, profile, at_utc)` cho cả Data Plane và `simulate()`:
1. `provider.status == 'paused'` hoặc `not leg.enabled` → **Block**: `"Leg/Provider đang tạm dừng"`.
2. `provider.billing_mode == 'subscription'` và `provider.quota_exhausted_until > at_utc.timestamp()` → **Block**: `"Hết quota subscription tới ngày reset"` (`UI-SPEC §12`).
3. Toàn bộ credential của leg đều không khả dụng (`dead` hoặc `reauth_required`, hoặc chỉ còn key `cooldown > _SHORT_COOLDOWN_WAIT_S` không chờ được) → **Block**: `"Không có key/OAuth khả dụng"` (`UI-SPEC §12`).
4. Với từng `cap` trong `profile.required_capabilities`:
   - `leg.capabilities[cap].supported == False` → **Block**: `f"Không có {cap}"`.
   - `leg.capabilities[cap].mode == 'block'` → **Block**: `f"{cap} Block"`.
5. `profile.estimated_context_tokens > leg.allow_context_up_to` → **Block**: `f"Context {tokens} > {allow_up_to}"`.
6. Nếu `profile.requested_max_output is not None` và `profile.requested_max_output > leg.allow_output_up_to` → **Block**: `f"Max output {out} > {allow_output_up_to}"` (`BR-09`).
7. **Khung giờ giá (`time_windows` — đã vá `BI-07`)**:
   - Đổi `at_utc` sang giờ địa phương theo `tz_offset` của cửa sổ (hỗ trợ float, mặc định `+7`).
   - Hỗ trợ cả cửa sổ trong ngày (`start_hour < end_hour`, khớp khi `start <= hour < end`) lẫn **cửa sổ qua nửa đêm** (`start_hour > end_hour`, vd `22` → `6`, khớp khi `hour >= start or hour < end`).
   - Do `validate()` đã chặn 2 cửa sổ chồng lấn (`overlap`) trên cùng một leg, tại mọi thời điểm chỉ khớp tối đa 1 cửa sổ:
     - Khớp cửa sổ có `mode == 'block'` → **Block**: `f"Khung giờ {window.label} Block"`.
     - Khớp cửa sổ có `mode == 'allow'` → **Pass**, gắn `price_modifier = window.modifier`.
     - Không khớp cửa sổ nào → **Pass**, mặc định `price_modifier = 1.0`.

Trượt cổng → ghi một bản ghi `request_attempts(attempt_kind='gate_blocked', gate_reason=...)`, nối vào chuỗi đường đi dạng `"A-2 ⛔ cổng: TEXT Block"` và nhảy êm sang leg kế. Nếu mọi leg trong dây đều bị cổng chặn → ghi `outcome_category = 'gate_blocked_all'`, trả HTTP `503`.

### 5.4. Phân loại lỗi & Máy trạng thái kịch bản lỗi từng leg (`app/core/error_script_runner.py` — vá `BR-10`, `BI-06`)

**Thứ tự phân loại lỗi chuẩn (`classify_upstream_failure` — ordered & exhaustive, không bỏ sót HTTP code):**
1. Nếu `stream_started == True` (lỗi sau khi đã gửi chunk đầu tiên cho client) → **`stream_error`** (ép dừng qua `graceful_close_chunks` B73, cấm retry).
2. Nếu là `httpx.TimeoutException` hoặc timeout chờ TTFT → **`timeout`**.
3. Nếu HTTP `402` hoặc `401/403`:
   - Kiểm tra `_is_insufficient_funds_from_text(body)` và `provider.billing_mode`:
     - Nếu `provider.billing_mode == 'subscription'` và khớp dấu hiệu hết hạn mức/quota → thuộc phạm vi **`provider_quota_exhausted`** (cập nhật `providers.quota_exhausted_until = next_reset_ts(provider.reset_day)`, **KHÔNG** gọi `mark_key_dead`, chuyển thẳng `next_leg` để bảo vệ credential dùng chung — `BR-10`).
     - Nếu `402` hoặc hết tiền ví (`_is_insufficient_funds`) → **`key_exhausted`**.
     - Nếu `401/403` do token/API key bị thu hồi hoặc sai → **`credential_failure`** (nếu OAuth → đặt `reauth_required` và kích hoạt refresh/poll tối đa 120s như B80b nếu có refresh token; nếu API key → chạy theo script của nhóm `key_exhausted` kèm kiểm tra `attempt.key_generation == cred.key_generation` trước khi đổi trạng thái key).
4. Nếu HTTP `429` → **`429`**.
5. Nếu HTTP `400..499` khác → **`4xx`** (`client_4xx` nếu payload lỗi cú pháp/tham số không hợp lệ, mặc định script `[stop]`, trả nguyên status 4xx cho client và không tính vào tỉ lệ lỗi router).
6. Nếu HTTP `500..599` hoặc lỗi mạng/socket trước khi nhận header → **`5xx`**.

**3 Preset mặc định & Luật kiểm chứng (`UI-SPEC §11`):**
- **`standard` (Chuẩn)**: `5xx: [retry(1), next_leg]`, `429: [cooldown_key(15s), next_key, next_leg]`, `timeout: [next_leg]`, `stream_error: [stop]`, `key_exhausted: [mark_key_dead, next_key, next_leg]`, `4xx: [stop]`.
- **`persistent` (Kiên trì)**: `5xx: [retry(2), next_key, next_leg]`, `429: [cooldown_key(15s), next_key, retry(1), next_leg]`, `timeout: [retry(1), next_leg]`, `stream_error: [stop]`, `key_exhausted: [mark_key_dead, next_key, next_leg]`, `4xx: [stop]`.
- **`fail_fast` (Dừng ngay)**: tất cả 6 lớp → `[stop]`.

**Ngữ nghĩa con trỏ & Bộ đếm (`BI-06`):**
1. Khi vào một leg với key `K_i` (có `key_generation`), khởi tạo `key_retry_count = 0`, `script_cursor = 0` và `tried_keys = {K_i.id}`.
2. Khi lần gọi trên `K_i` thất bại ở lớp `E`, đọc chuỗi `steps = leg.error_script[E]` bắt đầu từ `step_idx = 0`:
   - `retry(times)`: nếu `key_retry_count < times` và `leg_attempts < MAX_ATTEMPTS_PER_LEG (6)` và `total_attempts < MAX_TOTAL_ATTEMPTS (24)` và `not stream_started`: tăng `key_retry_count += 1` và gọi lại `K_i`. Nếu đã đạt `times`, con trỏ tiến sang bước kế trong `steps`.
   - `cooldown_key(seconds)`: chỉ cập nhật `K_i` nếu `attempt.key_generation == current_key_generation`, đặt `status='cooldown'`, `cooldown_until = now + seconds`, rồi tiến sang bước kế trong `steps`.
   - `mark_key_dead`: chỉ cập nhật `K_i` nếu `attempt.key_generation == current_key_generation`, đặt `status='dead'`, rồi tiến sang bước kế trong `steps`.
   - `next_key`: tìm key `active` tiếp theo của leg không nằm trong `tried_keys`. Nếu có `K_j`: chọn `K_j`, thêm vào `tried_keys`, reset `key_retry_count = 0` và thực thi lần gọi trên `K_j` (chịu trần `MAX_ATTEMPTS_PER_LEG = 6`). Nếu hết key khả dụng trong leg: tiến sang bước ngay sau `next_key` (`next_leg` hoặc `stop`).
   - `next_leg`: kết thúc leg hiện tại, chuyển sang leg kế tiếp trong dây của template (nếu đã ở leg cuối cùng → hết dây, trả lỗi cuối `502`/`504`).
   - `stop`: dừng toàn bộ dây ngay lập tức và trả lỗi cho client.
3. Khi chạm trần `MAX_ATTEMPTS_PER_LEG = 6` hoặc `MAX_TOTAL_ATTEMPTS = 24`, cưỡng bức nhảy `next_leg` (hoặc trả lỗi `502` nếu hết leg / chạm trần tổng).
4. **Bảo vệ bí mật trong Error Message:** Trước khi lưu `request_attempts.error_message` và `request_logs.final_error_message`, quét và thay thế mọi giá trị secret đang giải mã của leg và mọi token dạng `sk-...`/`Bearer ...` bằng `[REDACTED]`.

**Quy tắc tạo `path_summary` và `path_full` (`COMPONENTS §V`):**
- Thành công: `B-1` · Lỗi rồi chuyển tiếp: `A-1 ✕ 5xx` · Bị cổng chặn: `A-2 ⛔ cổng: TEXT Block`.
- Nối bằng `" → "` vào `path_full`. Nếu số chặng `<= 3`: `path_summary = path_full`; nếu `> 3`: rút gọn giữ chặng đầu + `"… (+{n - 2} leg)"` + chặng cuối.

### 5.5. Quy trình Bản nháp / Kiểm chứng / Mô phỏng / Diff / Commit / Hoàn tác (`app/core/control_plane.py` — vá `BR-06`, `BR-07`, `BI-01`, `BI-03`, `BI-04`)

```python
# Cấu trúc routing_drafts.state_json (BR-07: leg_overrides dùng field-level delta + base_entity_revision)
{
  "templates": [
    {"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": ["A-1", "B-1", "C-1"], "new_leg_ids": []}
  ],
  "leg_overrides": {
    "A-2": {
      "base_entity_revision": 3,
      "fields": {
        "capabilities": {"TEXT": {"supported": true, "mode": "block"}},
        "allow_context_up_to": 200000
      }
    }
  },
  "client_assignments": {
    "cli-cline": {"TEXT_TOOL": "tpl-tiet-kiem", "VISION": None, "IMAGE": None, "VIDEO": None}
  },
  "client_renames": {"cli-cline": "Cline Work"},
  "deleted_client_ids": ["cli-old-disabled"]
}
```

**Các luật `validate(draft_id)` (bắt buộc chạy trước khi `commit`):**
- **Errors (chặn commit)**:
  1. Client chưa bị đánh dấu xóa thiếu gán `TEXT_TOOL` hoặc gán `TEXT_TOOL = None`.
  2. Client trỏ tới `template_id` không tồn tại hoặc template rỗng dây `len(leg_ids) == 0`.
  3. Leg trong dây không còn tồn tại trong bảng `legs` (bị xóa từ trang Providers trong lúc mở draft).
  4. `leg.capabilities[cap].mode == 'allow'` trong khi `catalog_capabilities[cap].supported == False`.
  5. `allow_context_up_to > max_context` hoặc `allow_output_up_to > max_output` hoặc giá trị `<= 0`.
  6. `time_windows` trên cùng một leg có 2 cửa sổ chồng lấn giờ (`overlap`) hoặc `start_hour == end_hour` không hợp lệ (`BI-07`).
  7. `error_script` có lớp lỗi rỗng, không kết thúc bằng `next_leg` / `stop`, hoặc `mark_key_dead` đứng cuối.
  8. Xung đột `base_entity_revision` cho đúng các trường đã sửa trong `leg_overrides[leg_id].fields` nếu leg đó vừa bị trang Providers & Keys sửa trùng trường (`BR-07`).
- **Warnings (cảnh báo trên thanh mô phỏng / AI command card)**:
  1. Ô `(client, type)` đã gán template nhưng 100% leg trong template đó đang chặn đúng loại request của ô đó.
  2. Leg nằm trong dây đang bị tắt (`enabled=0`), provider `paused`, hoặc chưa có credential `active`.
  3. `stream_error` chứa hành động `retry`.

**Kiểm tra nghiêm ngặt khi `commit(ctx, draft_id, submitted_base_version, submitted_draft_revision)` (`BR-06`, `BR-07`):**
Trong cùng một transaction SQLite `BEGIN IMMEDIATE`:
1. Kiểm tra quyền theo Ma trận §2.1 (cấm `internal_assistant`, `proxy_client`).
2. Kiểm tra `draft.status == 'open'`; nếu `ctx.principal == 'external_agent'`, kiểm tra `draft.owner_principal == ctx.actor_id`.
3. Kiểm tra `draft.base_version == submitted_base_version == routing_state_meta.current_version` (nếu lệch → `409 Conflict`).
4. Kiểm tra `draft.draft_revision == submitted_draft_revision` (nếu draft bị sửa sau lần `simulate`/`diff` cuối → `409 Conflict`).
5. Chạy `validate(draft_id)` trên catalog hiện hành — có error thì trả `400`/`409`.
6. Áp dụng đồng bộ `templates`, `template_legs`, **patch-by-field** các `leg_overrides[leg_id].fields` lên `legs` (tăng `entity_revision += 1`), `client_assignments`, `clients` (`client_renames` và xóa client đã tắt trong `deleted_client_ids`, giữ nguyên `request_logs`).
7. Ghi `routing_versions(version = current_version + 1)`, cập nhật `routing_state_meta`, đánh dấu `draft.status = 'committed'`, thực hiện giao thức Snapshot Publication (`BI-02`), phát SSE `route_state_committed`.

**`undo_version(ctx, target_version)` (`BI-03`):**
- Chỉ cấp quyền cho `ui_admin` (`csrf_verified=True`).
- Đọc `routing_versions.snapshot_json` tại `target_version`, dựng cấu hình định tuyến khôi phục (CHỈ khôi phục `templates`, `template_legs`, `client_assignments`, và các `leg_overrides` cho leg còn tồn tại — **không** khôi phục credential, API key hay `client.token` cũ).
- Chạy `validate()` trên trạng thái catalog hiện hành; nếu có leg/client đã bị xóa làm dây mất hợp lệ thì chặn hoàn tác kèm thông báo chi tiết; nếu hợp lệ thì chốt thành **một version mới (`current_version + 1`)** với tóm tắt `"Hoàn tác về v<target_version>"`.

**`simulate(ctx, draft_id, request_profile)` (`BI-04`):**
- Dùng chung `classify_request`, `evaluate_leg_gate` và mô hình bước của `error_script_runner`.
- Hỗ trợ truyền `client_id` (mô phỏng đầy đủ cả check `client.enabled` → `403`, ô chưa nối → `422`, và qua dây) hoặc truyền `template_id` (preview dây ở Studio). Hỗ trợ `simulated_failures` dạng ordered list (`[{"leg_id": "A-1", "error_class": "5xx"}, ...]`) và trả kết quả phản ánh đúng 5 trạng thái (`200`, `403`, `422`, `503`, `502/504`). Không ghi DB (B26).

---

### 5.6. Vòng đời Log, Giữ log 60 ngày & Hiệu năng SQLite (`BI-05`, `BI-08`, `BI-09`, `BI-10`)

1. **Ghi nhận Exactly-Once khi Client hủy hoặc Shutdown (`BI-08`):**
   - Mỗi proxy request tạo một `RequestExecutionContext(flushed=False)`.
   - Mọi upstream attempt ghi ngay token, chi phí, `applied_pricing_json`, `provider_request_id`, `billing_certainty` vào danh sách attempt trong `RequestExecutionContext`.
   - Khối `finally` của handler/generator luôn gọi `await asyncio.shield(flush_request_log_once(ctx))` và `release_attempt()` (B95) để dù gặp `GeneratorExit`, `asyncio.CancelledError`, hay B92 shutdown, request + toàn bộ attempt vẫn được ghi đúng một lần.
2. **Không bao giờ gộp nhầm `turn_id` rỗng (`BI-08`):**
   - `session_id` luôn khác rỗng (mặc định `'sess_' + request_id` nếu không tính được fingerprint).
   - `turn_id` luôn khác rỗng (nếu không thuộc lượt hội thoại nhiều bước thì gán `'single_' + request_id`), tránh mọi request rời rạc dồn vào cùng một nhóm `('', '')` ở chế độ Theo lượt prompt.
3. **Retention 60 ngày theo lô (`BI-09`):**
   - Tác vụ nền định kỳ chạy xóa theo lô `LIMIT 1000` với `timestamp < now - 60*86400`: xóa `request_logs` (tự cascade xóa `request_attempts` nhờ FK `ON DELETE CASCADE`), xóa `log_tags` mồ côi (`target_type='request'` không còn trong `request_logs` hoặc `target_type='turn'` quá 60 ngày), và xóa `sessions` có `last_active_ts < cutoff`.
   - Các bảng audit/config (`routing_versions`, `key_reveal_logs`, `wallet_snapshots`) giữ theo chính sách dài hạn riêng (tối thiểu 180 ngày / 1.000 version gần nhất).
   - Ghi nhận metric `last_purge_at`, `last_purge_deleted_rows`, `last_purge_error` trong `/health`.
4. **SSE Heartbeat & Resync (`BI-10`):**
   - Ticket cấp qua `POST /api/events/ticket` có TTL 30 giây và **single-use** (tiêu thụ ngay khi mở SSE).
   - Server gửi `: heartbeat\n\n` mỗi **10 giây** (nhỏ hơn ngưỡng cảnh báo mất kết nối 15 giây ở `UI-SPEC §17`).
   - Mọi event đều gắn `id: <monotonic_seq>`; dùng hàng đợi giới hạn (`maxsize = 512`), tràn hàng đợi thì phát sự kiện `event: resync_required` để UI chủ động gọi REST đồng bộ lại.
5. **Chủ trương Materialize (`BI-10`):**
   - Chạy benchmark SQLite trên dataset giả lập **300.000 dòng `request_logs`** (60 ngày × 5.000 req/ngày) trước khi quyết định có thêm bảng `turns_summary` hay giữ nguyên `GROUP BY session_id, turn_id` với composite index `idx_logs_turn(session_id, turn_id, timestamp DESC)`.

---

## 6. Hợp Đồng 18+ Agent Tools & REST API Cho 5 Màn Hình + Hộp Lệnh ⌘K

### 6.1. Bề mặt Agent Tools (`POST /api/agent/tool` — Typed Contract & Alias `BI-01`, `SKILL.md §2`)

Service layer chuẩn hóa một Pydantic schema nguồn cho cả UI, `/api/agent/tool` và `⌘K`. Các alias trong `SKILL.md` (`template` ↔ `template_id`, `type` ↔ `request_type`, `{on, action, times, then}` ↔ danh sách bước chuẩn) được chấp nhận tại parser đầu vào và biên dịch về 1 dạng canonical duy nhất:

| Tên Tool | Tham số chính (canonical + alias) | Hành vi & Kiểm soát |
|---|---|---|
| `get_route_state` | `template_id?` (`template?`) | Trả `version`, `templates` (kèm legs, stats 24h, `assigned_to`), `legs`, `clients` × 4 ô. |
| `list_catalog` | — | Trả `providers`, `legs`, `credentials` (CHỈ `masked_value`, **cấm** `secret_ciphertext`/OAuth token). |
| `get_leg_stats` | `leg_id`, `window="24h"` | Trả `requests`, `success_rate`, `error_rate`, `cache_hit_pct`, `p95_latency_ms`, `failover_in_count`, `recent_error_15m_pct`. |
| `create_draft` | `base_version` | Mở bản nháp gắn `owner_principal = ctx.actor_id`; lệch version trả `409 Conflict`. |
| `create_template` | `draft_id`, `name` | Tạo template rỗng ở đầu chồng lane (`sort_order=0`), chặn trùng tên (`400`). |
| `clone_template` | `draft_id`, `from_template`, `name` | Nhân bản dây sang đầu chồng lane, chặn trùng tên. |
| `rename_template` | `draft_id`, `template_id`, `name` | Đổi tên template trong nháp, chặn trùng tên. |
| `reorder_templates` | `draft_id`, `template_ids[]` | Đổi thứ tự dọc các lane trên Studio. |
| `delete_template` | `draft_id`, `template_id` | Chặn (`409`) nếu còn ô `(client, type)` nào gán template này. |
| `assign_template` | `draft_id`, `client`, `request_type` (`type`), `template_id` | Chặn nếu client đang tắt (`UI-SPEC §15`); chặn `template_id=null` với `TEXT_TOOL`. |
| `add_leg` | `draft_id`, `template_id`, `leg_id`, `position?` | Kiểm tra `leg_id` tồn tại, chặn trùng trong cùng dây, đánh dấu `is_new_in_draft`. |
| `remove_leg` | `draft_id`, `template_id`, `leg_id` | Gỡ khỏi dây; ghi cảnh báo/cờ `is_destructive` nếu là leg cuối cùng của dây. |
| `move_leg` | `draft_id`, `template_id`, `leg_id`, `to_index` | Đổi thứ tự duyệt dây của leg trong template. |
| `set_attribute` | `draft_id`, `leg_id`, `attribute`, `mode` | Ghi vào `leg_overrides[leg_id].fields` kèm `base_entity_revision`. |
| `set_error_script` | `draft_id`, `leg_id`, `rules[]` / `dict`, `preset?` | Hỗ trợ cả cú pháp `{on, action, times, then}` và danh sách bước đầy đủ; lưu vào `leg_overrides`. |
| `discard_draft` | `draft_id` | Đóng draft thành `discarded`. |
| `validate` | `draft_id` | Trả `{valid: bool, errors: [...], warnings: [...]}`. |
| `simulate` | `draft_id?`, `request_profile` | Mô phỏng đường đi qua cổng và kịch bản lỗi bằng evaluator dùng chung (`BI-04`). |
| `diff` | `draft_id` | Trả `{changes_count, draft_revision, summary_lines: [...], affected_templates, affected_clients, is_destructive}`. |
| `commit` | `draft_id`, `base_version`, `draft_revision?` | Chốt phiên bản mới (cấm `internal_assistant` & `proxy_client`); kiểm tra chặt theo `BR-06`/`BR-07`. |

*(Bổ sung cho UI `ui_admin`: `stage_client_changes`, `undo_version` dùng chung service layer với bảng trên.)*

### 6.2. REST API Theo Màn Hình (`docs/design/UI-SPEC.md`)

1. **Proxy Endpoints (`app/api/proxy_endpoints.py` — `proxy_client`)**:
   - `GET /v1/models`
   - `POST /v1/chat/completions`, `POST /v1/messages`, `POST /v1/responses`
   - `POST /v1/images/generations`, `POST /v1/videos/generations`
2. **Routing Studio & Versions (`app/api/studio_and_agent_endpoints.py`)**:
   - `GET /api/studio/state`, `GET /api/studio/catalog`, `GET /api/studio/legs/{leg_id}/stats`
   - `POST /api/studio/drafts`, `GET /api/studio/drafts/{draft_id}`, `DELETE /api/studio/drafts/{draft_id}`
   - `POST /api/studio/drafts/{draft_id}/ops`
   - `POST /api/studio/drafts/{draft_id}/validate`, `POST /api/studio/drafts/{draft_id}/simulate`, `GET /api/studio/drafts/{draft_id}/diff`, `POST /api/studio/drafts/{draft_id}/commit`
   - `GET /api/studio/versions`, `POST /api/studio/versions/undo`
   - `POST /api/agent/tool`, `POST /api/command` (hộp lệnh ⌘K)
3. **Providers & Keys (`app/api/catalog_endpoints.py` — `ui_admin`, lưu thẳng catalog)**:
   - `GET /api/providers` (4 thẻ thống kê, providers + legs + masked keys/OAuth, `"Keys cần chú ý"`, `"Biến động số dư"`)
   - `POST /api/providers`, `PUT /api/providers/{id}`, `POST /api/providers/{id}/toggle`, `DELETE /api/providers/{id}` (khóa `409` nếu còn leg)
   - `POST /api/providers/test-connection`, `GET /api/providers/{id}/remote-models`, `POST /api/providers/{id}/refresh-balance` (bắt buộc qua `validate_outbound_url` `BR-03`)
   - `POST /api/legs`, `PUT /api/legs/{id}`, `POST /api/legs/{id}/toggle`, `DELETE /api/legs/{id}` (khóa `409` nếu còn trong `template_legs` hoặc `open` drafts)
   - `POST /api/legs/{id}/keys`, `PUT /api/keys/{cred_id}`, `DELETE /api/keys/{cred_id}`, `POST /api/keys/{cred_id}/test`
   - `POST /api/keys/{cred_id}/reveal` (`ui_admin` only, `confirmed=True`, chỉ `api_key`, `Cache-Control: no-store`, ghi `key_reveal_logs`), `GET /api/keys/reveal-history`
4. **Clients (`app/api/clients_endpoints.py` — `ui_admin`)**:
   - `GET /api/clients` (3 ô thống kê đầu trang, danh sách client giải mã `token_ciphertext` cho `ui_admin` theo `UI-SPEC §15`, 4 ô gán, `req_24h`, `cost_24h_vnd`)
   - `POST /api/clients` (bắt buộc chọn `TEXT_TOOL` template, tự sinh `sk-client-...`, lưu `token_hash` + `token_ciphertext` + `token_masked`)
   - `PUT /api/clients/{id}`, `POST /api/clients/{id}/toggle`, `POST /api/clients/{id}/rotate-token` (khóa `409` nếu client đang tắt), `DELETE /api/clients/{id}` (khóa `409` nếu client đang bật; khi đã tắt đưa vào draft/commit giữ nguyên log lịch sử)
5. **Dashboard & Logs (`app/api/dashboard_and_logs_endpoints.py`)**:
   - `GET /api/dashboard?window=24h` (4 thẻ KPI: `cache_hit`, `cost_today`, `errors_24h`, `cost_per_turn`; `live_activity` 8 request + 5 turns mới nhất; `charts`; `top_legs`; `by_client`; `by_provider`; `cache_drop_alert`)
   - `GET /api/logs/requests` (phân trang lazy `page`, `page_size` ∈ `{25,50,100}`, max `200`; 14 bộ lọc; **không chứa `client_token`**)
   - `GET /api/logs/requests/{request_id}` (lazy-load chi tiết + `attempts[]` kèm `cost_vnd`, `billing_certainty`)
   - `GET /api/logs/turns` (phân trang lazy theo `session_id, turn_id`)
   - `GET /api/logs/turns/{session_id}/{turn_id}/requests?offset=0&limit=10` (nạp đợt 10 request con + `turn_totals`)
   - `POST /api/logs/tags`, `DELETE /api/logs/tags`
   - `GET /api/logs/export?view=requests|turns&format=jsonl|csv|json` (mặc định `jsonl`, **không xuất secret/client_token**)
6. **Health & SSE (`app/main.py`)**:
   - `GET /health` (phiên bản BE/FE, `routing_version`, trạng thái provider, B95 `stream_capacity` gauge, `retention_status`)
   - `POST /api/events/ticket` (single-use TTL 30s), `GET /api/events` (SSE heartbeat 10s, `id: <seq>`, `resync_required`)

### 6.3. Hộp lệnh ngôn ngữ tự nhiên `⌘K` (`app/core/command_assistant.py` — vá `BR-05`)
- Dùng client nội bộ `"Assistant"` (`is_internal = 1`) gọi **trực tiếp qua hàm dispatch Python nội bộ** (không gọi loopback HTTP tránh deadlock worker=1 và giữ `max_depth = 1`), tự động gắn tag `"lệnh-ui"` trong `log_tags`.
- Mọi thao tác tool do model phân tích lệnh sinh ra đều thực thi với `InvocationContext(principal="internal_assistant", actor_id="assistant:cmdk")`: tầng service từ chối cứng mọi tool ngoài allowlist đọc/draft/validate/simulate/diff (`403`).
- Trả về đúng 1 trong 3 payload chuẩn cho UI (`COMPONENTS §AB`, `UI-SPEC §16`): `query_answer`, `clarification`, hoặc `draft_proposal` (kèm `draft_id`, `base_version`, `draft_revision` — chỉ `ui_admin` bấm **Commit** mới có hiệu lực).

---

## 7. Checklist & Điểm Nóng Cho AI Agent Reviewer Tìm Bug

### 7.1. Bảy điểm nóng kỹ thuật cần kiểm chứng khi code & test
1. **Xung đột Direct Save (Providers & Keys) ↔ Open Draft (Studio):** kiểm chứng trong `test_stale_draft_and_catalog_conflict` với cả 2 ca: xóa leg đang nằm trong open draft, và sửa trực tiếp cùng trường thuộc tính mà draft sửa.
2. **Ngữ nghĩa `retry(n)` + `next_key` + trần cứng:** kiểm chứng với leg có 3 key, preset `persistent` và lỗi hỗn hợp `5xx`/`429` không vượt `MAX_ATTEMPTS_PER_LEG = 6`.
3. **Ngắt kết nối client khi Streaming (`GeneratorExit` / `CancelledError`):** kiểm chứng `flush_request_log_once` với `asyncio.shield` + `release_attempt()` B95 không rò socket và không ghi 2 lần.
4. **Độ chính xác gom nhóm `turn_id` trong `session_tracker`:** kiểm chứng tin nhắn kèm `tool_result` và system reminder không tách sai `turn_id`, và request rời rạc nhận `turn_id = single_<request_id>`.
5. **Trust Boundary `internal_assistant` (`⌘K`):** kiểm chứng unit test chứng minh gọi `commit` hoặc `reveal_key` bằng `InvocationContext(principal="internal_assistant")` bị ném `PermissionError` / HTTP `403`.
6. **Hiệu năng SQLite ở 300.000 dòng `request_logs`:** chạy benchmark đo thời gian `GET /api/logs/turns` và `GET /api/logs/requests` trên dataset 300k dòng trước khi quyết định có materialize `turns_summary` hay không.
7. **Sanitize Secret & Không rò `client_token`:** kiểm chứng response `GET /api/logs/*`, `GET /api/logs/export`, `SSE`, `list_catalog` và `error_message` không chứa secret key hay raw `client.token`.

### 7.2. Bảng Đối Chiếu Đóng 20 Hạng Mục Audit Của Agent Z (`BR-01`..`BR-10` & `BI-01`..`BI-10`)

| Mã Audit | Hạng mục từ `docs/BACKEND-AUDIT-2026-11-20.md §5` | Cách xử lý đã chốt trong `BACKEND-PLAN.md` (`0.2.0-plan-rev2`) |
|---|---|---|
| `BR-01` | Thiếu hợp đồng phân quyền control plane | Đã đóng ở §2.1: 4 Principal (`proxy_client`, `ui_admin`, `external_agent`, `internal_assistant`) kiểm soát deny-by-default trong service + Same-Origin/CSRF guard cho `ui_admin`. |
| `BR-02` | Client token vừa là bearer vừa coi là không bí mật | Đã đóng theo phương án dung hòa §2 & §4: lưu `token_hash` + `token_ciphertext` + `token_masked`; chỉ `ui_admin` giải mã xem/copy ở trang Clients (`UI-SPEC §15`), **xóa `client_token` khỏi `request_logs`**, SSE, export và agent tools. |
| `BR-03` | Outbound URL chưa có trust boundary (SSRF) | Đã đóng ở §2.1: hàm tập trung `validate_outbound_url()` kiểm tra scheme, resolve DNS chặn private/link-local/loopback (trừ whitelist local LLM), `follow_redirects=False`, re-validate khi đổi origin. |
| `BR-04` | Bí mật DB & endpoint reveal chưa được bảo vệ | Đã đóng ở §2.1 & §4: mã hóa AEAD bằng `NH_ROUTER_SECRET_KEY` ngoài SQLite; reveal chỉ cho `ui_admin`, `Cache-Control: no-store`, cấm reveal OAuth token, OAuth dùng `state` + `PKCE (S256)`. |
| `BR-05` | ⌘K draft-only chưa được enforce ở server | Đã đóng ở §2.1 & §6.3: dùng `InvocationContext(principal="internal_assistant")` nội bộ trong Python, allowlist chỉ đọc/draft/validate/simulate/diff, cấm cứng `403` với `commit`, `undo_version`, `reveal_key` và direct catalog mutation. |
| `BR-06` | Commit không bind `base_version` đã lưu trong draft | Đã đóng ở §4 & §5.5: trong `BEGIN IMMEDIATE`, check `draft.status=='open'`, `owner_principal`, `draft.base_version == submitted_base_version == current_version` và `draft.draft_revision == submitted_draft_revision`. |
| `BR-07` | Direct save và draft ghi đè lẫn nhau | Đã đóng ở §4 & §5.5: thêm `legs.entity_revision`; `leg_overrides` lưu field-level delta kèm `base_entity_revision`; `commit` patch-by-field và chặn khi xung đột hoặc leg bị xóa. |
| `BR-08` | DDL `leg_credentials` trùng FK `provider_id` | Đã đóng ở §4: xóa cột `provider_id` khỏi `leg_credentials`, suy ra qua `JOIN legs ON leg_credentials.leg_id = legs.id`. |
| `BR-09` | Classifier bỏ sót `max_output_tokens` của `/v1/responses` | Đã đóng ở §5.1 & §5.3: đọc cả `max_output_tokens`, `max_completion_tokens`, `max_tokens`; giữ `Optional[int]` để phân biệt omitted (`None`) với `0`. |
| `BR-10` | Phân loại lỗi & phạm vi quota không nhất quán | Đã đóng ở §5.4: tách `provider_quota_exhausted` (`quota_exhausted_until` trên `providers`, không giết key), `key_exhausted`/`credential_failure` check `key_generation`, `client_4xx` và `5xx` ordered/exhaustive. |
| `BI-01` | Chuẩn hóa 1 typed contract & alias cho API/tools | Đã đóng ở §6.1: 1 Pydantic schema nguồn chấp nhận alias từ `SKILL.md` (`template`/`template_id`, `type`/`request_type`, `{on, action, times, then}`). |
| `BI-02` | Đặc tả giao thức xuất bản Transaction-to-Snapshot | Đã đóng ở §3: `BEGIN IMMEDIATE` → DB commit → `snapshot_publish_lock` atomic swap đơn điệu (fallback `rebuild_snapshot_from_db`) → SSE → HTTP ACK. |
| `BI-03` | Định nghĩa `undo_version` như commit version mới | Đã đóng ở §5.5: chỉ `ui_admin`, tạo version `current_version + 1`, chỉ khôi phục routing config đã validate trên catalog hiện tại, không khôi phục secret/token cũ. |
| `BI-04` | Dùng chung evaluator cho live route và `simulate()` | Đã đóng ở §5.1, §5.3, §5.5: cùng `classify_request` và `evaluate_leg_gate`, hỗ trợ cả `client_id` & `template_id`, trả đủ `200`/`403`/`422`/`503`/`502`. |
| `BI-05` | Ghi hạch toán chi phí ở cấp attempt | Đã đóng ở §4 & §5.6: `request_attempts` lưu `input/cached/output_tokens`, `cost_vnd`, `official_cost_vnd`, `saved_vnd`, `applied_pricing_json`, `provider_request_id`, `billing_certainty`; request/turn cộng dồn cả failover. |
| `BI-06` | Chốt semantics của `retry` + `next_key` | Đã đóng ở §5.4: `key_retry_count` theo key, `next_key` đổi sang key chưa thử và reset `key_retry_count` dưới trần cứng `MAX_ATTEMPTS_PER_LEG=6`, `MAX_TOTAL_ATTEMPTS=24`. |
| `BI-07` | Chốt cửa sổ thời gian & giá (`time_windows`) | Đã đóng ở §5.3 & §5.5: hỗ trợ qua nửa đêm, cấm overlap tại `validate()`, ngoài khung mặc định `allow` + `1.0`, dùng chung rule ở live & simulate. |
| `BI-08` | Thiết kế log lifecycle chống hủy/shutdown & `turn_id` | Đã đóng ở §4 & §5.6: `finally` + `asyncio.shield(flush_request_log_once)` exactly-once; fallback `turn_id = 'single_' || request_id` để không gộp nhầm `('', '')`. |
| `BI-09` | Đặc tả retention 60 ngày end-to-end | Đã đóng ở §5.6: purge theo lô `LIMIT 1000`, cascade attempts/tags/sessions, giữ audit/versions 180 ngày, báo trạng thái purge qua `/health`. |
| `BI-10` | Hoàn thiện SSE heartbeat/resync & benchmark Logs 300k dòng | Đã đóng ở §5.6 & §7.1: single-use ticket 30s, heartbeat 10s, `id: <seq>`, `resync_required`, benchmark 300.000 dòng trước khi quyết định materialize `turns_summary`. |

---

## 8. Lộ Trình Triển Khai & Kiểm Chứng

### 8.1. Lộ trình 4 pha (tuân thủ Micro-Atom ≤ 250 dòng & CLI `nhctl` Agent-First trong `docs/ATOMIC-ARCHITECTURE-RULES.md`)
- **Pha 1 — Nền tảng DB, Security & Snapshot (`app/config.py`, `app/db/storage.py`, `app/db/db_atoms/` — 13 Micro-Atoms ≤ 250 dòng):** Cài đặt AEAD encryption (`crypto_aead.py`), `validate_outbound_url` (`ssrf_outbound_guard.py`), DDL 13+3 bảng (`schema_ddl.py`), WAL/RLock & Transaction UoW (`storage.py`), `Transaction-to-Snapshot` (`snapshot_store.py`), 8 repo không tự `commit()`, seed client nội bộ `"Assistant"` & template mặc định, retention 60 ngày theo lô (`maintenance_retention_60d.py`).
- **Pha 2 — Engine Định tuyến, Control Plane & CLI Chính (`app/core/`, `app/cli/` — mỗi Micro-Atom ≤ 250 dòng):** Cài đặt `auth_atoms/`, `classify_atoms/` (kèm `max_output_tokens`), `gate_atoms/` (kèm qua nửa đêm), `error_atoms/` (scope key vs quota + con trỏ `retry/next_key` + sanitize error), `draft_atoms/` (`InvocationContext` permission matrix, field-level delta, strict commit check, undo), `catalog_atoms/`, `assistant_atoms/` (`⌘K` & `nhctl ask`), và **bề mặt chính CLI `nhctl`** (`app/cli/main.py` + 9 `cli_atoms/`, `--json`, Semantic Exit Codes, Dual-Mode reload Snapshot).
- **Pha 3 — Kế thừa & Phân rã Data Plane (`app/adapters/norm_atoms/`, `upstream_atoms/`, `billing_atoms/` — cắt mọi file > 250 dòng theo Decomposition Map):** Chuyển và tách `norm_atoms` (8 micro-atoms), `upstream_atoms` (10 micro-atoms bảo toàn B94/B95 `release_attempt()` ở `up_stream_runner.py` & `up_stream_graceful_close.py` B73), `billing_atoms` (4 micro-atoms: tính tiền cấp attempt, session/turn tracker) và `probe_*` từ `D:\Code\smart-ai-router` sang kiến trúc sạch.
- **Pha 4 — Thin REST API Phụ, SSE, Docs & Full Tests (`app/api/`, `app/main.py`, `tests/` — mỗi API Adapter ≤ 120 dòng):** Đấu nối 5 màn hình + proxy `/v1/*` + Same-Origin/CSRF guard + SSE heartbeat 10s + viết `docs/BACKEND-SPEC.md` + kích hoạt `tests/test_atomic_architecture.py` (Rules `A1`–`A8`) cùng bộ acceptance test cho `BR-01..10`, `BI-01..10`, CLI `nhctl` và benchmark 300.000 dòng.

### 8.2. Lệnh kiểm thử copy-paste được
Kiểm thử đặc tả hiện tại (chạy tại `d:\Code\nh-router`):
```powershell
python -m pytest -v
```
Kiểm thử bộ Backend & Guard kiến trúc Micro-Atom sau khi triển khai Pha 1–4:
```powershell
python -m pytest tests/test_design_spec.py tests/test_atomic_architecture.py tests/test_backend_routing_engine.py tests/test_backend_control_plane.py tests/test_backend_cli_nhctl.py tests/test_backend_api_and_logs.py -v
```

### 8.3. Chưa làm / Chưa verify (tính tới `2026-11-20`)
- **Chưa làm:** Chưa tạo bất kỳ file mã nguồn runtime nào trong `d:\Code\nh-router\app/` (đang hoàn thiện đặc tả thiết kế `0.2.0-plan-rev2` trước khi triển khai Pha 1–4). Chưa khởi tạo mã nguồn Frontend `Lit + Vite`.
- **Chưa verify:** Chưa chạy kiểm thử thực tế với upstream API thật, chưa chạy benchmark SQLite 300.000 dòng thực tế, chưa kiểm thử tích hợp SSRF/AEAD/SSE cancellation ở runtime, và chưa xác minh luồng OAuth thực tế ngoài Cline/WorkOS đã có ở `smart-ai-router`.
