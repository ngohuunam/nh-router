# Kế Hoạch Tái Thiết Greenfield Backend `nh-router` (`v0.3.0-greenfield`)

> **Tài liệu chuẩn cho AI Coding Agent & Reviewer** (`Cập nhật: 2026-11-23` — **ĐÃ TRIỂN KHAI HOÀN TẤT M0–M6 + M7 R1–R2**; bản đồ thực tế `86` atoms nằm tại `app/AGENTS.md` và báo cáo tại `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md`).  
> **Mục tiêu cốt lõi:** Xóa bỏ toàn bộ code Backend cũ/mock trong `d:\Code\nh-router`, giữ nguyên 100% Web UI đã build xong tại `d:\Code\nh-router\ui\`, và xây dựng mới hoàn toàn Backend theo 4 trụ cột:
> 1. **Agent-First / CLI-First (`nhctl`):** CLI là bề mặt điều khiển hạng nhất — mọi thao tác đọc/ghi, `22/22` công cụ trong `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md`, quản trị provider/client/logs đều chạy qua `nhctl ... --json` với Semantic Exit Codes và Dual-Mode reload.
> 2. **Tương thích tuyệt đối với FE đã build (`ui/src/` & `ui/dist/`):** Khớp từng route, query param, JSON field, tên sự kiện SSE và format lỗi để `ui/dist/` chạy ngay không cần sửa 1 dòng UI.
> 3. **Kiến trúc Folder-per-Atom & Quy trình 5 bước cứng:** Mỗi atom là 1 thư mục tự trị (`ATOM.md` + `atom.py` + `tests/atoms/test_*.py`), tuân thủ vòng đời `SPECIFIED → TEST_RED → IMPLEMENTED → TEST_GREEN → APPROVED`.
> 4. **Tích hợp `protocol-bridge` (`1.0.0`):** Đạt chuẩn `protocol-bridge-conformant: 1.0.0` (`RC01–RC12`), biên dịch 4×4 (`openai` ↔ `anthropic` ↔ `openai_responses` ↔ `gemini_v1beta`), nghiệm thu black-box qua `RouterConformanceHarness` + `mock_lab`.

---

## 0. Hiện trạng kiểm chứng & Ranh giới kế hoạch (`2026-11-22`)

| Hạng mục | Thực tế đo được tại `2026-11-22` | Hành động trong kế hoạch |
|---|---|---|
| `d:\Code\nh-router\app\` | `110` file `.py` cũ (chứa logic mock/legacy từ giai đoạn dev UI) | **XÓA SẠCH ở Pha 0**, xây lại `33` Atom Folders + 4 entrypoint files |
| `d:\Code\nh-router\tests\` | Gồm `test_design_spec.py` (UI guard), `test_atomic_architecture.py` + `7` file `test_backend_*.py` | **GIỮ** `test_design_spec.py`; **XÓA** `test_atomic_architecture.py` & `7` file `test_backend_*.py` ở Pha 0; thay bằng `tests/atoms/` |
| `d:\Code\nh-router\data\nh_router.db` | SQLite DB cũ từ bản mock | **XÓA SẠCH ở Pha 0** (tái tạo sạch bởi `L1_persistence/schema_ddl`) |
| `d:\Code\nh-router\ui\` | `30/30` component `APPROVED`, `33` Vitest files (`96/96 PASS`), `tsc && vite build` PASS, `ui/dist/` đã build | **GIỮ NGUYÊN 100% — CẤM SỬA** (Mount thẳng `ui/dist/` qua `StaticFiles` ở `/` trong `app/main.py`) |
| `d:\Code\nh-router\tests\test_design_spec.py` | Bắt buộc tồn tại các docs gốc (`README.md`, `SPEC.md`, `CHANGELOG.md`, `AGENTS.md`, `docs/DESIGN.md`, `docs/ATOMIC-ARCHITECTURE-RULES.md`, `docs/BACKEND-AUDIT-2026-11-20.md`, `docs/BACKEND-PLAN.md`, `docs/UI-AUDIT-2026-11-20.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md`, `ui/src/tokens.css`, `skills/routing-studio-agent/SKILL.md`) + `59` file `*-current.svg` | **KHÔNG ĐƯỢC XÓA** các file docs cũ mà `test_design_spec.py` đang assert; khi hoàn tất rebuild sẽ gắn nhãn `[SUPERSEDED by docs/BACKEND-REBUILD-PLAN.md]` vào docs BE cũ nếu cần |
| `protocol_bridge` trong `C:\Python314\python.exe` | **Chưa cài** trong interpreter hiện tại | **CÀI ĐẶT Ở Pha 0:** `pip install -e D:\Code\protocol-bridge` |

---

## 1. Kiến trúc tổng thể: Agent-First `33` Folder-per-Atom (6 lớp con / 5 tầng DAG)

> **Quy tắc DAG một chiều (CẤM import ngược tầng):**  
> `L0_foundation` ← `L1_persistence` ← `L2_domain` ← `L4a_cli` (bề mặt 1) & `L3_protocol_bridge` ← `L4b_http` (bề mặt 2) ← `app/main.py`.

```mermaid
flowchart TD
  CLI["L4a_cli (nhctl CLI - 5 atoms) [Pha 4A]"] --> L2["L2_domain (Nghiep vu & Routing - 8 atoms) [Pha 3]"]
  CLI --> L1["L1_persistence (SQLite WAL & RAM Snapshot - 6 atoms) [Pha 2]"]
  CLI --> L0["L0_foundation (AEAD, SSRF, Auth - 3 atoms) [Pha 1]"]

  HTTP["L4b_http (FastAPI Proxy & UI REST/SSE - 6 atoms) [Pha 5]"] --> L3["L3_protocol_bridge (4x4 Adapter & Stream - 5 atoms) [Pha 4B]"]
  HTTP --> L2
  HTTP --> L1
  HTTP --> L0

  L3 --> L2
  L3 --> L1
  L3 --> L0
  L3 --> PB["protocol-bridge 1.0.0 (External Package)"]

  L2 --> L1
  L2 --> L0
  L1 --> L0

  MAIN["app/main.py (FastAPI App + StaticFiles ui/dist)"] --> HTTP
```

### 1.1. Cây thư mục mục tiêu (`d:\Code\nh-router\app\`)

```text
d:\Code\nh-router\
├── app\
│   ├── __init__.py
│   ├── config.py                     # Cấu hình env duy nhất (NH_ROUTER_DB, NH_MASTER_KEY, ALLOW_LOOPBACK_UPSTREAM...)
│   ├── main.py                       # FastAPI assembly: mount routers từ L4b_http + StaticFiles(ui/dist) tại "/"
│   ├── AGENTS.md                     # Bản đồ atom sống (auto-sync mỗi lần hoàn tất 1 atom)
│   ├── cli\
│   │   ├── __init__.py
│   │   └── __main__.py               # Entrypoint `python -m app.cli` / script `nhctl` -> gọi L4a_cli/cli_runtime
│   └── atoms\
│       ├── L0_foundation\            # [3 atoms]
│       │   ├── crypto_aead\          # ATOM.md, __init__.py, atom.py
│       │   ├── ssrf_net_guard\
│       │   └── principal_auth\
│       ├── L1_persistence\           # [6 atoms]
│       │   ├── sqlite_tx\
│       │   ├── schema_ddl\
│       │   ├── snapshot_ram_cache\
│       │   ├── repo_catalog_clients\
│       │   ├── repo_routing_drafts\
│       │   └── repo_logs_metrics\
│       ├── L2_domain\                # [8 atoms]
│       │   ├── request_classifier\
│       │   ├── capability_and_gate\
│       │   ├── error_script_engine\
│       │   ├── routing_selector\
│       │   ├── billing_and_cost\
│       │   ├── draft_ops_engine\
│       │   ├── draft_verify_commit\
│       │   └── assistant_ask_nl\
│       ├── L4a_cli\                  # [5 atoms — XÂY Ở PHA 4A TRƯỚC HTTP]
│       │   ├── cli_runtime\
│       │   ├── cli_catalog\
│       │   ├── cli_clients\
│       │   ├── cli_routing_draft\
│       │   └── cli_logs_ask\
│       ├── L3_protocol_bridge\       # [5 atoms — XÂY Ở PHA 4B]
│       │   ├── bridge_client_pool\
│       │   ├── inbound_adapter\
│       │   ├── outbound_translator\
│       │   ├── upstream_http_executor\
│       │   └── stream_and_response_bridge\
│       └── L4b_http\                 # [6 atoms — XÂY Ở PHA 5]
│           ├── http_proxy\
│           ├── http_health_sse\
│           ├── http_routing\
│           ├── http_catalog\
│           ├── http_clients\
│           └── http_logs_dashboard\
└── tests\
    ├── test_design_spec.py           # GIỮ NGUYÊN (UI & Docs spec guard)
    └── atoms\
        ├── test_arch_guard.py        # Guard tự động Rules B1–B10
        └── test_<layer>_<atom>.py    # Đúng 1 file test / 1 atom (33 files) + integration/e2e suite ở Pha 6
```

### 1.2. Cấu trúc chuẩn bên trong 1 Atom Folder & Quy tắc kiến trúc `B1–B10`

Mỗi thư mục atom `app/atoms/<layer>/<atom_name>/` **chỉ chứa 3 file** (khi `atom.py` vượt trần, phải tách thành atom mới chứ không đẻ thêm file helper ẩn):
- `ATOM.md`: Contract, Input/Output types, Invariants, Edge-cases, Trạng thái vòng đời (`NOT_STARTED | SPECIFIED | TEST_RED | IMPLEMENTED | TEST_GREEN | APPROVED`), Lệnh chạy test & Changelog riêng của atom.
- `__init__.py`: Export tường minh công khai (tối đa danh sách hàm/dataclass thuộc public API của atom, không wildcard `*`).
- `atom.py`: Cài đặt thuần (Pure functions / explicit typed dataclasses).

**10 Quy tắc kiểm tra tự động bằng AST (`tests/atoms/test_arch_guard.py`):**
- **`B1` — Trần kích thước:** `atom.py` ở `L0–L3` và `L4a_cli` **≤ 250 dòng**; `atom.py` ở `L4b_http` **≤ 120 dòng** (chỉ làm HTTP mapping + auth check + gọi L0–L3, cấm chứa SQL hoặc business logic).
- **`B2` — Cấu trúc 3 file/atom:** Mọi thư mục con cấp 2 dưới `app/atoms/` đều phải có đủ `ATOM.md`, `__init__.py`, `atom.py`.
- **`B3` — Header `[ATOM]` bắt buộc:** 4 dòng đầu của `atom.py` theo khuôn: `"""[ATOM] <layer>/<atom_name>`, `Layer: ...`, `CLI: ... | Tool: ...`, `Tx: owner|participant|none | Inputs: ... -> Outputs: ...`.
- **`B4` — DAG 1 chiều chặt chẽ:**
  - `L0_foundation` chỉ import stdlib / third-party crypto, không import `L1..L4`, `app.main`.
  - `L1_persistence` chỉ import `L0`.
  - `L2_domain` chỉ import `L0`, `L1`.
  - `L3_protocol_bridge` chỉ import `L0`, `L1`, `L2`, `protocol_bridge`, `httpx`.
  - `L4a_cli` chỉ import `L0`, `L1`, `L2`, `L3` (tùy chọn gọi `uvicorn.run("app.main:app", ...)` qua string ở `nhctl serve`, **cấm** import `L4b_http` ở module level).
  - `L4b_http` chỉ import `L0`, `L1`, `L2`, `L3`, `fastapi` (**cấm** import `L4a_cli`).
- **`B5` — Cấm tên file/biến mơ hồ (`1-Hop Glob`):** Cấm tuyệt đối `utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `core.py`.
- **`B6` — Explicit Transaction (`Tx` Isolation):** Mọi hàm ghi DB trong `L1/repo_*` có `Tx: participant` (nhận `conn: sqlite3.Connection`) và **CẤM** tự gọi `.commit()` / `.rollback()`. Chỉ `sqlite_tx.transaction()` (và atom `Tx: owner`) quản lý commit/rollback.
- **`B7` — CLI Parity (`Agent-First`):** Guard AST kiểm tra toàn bộ `22` tool IDs từ `skills/routing-studio-agent/SKILL.md` đều phải có lệnh ánh xạ trong `app/atoms/L4a_cli/cli_routing_draft/atom.py`.
- **`B8` — Không dùng `test_*` rỗng / exit 5 / monkeypatch God-class:** Cấm `setattr(cls, ...)` hoặc monkeypatch method vào class để lách kích thước file.
- **`B9` — Trạng thái `ATOM.md` khớp thực tế:** Không được đánh dấu `APPROVED` trong `ATOM.md` nếu thiếu ngày verify, số lượng test PASS thực, hoặc file test chưa tồn tại.
- **`B10` — Không chạm `ui/`:** Trong suốt tiến trình rebuild Backend, `git diff --name-only ui/` phải rỗng.

---

## 2. Quy trình 5 bước bắt buộc cho MỌI Atom (`Atom Doc → Test Đỏ → Code → Test Xanh → Atom Doc`)

```mermaid
stateDiagram-v2
  [*] --> SPECIFIED: "1. Viet ATOM.md (contract, I/O, invariants)"
  SPECIFIED --> TEST_RED: "2. Viet tests/atoms/test_atom.py & chay pytest -> BAT BUOC FAIL"
  TEST_RED --> IMPLEMENTED: "3. Viet atom.py + __init__.py (<= 250 / <= 120 dong)"
  IMPLEMENTED --> TEST_GREEN: "4. Chay pytest test_atom.py + test_arch_guard.py -> 100% PASS"
  TEST_GREEN --> APPROVED: "5. Cap nhat ATOM.md (so test, ngay, chua verify) + app/AGENTS.md"
  APPROVED --> [*]
```

**Điều kiện chuyển pha từng atom (Cấm nhảy bước):**
1. **Bước 1 — Atom Doc (`SPECIFIED`):** Tạo `app/atoms/<layer>/<atom>/ATOM.md` ghi rõ Input/Output dataclass, SQL/API/CLI schema, error cases, edge cases và trạng thái `Status: SPECIFIED`.
2. **Bước 2 — Test Đỏ (`TEST_RED`):** Tạo `tests/atoms/test_<layer>_<atom>.py`. Chạy `python -m pytest tests/atoms/test_<layer>_<atom>.py` và **bắt buộc quan sát lỗi `ImportError` hoặc `AssertionError`** (nếu không chạy mà đoán là vi phạm quy trình). Ghi `Status: TEST_RED`.
3. **Bước 3 — Code (`IMPLEMENTED`):** Cài đặt `atom.py` + `__init__.py` theo đúng contract trong `ATOM.md` và giới hạn dòng `B1`.
4. **Bước 4 — Test Xanh (`TEST_GREEN`):** Chạy `python -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py` → phải `100% PASS` (số test > 0).
5. **Bước 5 — Atom Doc (`APPROVED`):** Cập nhật `ATOM.md` thành `Status: APPROVED`, ghi số lượng test PASS thực tế, ngày verify, phạm vi chưa verify (nếu còn), và thêm dòng đăng ký vào `app/AGENTS.md`. **Chỉ sau Bước 5 mới được chuyển sang atom kế tiếp.**

---

## 3. Đặc tả chi tiết 2 bề mặt giao tiếp (CLI Agent-First & Built FE 100% Compatibility)

### 3.1. Bề mặt 1 — CLI `nhctl` (`L4a_cli`, Xây ở Pha 4A)

- **Lệnh thực thi:** `nhctl <subcommand> [args] --json` (hoặc `python -m app.cli ... --json`).
- **JSON Envelope chuẩn cho mọi lệnh `--json`:**
  ```json
  {
    "ok": true,
    "command": "draft commit",
    "data": { ... },
    "error": null,
    "next_suggested_commands": ["nhctl state show --json", "nhctl draft simulate ... --json"]
  }
  ```
- **Semantic Exit Codes:**
  - `0`: Thành công
  - `2`: Lỗi validation / tham số đầu vào / payload không hợp lệ
  - `3`: Không tìm thấy resource (`draft_id`, `template_id`, `leg_id`, `provider_id`, `client_id`, `request_id`)
  - `4`: Xung đột trạng thái / optimistic lock (`base_version` hoặc `draft_revision` cũ, xóa client đang `enabled` hoặc `is_internal`)
  - `5`: Lỗi phân quyền / từ chối truy cập
  - `6`: Lỗi mạng / upstream / probe timeout / SSRF block
  - `7`: Lỗi nội bộ hệ thống
- **Dual-Mode Sync (CLI ↔ Daemon đang chạy):**
  Khi `nhctl` ghi thay đổi cấu hình (providers, legs, keys, clients, draft commit, undo_version) vào SQLite xong, CLI gọi `POST http://127.0.0.1:<port>/api/internal/reload-snapshot` (kèm header `X-Daemon-Token` và timeout ngắn `1.5s`) để Daemon nạp lại `snapshot_ram_cache` và bắn SSE tới Web UI ngay lập tức. Nếu Daemon không chạy (`ConnectionError`), CLI vẫn exit `0` và trả `data.daemon_synced = false` (không fail vì DB đã commit bền vững).

#### Bảng đối chiếu `22/22` Công cụ Agent (`SKILL.md`) & Mở rộng Quản trị trên `nhctl`

| Nhóm | Tool ID trong `SKILL.md` | Lệnh CLI `nhctl` tương ứng | Atom xử lý |
|---|---|---|---|
| **Read (3)** | `get_route_state` | `nhctl state show --json` | `cli_routing_draft` |
| | `list_catalog` | `nhctl catalog list --json` | `cli_routing_draft` |
| | `get_leg_stats` | `nhctl leg stats <leg_id> --json` | `cli_catalog` / `cli_routing_draft` |
| **Draft (14)** | `create_draft` | `nhctl draft create --base-version <v> --json` | `cli_routing_draft` |
| | `create_template` | `nhctl draft template create <draft_id> --id <tid> --name <n> --json` | `cli_routing_draft` |
| | `clone_template` | `nhctl draft template clone <draft_id> --source <src> --new-id <id> --name <n> --json` | `cli_routing_draft` |
| | `rename_template` | `nhctl draft template rename <draft_id> --id <tid> --name <n> --json` | `cli_routing_draft` |
| | `reorder_templates` | `nhctl draft template reorder <draft_id> --order <t1,t2,...> --json` | `cli_routing_draft` |
| | `delete_template` | `nhctl draft template delete <draft_id> --id <tid> --json` | `cli_routing_draft` |
| | `assign_template` | `nhctl draft assign <draft_id> --client <cid> --type <t> --template <tid> --json` | `cli_routing_draft` |
| | `stage_client_changes` | `nhctl draft client-stage <draft_id> --client <cid> ... --json` | `cli_routing_draft` |
| | `add_leg` | `nhctl draft leg add <draft_id> --template <tid> --leg <lid> [--pos <idx>] --json` | `cli_routing_draft` |
| | `remove_leg` | `nhctl draft leg remove <draft_id> --template <tid> --leg <lid> --json` | `cli_routing_draft` |
| | `move_leg` | `nhctl draft leg move <draft_id> --template <tid> --leg <lid> --pos <idx> --json` | `cli_routing_draft` |
| | `set_attribute` | `nhctl draft leg attr <draft_id> --leg <lid> --attr <a_name> --value <val> --json` | `cli_routing_draft` |
| | `set_error_script` | `nhctl draft leg error-script <draft_id> --leg <lid> --preset <p> [--rules-json ...] --json` | `cli_routing_draft` |
| | `discard_draft` | `nhctl draft discard <draft_id> --json` | `cli_routing_draft` |
| **Verify/Commit (5)** | `validate` | `nhctl draft validate <draft_id> --json` | `cli_routing_draft` |
| | `simulate` | `nhctl draft simulate <draft_id> [--client <c> \| --template <t>] --type <rt> --json` | `cli_routing_draft` |
| | `diff` | `nhctl draft diff <draft_id> --json` | `cli_routing_draft` |
| | `commit` | `nhctl draft commit <draft_id> --base-version <v> [--revision <r>] --summary "..." --json` | `cli_routing_draft` |
| | `undo_version` | `nhctl version undo [--target-version <v>] --json` | `cli_routing_draft` |
| **Batch Plan** | *(Gộp nhiều ops từ file)* | `nhctl draft apply -f <plan.json> [--commit] --json` | `cli_routing_draft` |
| **Quản trị Catalog** | — | `nhctl provider list\|add\|update\|delete\|probe ... --json` | `cli_catalog` |
| | — | `nhctl leg list\|add\|update\|delete\|stats ... --json` | `cli_catalog` |
| | — | `nhctl key add\|test\|reveal\|delete ... --json` | `cli_catalog` |
| **Quản trị Clients** | — | `nhctl client list\|add\|toggle\|rotate-token\|delete ... --json` | `cli_clients` |
| **Logs & Assistant** | — | `nhctl logs requests\|turns\|show\|tag\|export ... --json` | `cli_logs_ask` |
| | — | `nhctl dashboard metrics [--window 86400] --json` | `cli_logs_ask` |
| | — | `nhctl ask "<câu tiếng Việt>" --json` | `cli_logs_ask` |
| **Runtime & Agent Map** | — | `nhctl map --json`, `nhctl schema --json`, `nhctl doctor --json`, `nhctl serve [--host ... --port ...]` | `cli_runtime` |

---

### 3.2. Bề mặt 2 — Khóa cứng 9 điểm tương thích 100% với FE đã build (`ui/src/` & `ui/dist/`)

Tất cả các hợp đồng dưới đây đã được kiểm tra trực tiếp từ mã nguồn TypeScript của `d:\Code\nh-router\ui\src\`; **tuyệt đối không tự ý đổi tên key hay hình dạng JSON**, nếu đổi UI đã build sẽ lỗi runtime:

1. **SSE Ticket & Tên sự kiện (`ui/src/api/client.ts:130-150`):**
   - `POST /api/sse/ticket` → trả `{ "ticket": string }`.
   - `GET /api/events?ticket=...` → `EventSource` ở UI **chỉ lắng nghe đúng 4 tên sự kiện sau**:
     - `"connected"`
     - `"snapshot_reloaded"`
     - `"routing_committed"` *(CẢNH BÁO: KHÔNG đặt là `route_state_committed` — FE nghe đúng `routing_committed`)*
     - `"request_logged"`
   - Keep-alive mỗi `10s`: `: keep-alive\n\n`.

2. **Format Lỗi HTTP (`ui/src/api/client.ts:11-34`) & `/health` (`ui/src/main.ts:79`):**
   - Mọi lỗi 4xx/5xx dùng chuẩn FastAPI `{"detail": string | string[] | {"errors": string[], "message": string}}`.
   - `GET /health` trả `{ status, version, routing_version, catalog_revision, active_streams }`.

3. **Dashboard & Undo (`ui/src/screens/screen-dashboard.ts:18-33`, `:283`):**
   - `GET /api/dashboard/metrics?window_seconds=...` trả đủ các object cấp 1:
     - `kpis.cache_hit`: `{ hit_rate_pct, cached_tokens, saved_vnd, total_requests, total_tokens, live_rpm, live_tpm }`
     - `kpis.cost_today`: `{ actual_cost_vnd, no_cache_cost_vnd, cost_per_1m_tokens_vnd, cost_per_req_vnd }`
     - `kpis.errors_24h`: `{ total_router_errors, errors_5xx, errors_timeout, client_4xx, errors_4xx?, gate_blocked?, error_rate_pct }`
     - `kpis.cost_per_turn`: `{ avg_cost_per_turn_vnd, total_turns, max_turn_cost_vnd }`
     - `token_summary`: `{ input, output, cache_read }`
     - `live_activity`: `{ requests, turns }`
     - `by_client`, `by_type`, `by_provider`, `top_legs`, `recent_versions`
     - `chart_series`: mảng `[{ bucket_ts, rpm, error_pct, errors_5xx, cache_hit_pct, input_tokens, cached_tokens, output_tokens }]`
   - `POST /api/routing/undo` (gọi từ cả Dashboard lẫn Studio).

4. **Shared Catalog, Providers, Probe & Keys (`screen-providers.ts`, `screen-providers-dialogs.ts`, `screen-studio.ts:100`):**
   - `GET /api/routing/catalog` là endpoint dùng chung cho cả màn Providers và Studio: trả `{ providers: [...], legs: [...] }`, trong đó mỗi leg có `credentials: [{ id, cred_type, label, masked_value, oauth_email, status }]`.
   - Dropdown `protocol` của UI gửi 1 trong 4 giá trị: `"anthropic" | "openai" | "gemini" | "other"`. Schema SQLite `CHECK (protocol IN ('openai', 'anthropic', 'openai_responses', 'gemini', 'gemini_v1beta', 'other'))`; tầng `L3` ánh xạ `"gemini" -> "gemini_v1beta"` và `"other" -> "openai"` (trừ khi `protocol_capabilities_json.origin_protocol` ghi đè). **Quan trọng:** lưu cấu hình `ProtocolCapabilities` vào cột **`protocol_capabilities_json`** riêng trên `providers` và `legs` — tách biệt hoàn toàn với `legs.capabilities_json` (`TEXT/TOOL/VISION/IMAGE/VIDEO` Allow/Block của UI Studio).
   - `POST /api/providers/{id}/probe` **phải trả `{ ok, models?: string[], balance?, error? }` với `models` là `list[str]`**.
   - Các route write: `POST|PATCH|DELETE /api/providers*`, `POST|PATCH|DELETE /api/legs*`, `POST /api/legs/{id}/keys`, `DELETE /api/keys/{cred_id}`, `POST /api/keys/{cred_id}/reveal` (nhận `{"confirmed": true}` → `{ secret }` kèm header `Cache-Control: no-store`), `POST /api/keys/{cred_id}/test` (`{ ok, error?, latency_ms? }`).

5. **Routing State & Draft Ops Aliases (`lib/draft-store.ts`, `screen-studio.ts:407-442`):**
   - `GET /api/routing/state` → `{ version, templates: [{ id, name, sort_order, leg_ids, new_leg_ids? }], clients: [{ id, name }] }`.
   - `POST /api/routing/drafts` `{ base_version }` → `{ draft_id, base_version, draft_revision, state }`.
   - `GET /api/routing/drafts/{id}/diff` → `{ draft_revision, changes_count, summary_lines, is_destructive, summary?, affected_templates?, affected_clients? }`.
   - `POST /api/routing/drafts/{id}/ops` `{ tool, args }` **bắt buộc nhận cả 2 bộ alias từ FE lẫn Agent**:
     - `assign_template`: `{ client_id, type, template }` **và** `{ client, request_type, template_id }`
     - `set_attribute`: `{ leg_id, attr, value }` (`attr="enabled"` là bool; `attr="TEXT"|"TOOL"|"VISION"|"IMAGE"|"VIDEO"` là `"allow"|"block"`)
     - `set_error_script`: `{ leg_id, preset, rules }`
     - `create_template` & `clone_template`: response **bắt buộc trả đủ `{ draft_revision, template: { id, ... }, template_id }`** (`screen-studio.ts:407-408` đọc `template.id`).
   - `POST /api/routing/drafts/{id}/validate` → `{ valid, errors, warnings }`.
   - `DELETE /api/routing/drafts/{id}` → hủy nháp.
   - `POST /api/agent/tool` → JSON tool gateway cho agent từ xa.

6. **Tương thích `⌘K` Commit không gửi `draft_revision` (`nh-command-palette.ts:112` vs `draft-store.ts:139`):**
   - `draft-store.ts` gửi `{ base_version, draft_revision, summary }`, **nhưng `nh-command-palette.ts` chỉ gửi `{ base_version, summary }`**.
   - Do đó `POST /api/routing/drafts/{id}/commit` **phải cho phép `draft_revision` là optional đối với principal `ui_admin`** (vẫn kiểm tra chặt `base_version == active_routing_version`, trả `409` nếu xung đột); khi `draft_revision` được gửi kèm (hoặc từ CLI/agent) thì kiểm tra khớp `draft_revision` tuyệt đối.

7. **Simulate (`SimResult`) & Ask (`AskResult`) (`nh-command-palette.ts`, `nh-command-palette.views.ts`, `screen-studio.ts:442`):**
   - `POST /api/routing/drafts/{id}/simulate` nhận `{ client | template_id, request_type }` → trả `SimResult`:
     `{ final_status, outcome_category, path_summary, path_full, steps: [{ leg_id, result, reason }], leg_id?, route_reason?, gate_blocked?, error_reason? }`.
   - `POST /api/assistant/ask` nhận `{ prompt }` → trả `AskResult`:
     `{ kind: "query_answer" | "clarification" | "draft_proposal", message, options?, state_summary?: { current_version, template_count, leg_count, client_count }, draft_id?, base_version?, validation?: { valid, errors, warnings }, diff?: { summary_lines, affected_templates, affected_clients } }`.

8. **Clients (`screen-clients.ts`, `screen-clients-dialogs.ts`):**
   - `GET /api/clients` → `{ clients: [{ id, name, token, token_masked, enabled, is_internal, assignments: { TEXT_TOOL, VISION, IMAGE, VIDEO }, req_24h?, cost_24h_vnd? }] }` (`token` được giải mã AEAD để UI admin copy một chạm; **cấm** trả token plaintext cho `client_bearer` không phải admin).
   - `POST /api/clients` `{ name, text_tool_template }`, `PATCH /api/clients/{id}` `{ enabled?, name? }`, `POST /api/clients/{id}/rotate-token`, `DELETE /api/clients/{id}` (`409` nếu `enabled` hoặc `is_internal`).

9. **Logs & ASCII `path_summary` (`screen-logs.ts:70`):**
   - `GET /api/logs/tags` → `{ tags: [{ tag }] }`.
   - `GET /api/logs/requests?...`, `GET /api/logs/turns?...` → `{ total, summary, items }`.
   - `GET /api/logs/requests/{request_id}` → `LogRequestItem` + `attempts[]`.
   - `GET /api/logs/turns/{session_id}/{turn_id}/requests?offset=0&limit=10` → `{ items, turn_totals: { cnt, ... } }`.
   - **`path_summary` BẮT BUỘC phân tách hop bằng ASCII `" -> "`** (vì `screen-logs.ts:70` gọi `(summary || "").split("->")`; `path_full` có thể hiển thị chi tiết hơn).
   - `POST /api/logs/requests/{request_id}/tags` `{ tag }`, `DELETE /api/logs/requests/{request_id}/tags/{tag}`, `GET /api/logs/export?format=csv|jsonl|json&view=requests|turns`.
   - `app/main.py` mount tất cả route `/v1*`, `/v1beta*`, `/health`, `/api*` **TRƯỚC**, sau đó mount `StaticFiles(directory="d:/Code/nh-router/ui/dist", html=True)` vào `"/"` làm fallback SPA.

---

## 4. Đặc tả tích hợp `protocol-bridge` (`1.0.0`) & Bảng chống tái phạm lỗi (Anti-Regression)

| Mã tuân thủ / Lỗi cũ | Cái ĐÃ TỪNG SAI ở code cũ hoặc hay nhầm | Chuẩn ĐÚNG bắt buộc cài trong Backend mới | Atom chịu trách nhiệm |
|---|---|---|---|
| **`RC01`** (Session Fingerprint) | Cũ: `compute_session_fingerprint` băm cả `endpoint` → client đổi protocol giữa lượt bị gãy session turn | Gọi trực tiếp `protocol_bridge.compute_prefix_fingerprint(client_id, payload)` (bất biến theo client + prefix hội thoại, không phụ thuộc endpoint) | `L3/inbound_adapter` |
| **`RC02–RC10`** (4×4 Translation & Streaming) | Cũ: tự viết tay normalizer/converter sơ sài, mất `thinking`, `tool_use` ID, multipart, hoặc gãy SSE delta | Ủy quyền 100% biên dịch payload & SSE chunk cho API chuẩn của `protocol-bridge` (`1.0.0`), khai báo `origin_protocol` + `capabilities_json` đúng schema | `L3/bridge_client_pool`, `inbound_adapter`, `outbound_translator`, `stream_and_response_bridge` |
| **`RC11`** (Conformance Capabilities Endpoint / Mode) | Router tự suy diễn capability hoặc bỏ qua field `reasoning`/`tools`/`stream` | Sử dụng `ProtocolCapabilities` theo `PROTOCOL-CAPABILITIES-SCHEMA.md`, kiểm tra qua `capability_and_gate` trước khi chọn leg | `L2/capability_and_gate`, `L3/bridge_client_pool` |
| **`RC12`** (Token Billing Audit) | Cũ: `total_tokens = input_tokens + cached_tokens + output_tokens` → cộng đúp `cached_tokens` vì `input_tokens` đã là inclusive | **Bắt buộc:** `total_tokens = input_tokens + output_tokens` (tính savings riêng từ `cached_tokens` nhưng không cộng vào `total_tokens`) | `L2/billing_and_cost`, `L3/stream_and_response_bridge` |
| **Built FE Event / Field Traps** | Đổi SSE thành `route_state_committed`, ép `draft_revision` khi `⌘K` commit, tách hop bằng `→` thay `->`, hoặc trả `probe.models` là dict | Tuân thủ đúng 9 điểm Mục 3.2 (`"routing_committed"`, `draft_revision` optional cho `ui_admin`, `" -> "` trong `path_summary`, `models: list[str]`) | `L4b_http/*`, `L2/draft_verify_commit`, `L2/routing_selector` |
| **Loopback Test vs SSRF Prod** | Bật allow-all IP cho production hoặc chặn cứng loopback làm `mock_lab` không nối được upstream giả | Mặc định `L0/ssrf_net_guard` chặn mọi private/loopback/link-local IP; chỉ cho phép `127.0.0.1`/`localhost` khi cấu hình rõ `NH_ALLOW_LOOPBACK_UPSTREAM=1` (dùng cho test/mock_lab, **tuyệt đối không** cho phép `169.254.169.254` hay `0.0.0.0`) | `L0/ssrf_net_guard` |

---

## 5. Lộ trình thực thi 7 Pha (`33` Atoms) & Lệnh nghiệm thu Copy-Paste

### Pha 0 — Clean Slate, Cài `protocol-bridge` & Dựng Architecture Guard
- **Việc làm:**
  1. Xóa toàn bộ code/thư mục legacy trong `d:\Code\nh-router\app\` (**NHƯNG GIỮ NGUYÊN `d:\Code\nh-router\app\AGENTS.md`**), xóa `d:\Code\nh-router\tests\test_atomic_architecture.py`, `d:\Code\nh-router\tests\test_backend_*.py`, `d:\Code\nh-router\data\nh_router.db`. **Giữ 100%** `ui/`, `tests/test_design_spec.py`, `skills/`, `app/AGENTS.md`, và mọi doc mà `test_design_spec.py` đang kiểm tra.
  2. Cài đặt gói cục bộ: `C:\Python314\python.exe -m pip install -e D:\Code\protocol-bridge` (và kiểm tra `fastapi`, `uvicorn`, `httpx`, `cryptography`, `pytest`, `pytest-asyncio`).
  3. Tạo `app/config.py`, `app/cli/__main__.py`, `app/AGENTS.md`, cập nhật `pyproject.toml` (thêm `[project.scripts] nhctl = "app.cli.__main__:main"`), và tạo `tests/atoms/test_arch_guard.py` thực thi đủ `B1–B10`.
- **Gate kiểm tra Pha 0:**
  ```powershell
  cd d:\Code\nh-router
  python -c "import protocol_bridge; print(protocol_bridge.__version__)"
  python -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py
  ```

### Pha 1 — `L0_foundation` (`3` atoms: `crypto_aead`, `ssrf_net_guard`, `principal_auth`)
- Thực hiện từng atom đúng vòng đời `SPECIFIED → TEST_RED → IMPLEMENTED → TEST_GREEN → APPROVED`.
- **Gate kiểm tra Pha 1:** `python -m pytest -v tests/atoms/test_L0_*.py tests/atoms/test_arch_guard.py`

### Pha 2 — `L1_persistence` (`6` atoms: `sqlite_tx`, `schema_ddl`, `snapshot_ram_cache`, `repo_catalog_clients`, `repo_routing_drafts`, `repo_logs_metrics`)
- Cài đặt đầy đủ `13+3` bảng SQLite WAL, `CHECK (protocol IN (...))`, tách sạch `Tx: owner` (`sqlite_tx`, `repo_routing_drafts`) vs `Tx: participant`, và truy vấn Dashboard Metrics + Logs/Turns.
- **Gate kiểm tra Pha 2:** `python -m pytest -v tests/atoms/test_L1_*.py tests/atoms/test_arch_guard.py`

### Pha 3 — `L2_domain` (`8` atoms)
- Thứ tự dựng theo phụ thuộc nội bộ:
  `request_classifier` → `capability_and_gate` → `error_script_engine` → `routing_selector` → `billing_and_cost` → `draft_ops_engine` → `draft_verify_commit` → `assistant_ask_nl`.
- **Gate kiểm tra Pha 3:** `python -m pytest -v tests/atoms/test_L2_*.py tests/atoms/test_arch_guard.py`

### Pha 4A — `L4a_cli` (`5` atoms — Agent-First hoàn chỉnh trước HTTP!)
- Thứ tự dựng: `cli_runtime` → `cli_catalog` → `cli_clients` → `cli_routing_draft` → `cli_logs_ask`.
- Kiểm thử **ngay tại cuối Pha 4A**: Agent có thể tạo provider, leg, key, client, mở draft, chạy trọn `22/22` thao tác tương đương `SKILL.md`, validate, simulate, diff, commit, undo, và tra logs 100% qua `nhctl ... --json` với exit code chuẩn (`0/2/3/4/5/6/7`).
- **Gate kiểm tra Pha 4A:** `python -m pytest -v tests/atoms/test_L4a_*.py tests/atoms/test_arch_guard.py`

### Pha 4B — `L3_protocol_bridge` (`5` atoms)
- Thứ tự dựng: `bridge_client_pool` → `inbound_adapter` → `outbound_translator` → `upstream_http_executor` → `stream_and_response_bridge`.
- **Gate kiểm tra Pha 4B:** `python -m pytest -v tests/atoms/test_L3_*.py tests/atoms/test_arch_guard.py`

### Pha 5 — `L4b_http` (`6` atoms) + `app/main.py`
- Thứ tự dựng: `http_health_sse` → `http_catalog` → `http_clients` → `http_routing` → `http_logs_dashboard` → `http_proxy` → `app/main.py` (mount `/v1*`, `/v1beta*`, `/health`, `/api*` + static `ui/dist/` tại `/`).
- **Gate kiểm tra Pha 5:** `python -m pytest -v tests/atoms/test_L4b_*.py tests/atoms/test_arch_guard.py`

### Pha 6 — Nghiệm thu toàn diện (CLI + Built UI + Conformance Harness + `mock_lab` Black-Box)
Chạy tuần tự 5 cửa ải sau (đều phải PASS `100%`, không sửa/bỏ assertion):
```powershell
cd d:\Code\nh-router

# 1. Toàn bộ Atom Tests + Architecture Guard B1–B10 + Design/UI Spec Guard
python -m pytest -v tests/atoms/ tests/test_design_spec.py

# 2. Frontend không bị chạm & build hiện hữu vẫn xanh
cd d:\Code\nh-router\ui; npx vitest run; npm run build; cd d:\Code\nh-router

# 3. Protocol-Bridge Conformance Harness (mục tiêu 7/7 + RC11 + RC12)
# (Chạy qua test runner tích hợp live uvicorn server trên cổng cục bộ với config conformance)
python -m pytest -v tests/atoms/test_e2e_conformance.py

# 4. Mock Lab Black-Box Verification (theo D:\Code\protocol-bridge\docs\MOCK-LAB-GUIDE.md)
# Mục tiêu: External 39/39 PASS + Internal 44/44 PASS
python -m pytest -v tests/atoms/test_e2e_mock_lab.py
```
Sau khi 4 bước trên xanh, khởi động server (`nhctl serve`), mở `http://127.0.0.1:<port>/` kiểm tra `ui/dist/` hoạt động đủ 5 màn hình + `⌘K` + Dual-Mode (`nhctl draft commit` → UI nhận SSE `routing_committed` tức thì), rồi mới cập nhật `CHANGELOG.md`, `README.md`, `SPEC.md`, `AGENTS.md`.

---

## 6. Điều kiện dừng (Stop Conditions)

Dừng ngay và báo cho người dùng nếu gặp 1 trong các dấu hiệu sau (không đoán tiếp hay tự ý lách):
1. `D:\Code\protocol-bridge` không thể cài hoặc API thực tế của `protocol-bridge` (`1.0.0`) thiếu hàm/kiểu mà `docs/API-REFERENCE.md` mô tả.
2. Trong lúc dựng atom thuộc `L0–L4a`, phát hiện `atom.py` vượt `250` dòng (hoặc `L4b_http` vượt `120` dòng) mà chưa tách thành 2 atom rõ ràng.
3. Thử chạy `RouterConformanceHarness` hoặc `mock_lab` bị fail ở 1 mã `RC01–RC12` sau **2 lần** sửa → dừng để phân tích nguyên nhân gốc tại `L3_protocol_bridge` hoặc kiểm tra bug upstream `protocol-bridge`.
4. Built `ui/dist/` gặp mismatch JSON field thực tế không khớp với 9 điểm ở Mục 3.2 → dừng báo rõ route + field lệch (KHÔNG tự ý sửa `ui/` trừ khi được người dùng cho phép).

---

## 7. Trạng thái thực thi & Phần để ngỏ (cập nhật `2026-11-23`)

- **Đã hoàn tất (`M0–M6` + `M7 Quality Rounds 1–2`):**
  - Toàn bộ Pha 0–6 đã hoàn tất: xóa sạch `110` file `.py` legacy, cài editable `protocol-bridge 1.0.0`, dựng `33` atom folders gốc rồi tách sạch zero-`;` thành **`86/86` Micro-Atoms `APPROVED`** (theo `app/AGENTS.md` & `tests/atoms/test_arch_guard.py`), `app/main.py` mount `ui/dist/` giữ nguyên `100%` (`96/96` UI Vitest PASS).
  - Kiểm chứng thực tế tại `M7 Round 2` (`2026-11-23`): **`618/618` Backend + Integration + E2E PASS** (`690.41s`, `0` skipped), **`mock_lab` `39/39` External PASS**, **`RouterConformanceHarness` `7/7 + RC11` PASS**, **`nhctl` `22/22` parity**, **`108/108` empirical probes PASS**, Forensic Auditor **`CLEAN`**.
- **Chưa làm / Để ngỏ (`DEFERRED / OPTIONAL`):** **M7 Quality Rounds 3–5** (Streaming/SSE/WAL concurrency, Edge cases & RBAC parity, Adversarial E2E stress) tạm hoãn theo chỉ thị `2026-11-23` — xem chi tiết tại `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` §IV. *(Lưu ý: `44/44` `mock_lab` Internal suite chạy bên trong repo `D:\Code\protocol-bridge`, không thuộc scope black-box External `39/39` của `nh-router`.)*
