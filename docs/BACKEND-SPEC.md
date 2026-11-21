# BACKEND-SPEC.md — Đặc tả Backend & Control Plane cho AI Agents (`nh-router`)

> **Phiên bản:** `0.2.0` | **Cập nhật:** `2026-11-21`
> **Kiến trúc:** Micro-Atom (`A1`–`A8` tại `d:\Code\nh-router\docs\ATOMIC-ARCHITECTURE-RULES.md`) + CLI Agent-First (`nhctl`)

---

## 1. Bề mặt vận hành & Lệnh copy-paste

### Chạy kiểm thử toàn bộ Backend + Architecture Guard (28/28 PASS đo 2026-11-20)
```powershell
cd d:\Code\nh-router
python -m pytest -v
```

### Build & kiểm thử Frontend (`2/2 Vitest PASS`, `ui/dist/` built in `1.18s` đo 2026-11-20)
```powershell
cd d:\Code\nh-router\ui
npx vitest run
npm run build
```

### Khởi chạy Daemon FastAPI (`127.0.0.1:8000`)
```powershell
cd d:\Code\nh-router
nhctl serve
```

### Đọc bản đồ Micro-Atom & Schema CLI
```powershell
nhctl map --json
nhctl schema --json
nhctl state show --json
```

---

## 2. Cấu trúc phân tầng (One-Way DAG)

| Tầng | Đường dẫn tuyệt đối | Giới hạn dòng | Trách nhiệm |
|---|---|---|---|
| DB & Security | `d:\Code\nh-router\app\db\db_atoms\*.py` | `≤ 250` | DDL 13+3 bảng, AEAD crypto, SSRF guard, `RoutingSnapshot`, repo (`Tx: participant`), purge 60d (`Tx: owner`) |
| Core Auth/Classify/Gate/Error/Draft/Catalog/Billing/Assistant | `d:\Code\nh-router\app\core\*_atoms\*.py` | `≤ 250` | 4-Principal RBAC, phân loại 4 loại request, Cổng AND, Error Script 6 lớp, Draft/Commit/Undo, CRUD trực tiếp, Billing VND/USD, `⌘K` |
| Facades Core | `d:\Code\nh-router\app\core\control_plane.py`, `routing_engine.py` | `≤ 100` | Điều phối 22 tools (`SKILL.md`) và Data Plane auth/profile |
| Protocol & Upstream Adapters | `d:\Code\nh-router\app\adapters\norm_atoms\*.py`, `upstream_atoms\*.py` | `≤ 250` | Dịch OpenAI/Anthropic/Responses, B95 stream slot, B94 heartbeat, error script failover, attempt logger |
| Thin HTTP API Adapters | `d:\Code\nh-router\app\api\api_*.py` | `≤ 120` | Map HTTP ↔ Core/DB, CSRF Same-Origin, SSE ticket |
| CLI `nhctl` | `d:\Code\nh-router\app\cli\cli_atoms\*.py` | `≤ 250` | 100% tính năng qua CLI `--json` + Semantic Exit Codes (`0,2,3,4,5,6,7`) + Dual-Mode reload |

---

## 3. Bất biến bảo mật & Dữ liệu

1. **4 Principal Matrix (`app/core/auth_atoms/invocation_context.py`):**
   - `proxy_client`: chỉ được gọi Data Plane (`/v1/*`).
   - `internal_assistant` (`⌘K` / `nhctl ask`): chỉ đọc state/catalog và thao tác trên bản nháp (`draft`); bị cấm `commit`, `undo_version`, `catalog_mutate`, `reveal`.
   - `external_agent` (`nhctl` / `/api/agent/tools`): được gọi 22 tools SKILL.md (kể cả `commit`, `undo_version`), bị cấm `reveal` API key và `catalog_mutate` trực tiếp không qua quy trình.
   - `ui_admin`: toàn quyền khi đi kèm Same-Origin/CSRF verification.
2. **Không lưu bí mật vào log (`BR-02`):** `request_logs`, `request_attempts`, SSE events và exports không bao giờ chứa raw `client_token` hay `sk-...` (được lọc qua `sanitize_error_message`).
3. **SSRF Guard (`ssrf_outbound_guard.py`):** `resolve_dns=False` khi lưu URL offline vào catalog; `resolve_dns=True` bắt buộc trước mọi kết nối outbound thật (`up_http_pool_and_headers.py`, `probe_topup_wallet.py`, `probe_remote_models_and_health.py`).
4. **Dual-Mode CLI → Daemon:** Khi CLI thay đổi SQLite thành công, CLI gửi `POST /api/internal/reload-snapshot` kèm `X-Daemon-Token` để Daemon nạp lại `RoutingSnapshot` read-only và phát SSE `snapshot_reloaded`.

---

## 4. Chưa làm / Chưa verify

- **Playwright E2E trên trình duyệt thật:** Chưa thiết lập/chạy `playwright test` đối với `ui/dist/` phục vụ bởi `uvicorn app.main:app` (mới chỉ verify component DOM bằng Vitest + `jsdom`, và verify HTTP/SSE/CSRF backend bằng FastAPI `TestClient`).
- **Probe ví & `/v1/models` tới nhà cung cấp thật qua Internet:** Chưa chạy probe ra mạng thật trong phiên kiểm thử offline; mới kiểm chứng `httpx.MockTransport` và SSRF guard (`tests/test_backend_db_and_security.py`, `tests/test_backend_proxy_and_streaming.py`).
