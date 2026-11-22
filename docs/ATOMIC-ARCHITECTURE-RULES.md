# ATOMIC-ARCHITECTURE-RULES.md — Bộ Quy Tắc Kiến Trúc Micro-Atom & CLI Agent-First (`0.1.1-rules`)

> [!WARNING]
> **[LEGACY / SUPERSEDED — 2026-11-22]:** Tài liệu này mô tả chuẩn `A1–A8` (`*_atoms/` phẳng) của bản Backend `0.2.0` cũ và **chứa bẫy cũ** (dòng 60 ghi sai tên SSE `route_state_committed` — tên đúng mà FE `ui/dist/` lắng nghe là **`routing_committed`**).  
> Chuẩn kiến trúc hiện hành cho Backend `v0.3.0-greenfield` là **`B1–B10` (`33` Folder-per-Atom)** tại [`docs/BACKEND-REBUILD-PLAN.md`](BACKEND-REBUILD-PLAN.md), [`docs/backend/ATOM-DEV-GUIDE.md`](backend/ATOM-DEV-GUIDE.md) và [`app/AGENTS.md`](../app/AGENTS.md). File này được giữ lại chỉ để đối chiếu lịch sử và bảo toàn `tests/test_design_spec.py`.

**Phiên bản:** `0.1.1-rules`  
**Ngày lập:** `2026-11-20` (đã vá toàn bộ `AB-01`..`AB-10` và `AI-01`..`AI-10` từ `docs/ATOMIC-RULES-AUDIT-2026-11-20.md`)  
**Trạng thái:** Bản quy chuẩn hoàn chỉnh đã đóng các lỗ hổng kiểm chứng thực nghiệm (`AB-01`..`AB-10`), sẵn sàng cho Pha 1 khởi tạo `d:\Code\nh-router\app\`.  
**Repo mục tiêu:** `d:\Code\nh-router`  
**Repo đối chiếu thực nghiệm:** `D:\Code\smart-ai-router` (v2.7.77)

---

## Mục đích tài liệu (dành cho AI Agent Review & Triển khai)

Tài liệu này quy định **luật tổ chức mã nguồn và bề mặt điều khiển** cho toàn bộ `nh-router`. Khác với `docs/BACKEND-PLAN.md` (đặc tả schema DB, bảo mật, logic định tuyến và REST API), tài liệu này chốt:
1. Cách cắt nhỏ 100% logic thành các **Micro-Atom ≤ 250 dòng** (`50–180 dòng` mục tiêu) để bất kỳ AI Agent nào cũng đọc hết 1 file trong 1 lượt và sửa đúng 1 điểm.
2. Cấu trúc thư mục phẳng tối đa 2 cấp dưới `app/` kèm chuẩn đặt tên `1-Hop Glob` và header `[ATOM]` để Agent định vị chính xác file đích chỉ bằng **1 lệnh `glob`/`grep`** mà không phải đọc mò toàn repo.
3. Kiến trúc **Agent-First / CLI-First**: CLI `nhctl` (`python -m app.cli`) là **bề mặt điều khiển SỐ 1 (Primary Surface)**; Web UI (`Lit + Vite`) và REST API (`/api/*`) là **bề mặt phụ (Secondary View)** phục vụ người dùng giám sát và thao tác trực quan trên cùng một Core Micro-Atoms.

### Tài liệu nguồn sự thật liên quan (đường dẫn tuyệt đối)
- Quy tắc nạp tự động cho Agent ở gốc repo: `d:\Code\nh-router\AGENTS.md`
- Kế hoạch thiết kế kỹ thuật Backend (`0.2.0-plan-rev2`): `d:\Code\nh-router\docs\BACKEND-PLAN.md`
- Đặc tả tổng thể: `d:\Code\nh-router\SPEC.md`
- Quyết định kiến trúc đã chốt: `d:\Code\nh-router\docs\DESIGN.md`
- Bề mặt tool cho agent & hộp lệnh ⌘K: `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md`

---

## 1. Số Đo Thật Từ Repo Cũ & Bài Học Anti-Regression (`D:\Code\smart-ai-router`)

### 1.1. Số đo thật trên đĩa tại `D:\Code\smart-ai-router\app\` (đo ngày `2026-11-20`)

Kiểm đếm trực tiếp các file trọng yếu trong repo cũ cho thấy trần `650 dòng` vẫn khiến các file "atom" phình to thành monolith thu nhỏ, chứa nhiều hàm hỗn tạp:

| File tại `D:\Code\smart-ai-router\app\` | Kích thước (bytes) | Số dòng thực tế (đo `2026-11-20`) | Vấn đề thực tế gặp phải |
|---|---:|---:|---|
| `adapters\upstream_atoms\stream_executor.py` | 35.444 | 629 | Sát trần 650 dòng, trộn vòng lặp SSE, đọc token usage, timeout TTFT và giải phóng socket |
| `core\pm_atoms\wallet_probe.py` | 29.386 | 625 | Trộn đọc balance API, parser 402, test key bằng `/chat/completions`, và health ping |
| `db\storage_atoms\schema_migration.py` | 28.343 | 620 | Trộn DDL 7 bảng, migration cột lịch sử và dọn dẹp DB |
| `adapters\norm_atoms\openai_responses.py` | 24.173 | 617 | Trộn dịch request, dịch response non-stream và state machine stream translator |
| `api\proxy_endpoints.py` | 25.037 | 615 | Trộn auth/scope models, `/v1/models`, chat, messages, responses, image, video |
| `core\pm_atoms\cost_calculator.py` | 25.177 | 571 | Trộn khung giờ peak/off-peak, lookup model và công thức tính tiền/đối soát |
| `adapters\upstream_atoms\non_stream_executor.py` | 26.611 | 558 | Trộn chọn attempt failover và parser response upstream |
| `api\provider_admin_endpoints.py` | 24.923 | 537 | Trộn provider CRUD, key CRUD, affinity, exchange rate, health probe |
| `adapters\norm_atoms\openai_to_anthropic.py` | 17.736 | 451 | Trộn chuyển đổi 2 chiều request và response |
| `adapters\upstream_atoms\failover_policy.py` | 19.928 | 434 | Trộn nhận diện cạn ví B28, OAuth refresh wait B80b và lọc attempt |
| `main.py` | 14.820 | 410 | Facade vượt quá 400 dòng, lẫn re-export, middleware và SSE |
| `adapters\norm_atoms\anthropic_to_openai.py` | 13.550 | 365 | Trộn chuyển đổi request và response |
| `core\session_tracker.py` | 15.622 | 355 | Trộn session fingerprint, prefix hash, semantic tool error và turn tracker |
| `adapters\upstream_atoms\media_executor.py` | 14.417 | 348 | Trộn image generation và video generation |
| `adapters\norm_atoms\stream_translators.py` | 12.188 | 318 | Gộp 2 lớp translator ngược chiều vào cùng 1 file |

### 1.2. Bảy điều đã làm SAI / Hạn chế cũ → Quy chuẩn ĐÚNG của `nh-router`

| # | Cách cũ / Dễ làm SAI | Quy chuẩn BẮT BUỘC của `nh-router` (ĐÚNG) |
|---|---|---|
| 1 | Đặt trần file Atom `≤ 650 dòng` (1 file chứa 10–15 hàm, tốn ~5.000 tokens khi đọc và dễ sửa nhầm hàm bên cạnh). | **Micro-Atom ≤ 250 dòng** (mục tiêu **50–180 dòng**). Facade **≤ 100 dòng** (`normalizer.py ≤ 70 dòng`). HTTP API Adapter **≤ 120 dòng**. Mỗi file làm **đúng 1 việc nguyên tử**. |
| 2 | Gắn 40+ hàm từ các file atom vào 1 God-Class (`StateStorage`, `ProviderManager`, `SmartRouter`) bằng `cls.m = atom_mod.m` (monkeypatching ẩn làm IDE/type-checker mù kiểu và chia sẻ state ngầm). | **Typed Pure Functions + Explicit Context:** Mỗi atom là hàm thuần nhận tường minh `(conn / snapshot, ctx: InvocationContext, args: TypedModel)` và trả về `dataclass`/`BaseModel`. Facade chỉ điều phối hoặc re-export tường minh, không monkeypatch method vào God-Class. |
| 3 | Đặt tên file mơ hồ (`models.py`, `params.py`, `provider_crud.py`) khiến Agent phải mở nhiều file để tìm đúng hàm cần sửa. | **Quy tắc `1-Hop Glob`:** Cấm tuyệt đối các tên file chung chung (`utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`). Tên file phải theo mẫu `<tiền_tố_nhóm>_<hành_động>.py` khớp 1-1 với lệnh CLI và Agent Tool. |
| 4 | Xem Web UI / REST API là bề mặt chính; Agent muốn chỉnh cấu hình phải tự lắp payload `curl` hoặc nhờ người dùng click UI. | **CLI Agent-First (`nhctl`):** CLI `nhctl` (`python -m app.cli`) là bề mặt điều khiển **SỐ 1**. Mọi lệnh đều hỗ trợ `--json` (`schema_version`), mã thoát ngữ nghĩa (`0/2/3/4/5/6/7`), `next_suggested_commands`, 1-shot batch `nhctl draft apply`, `nhctl map --json` và tự xuất schema `nhctl schema --json`. Web UI là bề mặt phụ. |
| 5 | Tách nhiều hàm DB thành nhiều atom rồi để từng atom tự gọi `conn.commit()`, gây gãy atomicity nếu thao tác gọi 3 atom liên tiếp bị lỗi ở bước 3. | **Unit-of-Work Transaction Boundary (`Tx:`):** Các `repo_*` trong `db_atoms/` chỉ nhận `conn: sqlite3.Connection` đang mở (`Tx: participant`) và **TUYỆT ĐỐI KHÔNG tự `commit()`**. Các hàm điều phối cấp lệnh và background/infra được whitelist tường minh (`Tx: owner`, vd `op_commit_and_undo.py`, `catalog_*_crud.py`, `maintenance_retention_60d.py`, `snapshot_store.py`) mới được mở `with storage.transaction() as conn:` (`BEGIN IMMEDIATE`) rồi thực hiện `Transaction-to-Snapshot` (`BI-02`). |
| 6 | CLI sửa thẳng SQLite khi tiến trình Daemon Proxy (`nhctl serve`) đang chạy, làm `In-Memory RoutingSnapshot` của Daemon bị cũ và Web UI không nhận được SSE. | **Dual-Mode CLI Execution & Read-Only Reload Notify (§4.3):** CLI luôn ghi trực tiếp SQLite qua một single writer path (`BEGIN IMMEDIATE`), không forward lệnh ghi qua loopback; nếu Daemon đang chạy cùng DB (`db_path_realpath` + `process_start_time`), CLI gửi tín hiệu read-only `POST /api/internal/reload-snapshot` kèm `daemon_control_token` để Daemon cập nhật RAM Snapshot + bắn SSE `route_state_committed` ngay lập tức. |
| 7 | Bê nguyên các file > 250 dòng từ `smart-ai-router` (`stream_executor.py` 629 dòng, `wallet_probe.py` 625 dòng...) sang `nh-router`. | **Phân rã trước khi kế thừa (§3.3):** Toàn bộ module kế thừa từ `smart-ai-router` phải cắt thành các Micro-Atom ≤ 250 dòng ngay khi đưa sang `d:\Code\nh-router\app\`. |

---

## 2. Tám Quy Tắc Bất Biến (Mandatory Rules `A1`–`A8`)

### Quy tắc `A1`: Trần Kích Thước Micro-Atom (`50–180 dòng` mục tiêu, Trần cứng `≤ 250 dòng`)
- Mọi file mã nguồn nằm trong các thư mục `*_atoms/` (gồm `cli_atoms`, `db_atoms`, `auth_atoms`, `classify_atoms`, `gate_atoms`, `error_atoms`, `draft_atoms`, `catalog_atoms`, `billing_atoms`, `assistant_atoms`, `norm_atoms`, `upstream_atoms`) **tuyệt đối không vượt quá 250 dòng** (tính tổng số dòng vật lý của file kể cả docstring và khoảng trắng).
- Mục tiêu chuẩn khi thiết kế mới: **50–180 dòng / file**.
- Một file Atom chạm mốc `> 250 dòng` phải tách đôi trước khi commit; bài test `tests/test_atomic_architecture.py` sẽ chặn FAIL ngay.

### Quy tắc `A2`: Trần Kích Thước Facade (`≤ 100 dòng`) & Thin HTTP API Adapter (`≤ 120 dòng`)
- Các file Facade đầu mối:
  - `app/config.py`: `≤ 100 dòng`
  - `app/main.py`: `≤ 100 dòng` (khởi tạo `FastAPI`, `lifespan`, B92 shutdown bridge, gắn middleware & router)
  - `app/cli/__main__.py`: `≤ 60 dòng`, `app/cli/main.py`: `≤ 100 dòng`
  - `app/db/storage.py`: `≤ 100 dòng`
  - `app/core/control_plane.py`: `≤ 100 dòng`
  - `app/core/routing_engine.py`: `≤ 100 dòng`
  - `app/adapters/normalizer.py`: `≤ 70 dòng`, `app/adapters/upstream.py`: `≤ 100 dòng`
- Các file HTTP Adapter trong `app/api/*.py`: mỗi file `≤ 120 dòng` — **chỉ** đọc HTTP request, dựng `InvocationContext`, gọi thẳng vào Core/DB Micro-Atoms và map HTTP status code + JSON response. Cấm chứa SQL hoặc logic nghiệp vụ.

### Quy tắc `A3`: Typed Pure Functions & Explicit Transaction Boundary (Không God-Class)
- Không tạo God-Class `ProviderManager` hay `StateStorage` nhồi hàng chục method bằng `cls.m = atom.m`.
- Mọi Atom là hàm thuần có type hint đầy đủ ở đầu vào và đầu ra (`dataclass` hoặc `pydantic.BaseModel`).
- Ranh giới transaction:
  - Mọi file atom phải khai báo rõ quyền transaction ở dòng 3 của header `[ATOM]` (`Tx: owner | participant | none`).
  - Các hàm `repo_*` trong `app/db/db_atoms/` mang `Tx: participant`, **chỉ nhận `conn: sqlite3.Connection`** làm tham số đầu tiên và **CẤM tự gọi `conn.commit()` hoặc `conn.rollback()`**.
  - Chỉ các atom `Tx: owner` (gồm các entry dispatcher ở `draft_atoms/`, `catalog_atoms/`, `billing_atoms/` và các background/infra atom được whitelist như `maintenance_retention_60d.py`, `snapshot_store.py`) được phép mở `with storage.transaction() as conn:` (`BEGIN IMMEDIATE`), sau khi thoát khối an toàn mới hoán đổi `RoutingSnapshot` (`BI-02`) và phát SSE.

### Quy tắc `A4`: Quy Tắc Đặt Tên `1-Hop Glob` (Nhìn Tên Biết Ngay)
- **Cấm tuyệt đối** tạo bất kỳ file nào mang tên chung chung sau trong `app/`:
  `utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py`.
- Mọi tên file trong `*_atoms/` bắt buộc theo chuẩn `<nhóm>_<hành_động_hoặc_đối_tượng>.py`:
  - Ví dụ: `op_assign_template.py`, `gate_time_windows.py`, `err_step_next_key.py`, `cli_draft_verify_and_commit.py`, `repo_logs_query_and_turns.py`.
- Khi đặt tên type dùng chung (ví dụ cấu trúc `RequestProfile`, `GateDecision`, `DraftState`), đặt ngay trong file atom sở hữu khái niệm đó (vd `classify_request_type.py`, `evaluate_leg_and_gate.py`, `tool_schema_and_aliases.py`) thay vì gom vào một file `models.py` chung.

### Quy tắc `A5`: Cây Thư Mục Phẳng Tối Đa 2 Cấp Dưới `app/` & DAG Một Chiều
- Mọi file mã nguồn nghiệp vụ nằm ở độ sâu tối đa: `app/<layer>/<domain_atoms>/<atom_file>.py` (không tạo thêm thư mục con lồng cấp 3 bên trong `*_atoms/`).
- **Phụ thuộc một chiều (DAG — Directed Acyclic Graph)** chống circular import:
  ```text
  Tầng 4 (Bề mặt):  app/cli/* (CHÍNH)    app/api/* (PHỤ)    app/main.py
                         │                      │                │
                         └──────────┬───────────┴────────────────┘
                                    ▼
  Tầng 3 (Lõi):     app/core/control_plane.py & *_atoms/*    app/core/routing_engine.py
                                    │                                    │
                                    ├──────────────────┬─────────────────┘
                                    ▼                  ▼
  Tầng 2 (Cầu nối):     app/adapters/*            app/db/* (storage + db_atoms)
                                    │                  │
                                    └────────┬─────────┘
                                             ▼
  Tầng 1 (Gốc):                       app/config.py
  ```
- **Luật cấm chiều ngược:**
  - `db_atoms` không bao giờ import từ `core`, `adapters`, `cli`, hoặc `api`.
  - `adapters` không import từ `cli` hoặc `api`.
  - `core` không import từ `cli` hoặc `api`.
  - Các atom cùng tầng nếu cần chia sẻ type thì chỉ import type từ `tool_schema_and_aliases.py` / `classify_request_type.py` dưới `if TYPE_CHECKING:` hoặc theo thứ tự tầng con cố định (nhánh `draft_atoms` có thể gọi `classify_atoms`/`gate_atoms`/`error_atoms` để chạy `simulate`, không được gọi ngược lại).

### Quy tắc `A6`: Header Định Danh `[ATOM]` 3 Dòng Đầu File (`1-Hop Grep Rule`)
Mọi file trong `*_atoms/` **bắt buộc** mở đầu bằng đúng khuôn docstring 3 dòng sau:
```python
"""[ATOM] core/draft_atoms/op_assign_and_client_stage — Gán template vào ô (client, loại) và stage sửa/xóa client.
CLI: nhctl draft assign-template | Tool: assign_template, stage_client_changes | Spec: DESIGN.md §1, UI-SPEC.md §15
Tx: owner | Inputs: (conn, ctx: InvocationContext, args) -> Outputs: DraftMutationResult"""
```
*Ghi chú:* Nếu atom chỉ phục vụ nội bộ Data Plane / DB (không có lệnh CLI riêng), vẫn phải giữ đủ 3 dòng header với `CLI: internal (via nhctl serve / nhctl <parent>) | Tool: none` và `Tx: participant` (hoặc `Tx: none` cho hàm thuần không chạm DB).

**Lệnh 1-Hop Grep cho Agent (đã kiểm chứng trên Windows PowerShell 5.1 & pwsh — tránh `app\**\*.py` vì PS 5.1 trả về 0 file):**
```powershell
Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern '^"""\[ATOM\]|CLI:|Tool:|Tx:'
```
Hoặc dùng thẳng lệnh CLI tích hợp (không phụ thuộc shell): `nhctl map --json`.

### Quy tắc `A7`: CLI Parity Gate (`nhctl` là Chính, UI là Phụ)
- **CLI Parity Gate (2 chiều):** 100% trong số 22 Agent Tools trong `SKILL.md §2` **bắt buộc phải có lệnh CLI tương ứng** trong `app/cli/cli_atoms/`, và ngược lại mọi lệnh sửa/đọc routing & catalog trên CLI/API đều phải khai báo rõ ràng là `Tool` trong `SKILL.md §2` hoặc thuộc nhóm `Admin/Query CLI` chuẩn hóa (không có "tool ma").
- Không bao giờ tồn tại một tính năng chỉ bấm được trên Web UI mà Agent không gọi được qua `nhctl ... --json`.
- Mọi lệnh CLI `nhctl` bắt buộc hỗ trợ:
  1. Cờ `--json` (hoặc biến môi trường `NH_OUTPUT=json`) xuất JSON envelope chuẩn (kèm `schema_version: "1.0"`) trên `stdout`, không trộn log text vào `stdout` (log chẩn đoán đi qua `stderr`).
  2. Mã thoát ngữ nghĩa (`Semantic Exit Codes`: `0`, `2`, `3`, `4`, `5`, `6`, `7`).
  3. Trường `next_suggested_commands` dẫn hướng bước tiếp theo cho Agent (ví dụ sau `draft create` gợi ý `draft add-leg`, `draft validate`, `draft simulate`).

### Quy tắc `A8`: Tự Động Kiểm Chứng Bằng Pytest AST & Line-Count Guard
- Mọi rule `A1`–`A7` được kiểm chứng tự động mỗi khi chạy `python -m pytest` qua bài test `tests/test_atomic_architecture.py` (mẫu chi tiết ở Mục 6) — vi phạm bất kỳ quy tắc nào đều fail suite và bị `pre-commit` hook chặn lại.

---

## 3. Cây Thư Mục Micro-Atom Đích & Bảng Phân Rã Module Kế Thừa

### 3.1. Cây thư mục đầy đủ dự kiến của `d:\Code\nh-router\app\`

Tổng cộng dự kiến **76 Micro-Atoms** (`cli 9 + db 13 + auth 2 + classify 2 + gate 4 + error 5 + draft 11 + catalog 6 + billing 4 + assistant 2 + norm 8 + upstream 10`) + **9 Thin Facades** + **6 Thin HTTP API Adapters**, cấu trúc 2 cấp rõ ràng:

```text
d:\Code\nh-router\
├── AGENTS.md                                      # Quy tắc nạp tự động cho mọi AI Agent vào workspace
├── docs\
│   ├── ATOMIC-ARCHITECTURE-RULES.md               # Tài liệu này (Quy chuẩn A1-A8, CLI nhctl, Decomposition Map)
│   └── BACKEND-PLAN.md                            # Kế hoạch kỹ thuật Backend (DDL 13+3 bảng, bảo mật BR-01..10, BI-01..10)
└── app\
    ├── config.py                                  # Hằng số cấu hình & env vars (≤ 100 dòng)
    ├── main.py                                    # FastAPI Thin Facade, Lifespan, B92 Bridge (≤ 100 dòng)
    │
    ├── cli\                                       # [BỀ MẶT SỐ 1 — CHÍNH] CLI `nhctl` Agent-First
    │   ├── __main__.py                            # Entrypoint `python -m app.cli` (≤ 60 dòng)
    │   ├── main.py                                # Parser gốc, --json formatter, Dual-Mode router (≤ 100 dòng)
    │   └── cli_atoms\                             # 9 Micro-Atoms (≤ 250 dòng/file)
    │       ├── cli_state_and_schema.py            # `nhctl state show`, `catalog list`, `schema`, `map`
    │       ├── cli_draft_template_ops.py          # `nhctl draft create|discard|create-template|clone|rename|reorder|delete`
    │       ├── cli_draft_leg_and_assign_ops.py    # `nhctl draft assign-template|add-leg|remove-leg|move-leg|set-attribute|set-error-script`
    │       ├── cli_draft_verify_and_commit.py     # `nhctl draft validate|simulate|diff|commit|apply`, `version list|undo`
    │       ├── cli_providers_and_wallets.py       # `nhctl provider list|add|update|toggle|delete|test|models|refresh-balance`
    │       ├── cli_legs_and_keys.py               # `nhctl leg add|update|toggle|delete|stats`, `key add|update|delete|test|reveal`
    │       ├── cli_clients.py                     # `nhctl client list|add|update|toggle|rotate-token|delete`
    │       ├── cli_logs_and_turns.py              # `nhctl logs requests|turns|show|tag|untag|export`
    │       └── cli_dashboard_and_ask.py           # `nhctl dashboard summary`, `nhctl ask "<lệnh>"`, `nhctl serve`
    │
    ├── db\                                        # Tầng SQLite WAL, Bảo mật & Snapshot (1 nguồn sự thật)
    │   ├── storage.py                             # DB Facade, Connection & transaction() UoW manager (≤ 100 dòng)
    │   └── db_atoms\                              # 13 Micro-Atoms (≤ 250 dòng/file, KHÔNG tự commit())
    │       ├── schema_ddl.py                      # DDL 13+3 bảng & indexes
    │       ├── crypto_aead.py                     # AEAD (`NH_ROUTER_SECRET_KEY`) & SHA-256 token hash
    │       ├── ssrf_outbound_guard.py             # `validate_outbound_url` chống SSRF & DNS rebinding
    │       ├── snapshot_store.py                  # `RoutingSnapshot` bất biến + `Transaction-to-Snapshot` (`BI-02`)
    │       ├── repo_providers_and_wallets.py      # SQL cho `providers` & `wallet_snapshots`
    │       ├── repo_legs_and_credentials.py       # SQL cho `legs`, `leg_credentials`, `key_reveal_logs`
    │       ├── repo_templates_and_clients.py      # SQL cho `templates`, `template_legs`, `clients`, `client_assignments`
    │       ├── repo_drafts_and_versions.py        # SQL cho `routing_state_meta`, `routing_drafts`, `routing_versions`
    │       ├── repo_sessions_and_attempts.py      # SQL cho `sessions`, ghi `request_logs` + `request_attempts`
    │       ├── repo_logs_query_and_turns.py       # Phân trang lazy Request & Lượt prompt (đợt 10)
    │       ├── repo_tags_and_export.py            # `log_tags` & stream export `JSONL`/`CSV`/`JSON`
    │       ├── repo_dashboard_metrics.py          # 4 KPI, biểu đồ, top leg, theo client/provider
    │       └── maintenance_retention_60d.py       # Purge theo lô `LIMIT 1000` sau 60 ngày & vacuum
    │
    ├── core\                                      # Tầng Nghiệp vụ Lõi
    │   ├── control_plane.py                       # Control Plane Facade & Permission Matrix (≤ 100 dòng)
    │   ├── routing_engine.py                      # Data Plane Facade điều phối chạy dây (≤ 100 dòng)
    │   ├── auth_atoms\
    │   │   ├── invocation_context.py              # 4 Principal (`proxy_client`, `ui_admin`, `external_agent`, `internal_assistant`)
    │   │   └── csrf_and_ticket_guard.py           # Same-Origin/CSRF guard & single-use SSE ticket
    │   ├── classify_atoms\
    │   │   ├── classify_request_type.py           # `TEXT_TOOL` / `VISION` / `IMAGE` / `VIDEO` + `RequestProfile`
    │   │   └── extract_token_and_output_limits.py # `max_output_tokens`/`max_completion_tokens`/`max_tokens` & ước lượng context
    │   ├── gate_atoms\
    │   │   ├── evaluate_leg_and_gate.py           # Phép AND tổng hợp mọi cổng của 1 leg
    │   │   ├── gate_status_and_quota.py           # Provider/Leg active, `quota_exhausted_until`, key/OAuth ready
    │   │   ├── gate_capabilities_and_limits.py    # Capabilities Allow/Block & ngưỡng context/output
    │   │   └── gate_time_windows.py               # Khung giờ giá (hỗ trợ qua nửa đêm) & `price_modifier`
    │   ├── error_atoms\
    │   │   ├── error_presets_and_validator.py     # 3 preset (`standard`, `persistent`, `fail_fast`) & kiểm chứng chuỗi
    │   │   ├── classify_upstream_failure.py       # Phân loại exhaustive (tách `provider_quota_exhausted` vs `key_exhausted`)
    │   │   ├── execute_error_script_step.py       # Con trỏ `retry(n)` + `cooldown_key` + `mark_key_dead` + `next_key`
    │   │   ├── sanitize_secret_in_error.py        # Che `[REDACTED]` bí mật trong error message
    │   │   └── format_path_summary.py             # Sinh `path_summary` rút gọn ≤ 3 leg & `path_full`
    │   ├── draft_atoms\
    │   │   ├── tool_schema_and_aliases.py         # Pydantic schema chuẩn & alias từ `SKILL.md`
    │   │   ├── query_route_state_and_stats.py     # `get_route_state`, `list_catalog` (masked), `get_leg_stats`
    │   │   ├── op_create_and_discard_draft.py     # `create_draft`, `discard_draft`
    │   │   ├── op_template_lifecycle.py           # `create_template`, `clone_template`, `rename_template`, `reorder_templates`, `delete_template`
    │   │   ├── op_assign_and_client_stage.py      # `assign_template`, `stage_client_changes`
    │   │   ├── op_leg_chain_order.py              # `add_leg`, `remove_leg`, `move_leg`
    │   │   ├── op_leg_attributes_and_script.py    # `set_attribute`, `set_error_script` (field-level delta + `base_entity_revision`)
    │   │   ├── op_validate_draft.py               # `validate` (8 Errors + 3 Warnings)
    │   │   ├── op_simulate_draft.py               # `simulate` dùng chung `classify_atoms` + `gate_atoms` + `error_atoms`
    │   │   ├── op_diff_draft.py                   # `diff` (tóm tắt tiếng Việt + `is_destructive`)
    │   │   └── op_commit_and_undo.py              # `commit` (`BEGIN IMMEDIATE` 5 check, patch-by-field) & `undo_version`
    │   ├── catalog_atoms\
    │   │   ├── catalog_provider_crud.py           # Thêm/sửa/toggle/xóa provider
    │   │   ├── catalog_leg_crud.py                # Thêm/sửa/toggle/xóa leg (khóa khi nằm trong dây hoặc open draft)
    │   │   ├── catalog_credential_crud.py         # Thêm/sửa/xóa/test/reveal key & OAuth account
    │   │   ├── catalog_client_crud.py             # Thêm/sửa/toggle/rotate-token/xóa client
    │   │   ├── probe_topup_wallet.py              # Đọc balance API, `_wallet_numbers_from_body`, ghi `wallet_snapshots`
    │   │   └── probe_remote_models_and_health.py  # Test kết nối `base_url` & lấy danh sách model thật từ API
    │   ├── billing_atoms\
    │   │   ├── calculate_attempt_cost.py          # Tính `cost_vnd`, `official_cost_vnd`, `saved_vnd` cấp attempt
    │   │   ├── session_fingerprint_and_prefix.py  # `compute_session_fingerprint` (B10) & `compute_prefix_hash`
    │   │   ├── turn_prompt_tracker.py             # Gắn `turn_id` (fallback `single_<req_id>`) & `extract_active_user_prompt`
    │   │   └── cost_verification_audit.py         # Đối soát chi phí `verification_status`
    │   └── assistant_atoms\
    │       ├── parse_vietnamese_command.py        # Phân loại `query_answer` / `clarification` / `draft_proposal`
    │       └── run_assistant_draft_flow.py        # Gọi nội bộ dưới `principal="internal_assistant"` (draft-only)
    │
    ├── adapters\                                  # Tầng Chuẩn hóa Giao thức & Thực thi Upstream (≤ 250 dòng/file)
    │   ├── normalizer.py                          # Facade chuyển đổi giao thức (≤ 70 dòng)
    │   ├── upstream.py                            # Facade thực thi upstream (≤ 100 dòng)
    │   ├── norm_atoms\                            # Tách từ `smart-ai-router/app/adapters/norm_atoms/` (mỗi file 1 chiều duy nhất, AB-09)
    │   │   ├── norm_openai_to_anthropic_req.py    # Request OpenAI -> Anthropic
    │   │   ├── norm_openai_to_anthropic_resp.py   # Response Anthropic -> OpenAI (khi client gọi OpenAI, upstream trả Anthropic)
    │   │   ├── norm_anthropic_to_openai_req.py    # Request Anthropic -> OpenAI
    │   │   ├── norm_anthropic_to_openai_resp.py   # Response OpenAI -> Anthropic (khi client gọi Anthropic, upstream trả OpenAI)
    │   │   ├── norm_stream_anth_to_oai.py         # SSE Translator Anthropic -> OpenAI
    │   │   ├── norm_stream_oai_to_anth.py         # SSE Translator OpenAI -> Anthropic
    │   │   ├── norm_responses_request_resp.py     # OpenAI Responses API request/response (B96)
    │   │   └── norm_responses_stream.py           # OpenAI Responses API SSE translator (B96)
    │   └── upstream_atoms\                        # Tách từ `smart-ai-router/app/adapters/upstream_atoms/`
    │       ├── up_http_pool_and_headers.py        # Shared `httpx.AsyncClient` pool & dựng header qua SSRF guard
    │       ├── up_stream_capacity.py              # B95 `stream_slot()`, `release_attempt()`, `snapshot()` (150 dòng cũ -> giữ gọn)
    │       ├── up_stream_graceful_close.py        # B73/B94 `graceful_close_chunks()` (61 dòng)
    │       ├── up_stream_runner.py                # Vòng lặp stream bên ngoài + `try...finally` B95 + shielded log flush
    │       ├── up_stream_sse_reader.py            # Đọc từng dòng SSE, phát hiện `sent_done` (B94) & TTFT timeout
    │       ├── up_stream_usage_extractor.py       # Trích token usage & cache read/write cuối luồng
    │       ├── up_non_stream_runner.py            # Gọi upstream non-streaming + đọc HTTP status/body
    │       ├── up_response_parser.py              # Parse JSON response, usage & thông báo lỗi upstream
    │       ├── up_media_image_runner.py           # Thực thi `/v1/images/generations`
    │       └── up_media_video_runner.py           # Thực thi `/v1/videos/generations`
    │
    └── api\                                       # [BỀ MẶT SỐ 2 — PHỤ] Thin FastAPI Adapters (≤ 120 dòng/file)
        ├── api_proxy.py                           # `/v1/*` (`chat/completions`, `messages`, `responses`, `images`, `videos`, `models`)
        ├── api_studio_and_agent.py                # `/api/studio/*`, `/api/agent/tool`, `/api/command`
        ├── api_catalog_providers_legs.py          # `/api/providers/*`, `/api/legs/*`, `/api/keys/*`
        ├── api_clients.py                         # `/api/clients/*`
        ├── api_dashboard_and_logs.py              # `/api/dashboard`, `/api/logs/*`
        └── api_health_and_sse.py                  # `/health`, `/api/events/ticket`, `/api/events`, `/api/internal/reload-snapshot`
```

### 3.2. Bảng Phân Rã Bắt Buộc (Decomposition Map) cho các file `> 250 dòng` kế thừa từ `smart-ai-router`

| File nguồn tại `D:\Code\smart-ai-router\app\` | Dòng thật | Phải tách thành các Micro-Atoms tại `d:\Code\nh-router\app\` (mỗi file ≤ 250 dòng) |
|---|---:|---|
| `adapters/upstream_atoms/stream_executor.py` | 629 | `up_stream_runner.py` (~180d) + `up_stream_sse_reader.py` (~180d) + `up_stream_usage_extractor.py` (~140d) + `up_stream_graceful_close.py` (61d) |
| `adapters/upstream_atoms/non_stream_executor.py` | 558 | `up_non_stream_runner.py` (~160d) + `up_response_parser.py` (~150d) *(phần failover cũ bỏ, thay bằng `error_atoms`)* |
| `adapters/upstream_atoms/media_executor.py` | 348 | `up_media_image_runner.py` (~160d) + `up_media_video_runner.py` (~170d) |
| `adapters/norm_atoms/openai_responses.py` | 617 | `norm_responses_request_resp.py` (~220d) + `norm_responses_stream.py` (~220d) |
| `adapters/norm_atoms/openai_to_anthropic.py` | 451 | `norm_openai_to_anthropic_req.py` (~210d) + `norm_openai_to_anthropic_resp.py` (~210d) |
| `adapters/norm_atoms/anthropic_to_openai.py` | 365 | `norm_anthropic_to_openai_req.py` (~180d) + `norm_anthropic_to_openai_resp.py` (~180d) |
| `adapters/norm_atoms/stream_translators.py` | 318 | `norm_stream_anth_to_oai.py` (~160d) + `norm_stream_oai_to_anth.py` (~160d) |
| `core/pm_atoms/wallet_probe.py` | 625 | `probe_topup_wallet.py` (~180d) + `probe_remote_models_and_health.py` (~170d) |
| `core/pm_atoms/cost_calculator.py` | 571 | `calculate_attempt_cost.py` (~190d) + `cost_verification_audit.py` (~160d) |
| `core/session_tracker.py` | 355 | `session_fingerprint_and_prefix.py` (~160d) + `turn_prompt_tracker.py` (~180d) |
| `db/storage_atoms/schema_migration.py` | 620 | `schema_ddl.py` (~210d) + `maintenance_retention_60d.py` (~140d) *(bỏ migration bảng cũ từ 2.x)* |
| `adapters/upstream_atoms/failover_policy.py` | 434 | `classify_upstream_failure.py` (~160d, giữ nhận diện B28/BUG-01) + `gate_status_and_quota.py` (~140d, giữ OAuth B80b) |
| `api/proxy_endpoints.py` | 615 | `api_proxy.py` (≤ 120d — chỉ route HTTP vào `routing_engine` & `classify_atoms`) |
| `api/provider_admin_endpoints.py` | 537 | `api_catalog_providers_legs.py` (≤ 120d) + `catalog_provider_crud.py` + `catalog_leg_crud.py` + `catalog_credential_crud.py` |
| `main.py` | 410 | `app/main.py` (≤ 100d — lifespan + B92 bridge) + `api_health_and_sse.py` (≤ 120d) + `csrf_and_ticket_guard.py` |

*(Lưu ý: phần lớn số dòng trong `smart-ai-router` bị phình do trộn logic chọn đường `router_atoms` hoặc kiểm tra file JSON cũ; khi bỏ những phần đó và tách theo bảng trên, mọi file đích đều dễ dàng giữ ở khoảng `80–210 dòng`.)*

### 3.3. Ma Trận Hướng Dịch Giao Thức Một Chiều (`client_protocol × upstream_protocol` — `AB-09`, `AI-09`)

Mỗi file `norm_*` chịu trách nhiệm **đúng 1 hướng** trên ma trận 8 tổ hợp (OpenAI Chat, Anthropic Messages, OpenAI Responses):

| Chiều gọi (`Client → Upstream`) | Request (`Client → Upstream`) | Response Non-Stream (`Upstream → Client`) | Stream SSE (`Upstream → Client`) |
|---|---|---|---|
| `OpenAI Chat → Anthropic` | `norm_openai_to_anthropic_req.py` | `norm_openai_to_anthropic_resp.py` | `norm_stream_anth_to_oai.py` |
| `Anthropic → OpenAI Chat` | `norm_anthropic_to_openai_req.py` | `norm_anthropic_to_openai_resp.py` | `norm_stream_oai_to_anth.py` |
| `OpenAI Chat / Anthropic ↔ Responses` | `norm_responses_request_resp.py` | `norm_responses_request_resp.py` | `norm_responses_stream.py` |

---

## 4. Đặc Tả Kiến Trúc CLI Agent-First (`nhctl` / `python -m app.cli`)

### 4.1. Bảng Ánh Xạ Toàn Diện CLI ↔ Agent Tool ↔ Micro-Atom ↔ REST API (Phụ)

| Nhóm | Lệnh CLI `nhctl` (Chính) | Agent Tool tương ứng (`SKILL.md §2`) | File Micro-Atom đích | REST API Phụ (`app/api/*`) |
|---|---|---|---|---|
| **Trạng thái & Schema** | `nhctl state show [--template ID] --json`<br>`nhctl catalog list --json`<br>`nhctl schema [TOOL] --json`<br>`nhctl map --json` | `get_route_state`<br>`list_catalog`<br>*(CLI schema introspection)*<br>*(CLI atom map)* | `cli_state_and_schema.py` → `query_route_state_and_stats.py` | `GET /api/studio/state`<br>`GET /api/studio/catalog` |
| **Bản nháp & Template** | `nhctl draft create --base-version N`<br>`nhctl draft discard --draft ID`<br>`nhctl draft create-template --draft ID --name NAME`<br>`nhctl draft clone-template --draft ID --from SRC --name NAME`<br>`nhctl draft rename-template --draft ID --template T --name NAME`<br>`nhctl draft reorder-templates --draft ID --ids A,B`<br>`nhctl draft delete-template --draft ID --template T` | `create_draft`<br>`discard_draft`<br>`create_template`<br>`clone_template`<br>`rename_template`<br>`reorder_templates`<br>`delete_template` | `cli_draft_template_ops.py` → `op_create_and_discard_draft.py`, `op_template_lifecycle.py` | `POST /api/studio/drafts`<br>`DELETE /api/studio/drafts/{id}`<br>`POST /api/studio/drafts/{id}/ops` |
| **Gán & Sửa dây trong Nháp** | `nhctl draft assign-template --draft ID --client C --type T --template TPL`<br>`nhctl draft add-leg --draft ID --template TPL --leg L [--pos N]`<br>`nhctl draft remove-leg --draft ID --template TPL --leg L`<br>`nhctl draft move-leg --draft ID --template TPL --leg L --to-index N`<br>`nhctl draft set-attribute --draft ID --leg L --attr A --mode M [--expected-revision R]`<br>`nhctl draft set-error-script --draft ID --leg L (--preset P \| --rules JSON) [--expected-revision R]` | `assign_template`<br>`add_leg`<br>`remove_leg`<br>`move_leg`<br>`set_attribute`<br>`set_error_script` | `cli_draft_leg_and_assign_ops.py` → `op_assign_and_client_stage.py`, `op_leg_chain_order.py`, `op_leg_attributes_and_script.py` | `POST /api/studio/drafts/{id}/ops` |
| **Kiểm chứng, Commit & Undo** | `nhctl draft validate --draft ID`<br>`nhctl draft simulate [--draft ID] --profile JSON`<br>`nhctl draft diff --draft ID`<br>`nhctl draft commit --draft ID --base-version N --draft-revision R`<br>`nhctl draft apply -f ops.json [--commit]`<br>`nhctl version list` / `nhctl version undo --to V` | `validate`<br>`simulate`<br>`diff`<br>`commit`<br>*(1-shot batch)*<br>`undo_version` | `cli_draft_verify_and_commit.py` → `op_validate_draft.py`, `op_simulate_draft.py`, `op_diff_draft.py`, `op_commit_and_undo.py` | `POST /api/studio/drafts/{id}/validate|simulate|commit`<br>`GET /api/studio/drafts/{id}/diff`<br>`GET /api/studio/versions`, `POST .../undo` |
| **Providers & Ví** | `nhctl provider list|add|update|toggle|delete|test|models|refresh-balance` | *(Admin CLI: catalog provider)* | `cli_providers_and_wallets.py` → `catalog_provider_crud.py`, `probe_*.py` | `/api/providers/*` |
| **Legs & Keys / OAuth** | `nhctl leg add|update|toggle|delete|stats`<br>`nhctl key add|update|delete|test|reveal` | `get_leg_stats` + *(Admin CLI: leg/key)* | `cli_legs_and_keys.py` → `catalog_leg_crud.py`, `catalog_credential_crud.py` | `/api/legs/*`, `/api/keys/*` |
| **Clients** | `nhctl client list|add|update|toggle|rotate-token|delete` | `stage_client_changes` + *(Admin CLI: client)* | `cli_clients.py` → `catalog_client_crud.py`, `op_assign_and_client_stage.py` | `/api/clients/*` |
| **Logs, Turns & Tags** | `nhctl logs requests [filters...]`<br>`nhctl logs turns [filters...]`<br>`nhctl logs show --request ID` / `--turn SESS::TURN`<br>`nhctl logs tag|untag --target-type ... --target-id ... --tag ...`<br>`nhctl logs export --view requests|turns --format jsonl|csv|json` | *(Query/Tag CLI: logs)* | `cli_logs_and_turns.py` → `repo_logs_query_and_turns.py`, `repo_tags_and_export.py` | `/api/logs/*` |
| **Dashboard, Ask & Serve** | `nhctl dashboard summary [--window 24h]`<br>`nhctl ask "<câu tiếng Việt>"`<br>`nhctl serve [--host 127.0.0.1] [--port 8000]` | *(Query / ⌘K Assistant / Proxy Server)* | `cli_dashboard_and_ask.py` → `repo_dashboard_metrics.py`, `assistant_atoms/*` | `GET /api/dashboard`, `POST /api/command`, `uvicorn` |

> **Một nguồn schema duy nhất (`AB-05`, `AI-05`):** Toàn bộ cờ CLI (`--mode`, `--expected-revision`, `--base-version`, `--draft-revision`) và tham số Agent Tool được sinh từ cùng một Pydantic schema trong `app/core/draft_atoms/tool_schema_and_aliases.py` (`--value` chỉ giữ làm alias đầu vào cho `--mode`, canonical luôn là `mode` khớp `SKILL.md §2.2`).

### 4.2. Hợp Đồng JSON Envelope & Semantic Exit Codes (`A7`)

Mọi lệnh CLI chạy với `--json` (hoặc `NH_OUTPUT=json`) trả về đúng 1 JSON object duy nhất trên `stdout`:

```json
{
  "schema_version": "1.0",
  "ok": true,
  "exit_code": 0,
  "command": "draft.assign_template",
  "actor": "agent:claude-code",
  "version": 42,
  "catalog_revision": 7,
  "draft_id": "drf_8a1f",
  "draft_revision": 2,
  "data": {
    "client_id": "cli-cline",
    "request_type": "TEXT_TOOL",
    "template_id": "tpl-tiet-kiem"
  },
  "warnings": [],
  "errors": [],
  "next_suggested_commands": [
    "nhctl draft validate --draft drf_8a1f --json",
    "nhctl draft simulate --draft drf_8a1f --client cli-cline --type TEXT_TOOL --json"
  ]
}
```

**Bảng Semantic Exit Codes (`AB-10`, `AI-10` — map cả exit `2` mặc định của `argparse` về JSON envelope chuẩn):**

| Exit Code | Ý nghĩa | Khi nào trả về |
|---:|---|---|
| `0` | `OK` | Thao tác thành công (`validate` hợp lệ, `commit` thành công...). |
| `2` | `BAD_PARAM` | Thiếu cờ bắt buộc, sai cú pháp `argparse`, JSON đầu vào sai cú pháp, hoặc tên template bị trùng (`400`). |
| `3` | `NOT_FOUND` | Không tìm thấy `draft_id`, `template_id`, `leg_id`, `client_id`, `provider_id`, hoặc `request_id`. |
| `4` | `VALIDATION_FAILED` | Lệnh `nhctl draft validate` hoặc `commit` phát hiện lỗi cấu hình (client thiếu `TEXT_TOOL`, dây rỗng, capability chưa supported bị set `allow`, `time_windows` chồng lấn...). |
| `5` | `CONFLICT` (`409`) | Lệch `base_version`, `draft_revision` hoặc `--expected-revision` (`entity_revision`) khi sửa/commit; cố xóa template đang được gán, xóa leg đang nằm trong dây/draft, xóa provider còn leg, hoặc xóa client đang bật. |
| `6` | `PERMISSION_DENIED` (`403`) | Vi phạm ma trận phân quyền `InvocationContext` (vd gọi dưới `--principal external_agent` nhưng đòi `reveal` key hay xem raw `client.token`, hoặc `internal_assistant` gọi `commit`). |
| `7` | `INTERNAL_ERROR` (`500`) | Lỗi hệ thống chưa phân loại (SQLite locked/IO error, lỗi đọc khóa AEAD, crash bất ngờ) — luôn trả kèm `errors: [{"code": "INTERNAL_ERROR", ...}]`. |

### 4.3. Cơ Chế Đồng Bộ Giữa CLI `nhctl` và Tiến Trình Daemon Proxy (`Dual-Mode Execution` — vá `AB-08`, `AI-08`)

```mermaid
flowchart LR
    CLI["Agent chạy `nhctl ... --json`"] --> DB["Single Writer Path: Ghi trực tiếp SQLite WAL (`BEGIN IMMEDIATE`)"]
    DB --> CHK{"Daemon `nhctl serve` đang chạy cùng DB (`db_path_realpath` + `process_start_time`)?"}
    CHK -- "Có" --> RPC["Gửi tín hiệu READ-ONLY `POST /api/internal/reload-snapshot` (kèm `daemon_control_token`)"]
    RPC --> SNAP1["Daemon đọc lại từ SQLite → Atomic Swap RAM Snapshot → Bắn SSE tới Web UI"]
    CHK -- "Không (Offline mode)" --> DONE["Kết thúc sạch (Daemon nạp Snapshot khi khởi động sau)"]
```

1. **Single Writer Path & Read-Only Reload Signal (`AB-08`):**
   - CLI **không bao giờ** forward lệnh ghi (`mutation`) qua loopback API của Daemon. Mọi lệnh ghi từ CLI đều kiểm tra quyền theo `InvocationContext` và ghi trực tiếp vào SQLite WAL trong transaction `BEGIN IMMEDIATE`.
   - Khi khởi động, `nhctl serve` ghi file trạng thái runtime cục bộ (`~/.nh-router/daemon.json` với ACL chặt — trên Windows chỉ SID user sở hữu tiến trình được phép đọc): chứa `pid`, `process_start_time` (chống PID reuse), `db_path_realpath`, `host`, `port`, và `daemon_control_token` ngẫu nhiên (rotate mỗi lần Daemon khởi động, TTL = tuổi tiến trình daemon).
   - Sau khi CLI commit SQLite thành công, nếu phát hiện `daemon.json` khớp cả `db_path_realpath` và `process_start_time` của PID đang sống, CLI chỉ gọi tín hiệu **read-only** `POST /api/internal/reload-snapshot` (chỉ đọc DB để dựng lại `RoutingSnapshot` mới hơn trong RAM + phát SSE `route_state_committed` / `catalog_updated` tới Web UI). Endpoint internal này **từ chối mọi mutation**.
2. **Khi Daemon đang tắt (Offline / CI-CD / Setup trước khi chạy server):**
   - Nếu không có `daemon.json` hoặc PID/start_time không khớp (stale lockfile), CLI dọn stale lock và kết thúc sạch sau khi commit SQLite. Khi `nhctl serve` bật lên sau đó, startup tự nạp snapshot mới nhất từ SQLite.
3. **Định danh Principal trên CLI (`--principal` & `--actor`):**
   - Mặc định đọc từ biến môi trường `NH_CLI_DEFAULT_PRINCIPAL` (mặc định cục bộ `ui_admin`, có thể đặt `external_agent` trong môi trường chạy Agent tự động). Có thể truyền `--principal external_agent --actor agent:claude-code` để áp đúng hàng rào quyền hạn `BR-01`.

### 4.4. Chế Độ 1-Shot Batch (`nhctl draft apply`) & Tự Xuất Schema (`nhctl schema`)
- Để Agent tối ưu số lượt gọi shell (1 lượt thay vì 8 lượt), `nhctl draft apply -f plan.json --json` (hoặc `--ops-json '[...]'`) nhận danh sách các thao tác theo thứ tự:
  1. Tự đọc `current_version` → gọi `create_draft`.
  2. Chạy lần lượt từng op trong `ops`.
  3. Tự chạy `validate` + `simulate` (với danh sách profile kèm theo) + `diff`.
  4. Nếu không có cờ `--commit` (hoặc `--dry-run`): giữ nguyên draft mở, trả về kết quả diff/simulate + lệnh `nhctl draft commit ...` trong `next_suggested_commands`.
  5. Nếu có cờ `--commit` và không có `errors` validation (và không vướng cờ chặn phá hủy trừ khi truyền `--confirm-destructive`): thực hiện `commit` luôn trong cùng 1 lệnh gọi.

---

## 5. Checklist & Điểm Nóng Cho AI Agent Reviewer Tìm Bug Trong Bộ Rule Này

AI Agent reviewer độc lập được đề nghị kiểm tra kỹ **6 điểm nóng thiết kế** sau đây trước khi chấp nhận bộ Rule để triển khai:

1. **Ranh giới Transaction khi tách nhỏ `db_atoms` & `draft_atoms` (Rule `A3`):**
   - *Rủi ro:* Một dev/agent quên luật `repo_*` không được gọi `conn.commit()`, dẫn đến atom A commit xong nhưng atom B bị exception — để lại dữ liệu nửa vời (vd tạo `template` nhưng chưa kịp ghi `template_legs`).
   - *Cần rà soát:* Trong `tests/test_atomic_architecture.py`, có nên quét AST toàn bộ file `app/db/db_atoms/repo_*.py` để **cấm tuyệt đối** lời gọi `.commit()` hoặc `.rollback()` bên trong các file `repo_*` không?
2. **An toàn thu hồi tài nguyên B95 (`release_attempt`) khi tách `stream_executor.py` (629 dòng) thành 4 Micro-Atoms:**
   - *Rủi ro:* `smart-ai-router` từng gặp lỗi rò 114 socket `CLOSE-WAIT` (B94) và bỏ rơi `send_task` khi `GeneratorExit` xảy ra giữa lúc chờ TTFT (B95). Nếu chia `stream_executor.py` không khéo sao cho `send_task` hoặc `resp` nằm trong generator con mà generator ngoài cùng bị đóng trước khi `async for` chạy xong, lỗi rò socket B95 có thể tái phát.
   - *Cần rà soát:* Đặc tả rõ trong `up_stream_runner.py` rằng toàn bộ vòng đời `send_task` + `resp` + `stream_slot()` và khối `try ... finally: release_attempt(send_task, resp)` + `asyncio.shield(flush_request_log_once)` **phải nằm trực tiếp ở thân generator ngoài cùng trong `up_stream_runner.py`**; các file `up_stream_sse_reader.py` và `up_stream_usage_extractor.py` chỉ là các hàm thuần xử lý buffer/chunk đồng bộ (non-generator, không sở hữu socket).
3. **Race Condition giữa CLI `nhctl` (Chế độ Dual-Mode) và Web UI đang chạy:**
   - *Rủi ro:* Giả sử Daemon `nhctl serve` đang chạy ở PID 1234 trên port `8000`, nhưng một agent lại truyền đường dẫn `--db custom.db` khác với DB mà Daemon đang phục vụ, khiến CLI gửi lệnh reload nhầm vào Daemon khác DB.
   - *Cần rà soát:* File trạng thái daemon (`daemon.json`) phải ghi kèm `db_path_realpath`; CLI chỉ giao tiếp với Daemon khi `os.path.realpath(cli_db_path) == daemon.db_path_realpath`, nếu khác DB thì chạy Offline mode trên DB đó.
4. **Cân bằng giữa Trần 250 dòng (`A1`) và Tính liền mạch của State Machine:**
   - *Rủi ro:* Nếu ép máy trạng thái chạy kịch bản lỗi (`execute_error_script_step.py`) hoặc một hàm validate phức tạp cắt vụn quá mức chỉ để dưới 250 dòng, logic nhảy bước có thể bị chia cắt khó đọc hơn.
   - *Cần rà soát:* Nếu 1 thuật toán thuần túy có nguy cơ chạm ~230 dòng, tách các phần cấu hình/preset/validation/helper định dạng ra file riêng (đã tách thành 5 file trong `error_atoms/`), giữ trọn vẹn vòng lặp state machine tại 1 file duy nhất ≤ 250 dòng.
5. **Kiểm soát Principal mặc định trên CLI `nhctl` (`ui_admin` vs `external_agent`):**
   - *Rủi ro:* Nếu AI Agent bên ngoài chạy shell trên máy chủ mà mặc định CLI là `ui_admin`, agent đó có thể gọi `nhctl key reveal` hoặc `nhctl version undo` vượt quá phạm vi cấu hình thông thường.
   - *Cần rà soát:* Xem xét có nên bắt buộc lệnh `nhctl key reveal` đòi thêm `--i-understand-audit-log` (chỉ xác nhận tường minh như UI `confirmed=true` và ghi `key_reveal_logs`), đồng thời cho phép cấu hình biến môi trường `NH_CLI_DEFAULT_PRINCIPAL=external_agent` trong môi trường chạy Agent tự động.
6. **Circular Imports trong đồ thị 76 Micro-Atoms:**
   - *Rủi ro:* File `cli_atoms` gọi `core/control_plane.py`, `draft_atoms` gọi `gate_atoms` & `error_atoms`, cả hai lại cần các dataclass kiểu dữ liệu chung.
   - *Cần rà soát:* Nhóm toàn bộ schema/dataclass nền tảng dùng chung vào đúng 2 file lá cấp thấp của từng miền (`classify_atoms/classify_request_type.py` và `draft_atoms/tool_schema_and_aliases.py`), hoặc bổ sung test kiểm tra import từng module atom độc lập không gặp `ImportError`.

---

## 6. Mã Nguồn Mẫu Cho Bài Test Guard Tự Động (`tests/test_atomic_architecture.py`)

Khi bắt đầu Pha 1 khởi tạo `d:\Code\nh-router\app\`, bài test sau sẽ được kích hoạt trong `tests/` để tự động chặn mọi vi phạm Rules `A1`–`A8`:

```python
"""Guard kiểm chứng tự động 8 quy tắc Micro-Atom & CLI Agent-First (A1-A8)."""
import ast
import re
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
SKILL_MD = ROOT / "skills" / "routing-studio-agent" / "SKILL.md"

MAX_ATOM_LINES = 250
MAX_API_LINES = 120

FORBIDDEN_FILENAMES = {
    "utils.py", "helpers.py", "common.py", "misc.py",
    "base.py", "service.py", "manager.py", "handlers.py",
    "models.py", "schemas.py", "tools.py", "core.py",
}

FACADE_FILES = {
    APP_DIR / "config.py": 100,
    APP_DIR / "main.py": 100,
    APP_DIR / "cli" / "__main__.py": 60,
    APP_DIR / "cli" / "main.py": 100,
    APP_DIR / "db" / "storage.py": 100,
    APP_DIR / "core" / "control_plane.py": 100,
    APP_DIR / "core" / "routing_engine.py": 100,
    APP_DIR / "adapters" / "normalizer.py": 70,
    APP_DIR / "adapters" / "upstream.py": 100,
}

# Rule A5: Danh sách tầng cấm import ngược
FORBIDDEN_IMPORTS = {
    "db_atoms": ("app.core", "app.adapters", "app.cli", "app.api"),
    "adapters": ("app.cli", "app.api"),
    "core": ("app.cli", "app.api"),
}


def test_micro_atom_limits_headers_dag_and_tx() -> None:
    if not APP_DIR.exists():
        pytest.skip("app/ chưa được khởi tạo (đang ở giai đoạn đặc tả)")

    declared_cli_tools: set[str] = set()
    for py_file in APP_DIR.rglob("*.py"):
        if py_file.name == "__init__.py":
            continue
        rel = py_file.relative_to(APP_DIR)
        assert len(rel.parts) <= 3, f"Vượt quá độ sâu 2 cấp dưới app/ (Rule A5): {rel}"
        assert py_file.name not in FORBIDDEN_FILENAMES, f"Tên file bị cấm (Rule A4): {py_file}"

        source = py_file.read_text(encoding="utf-8")
        lines = source.splitlines()

        if py_file in FACADE_FILES:
            limit = FACADE_FILES[py_file]
            assert len(lines) <= limit, f"Facade {py_file} có {len(lines)} dòng (> {limit}, Rule A2)"
        elif py_file.parent.name == "api":
            assert len(lines) <= MAX_API_LINES, f"API Adapter {py_file} có {len(lines)} dòng (> {MAX_API_LINES}, Rule A2)"
        elif py_file.parent.name.endswith("_atoms"):
            assert len(lines) <= MAX_ATOM_LINES, f"Atom {py_file} có {len(lines)} dòng (> {MAX_ATOM_LINES}, Rule A1)"
            head = "\n".join(lines[:4])
            assert "[ATOM]" in head and "CLI:" in head and "Tool:" in head and "Tx:" in head, (
                f"Thiếu header 3 dòng [ATOM]/CLI:/Tool:/Tx: ở {py_file} (Rule A6)"
            )
            # Rule A3: Chỉ atom khai báo `Tx: owner` mới được gọi .commit()/.rollback() hoặc mở transaction
            tx_match = re.search(r"Tx:\s*(owner|participant|none)", head)
            assert tx_match is not None, f"Header Tx: không hợp lệ ở {py_file}"
            tx_role = tx_match.group(1)
            tree = ast.parse(source)
            if tx_role != "owner":
                for node in ast.walk(tree):
                    if isinstance(node, ast.Attribute) and node.attr in ("commit", "rollback"):
                        raise AssertionError(f"Atom {py_file} (Tx: {tx_role}) cấm gọi .{node.attr}() (Rule A3)")
            # Thu thập tool khai báo ở cli_atoms để check parity A7
            if py_file.parent.name == "cli_atoms":
                tool_match = re.search(r"Tool:\s*([^\n|]+)", head)
                if tool_match:
                    for item in tool_match.group(1).split(","):
                        name = item.strip()
                        if name and name != "none":
                            declared_cli_tools.add(name)

        # Rule A5: AST scan kiểm tra DAG một chiều
        layer_key = py_file.parent.name if py_file.parent.name == "db_atoms" else rel.parts[0]
        banned_prefixes = FORBIDDEN_IMPORTS.get(layer_key, ())
        if banned_prefixes:
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods = [node.module]
                else:
                    mods = []
                for mod in mods:
                    assert not mod.startswith(banned_prefixes), (
                        f"Import ngược tầng DAG (Rule A5) ở {py_file}: {mod}"
                    )

    # Rule A7: Đối chiếu parity 2 chiều với SKILL.md §2
    skill_tools = set(re.findall(r"^\|\s*`([a-z_]+)`\s*\|", SKILL_MD.read_text(encoding="utf-8"), re.M))
    missing_cli = sorted(skill_tools - declared_cli_tools)
    assert not missing_cli, f"Tool trong SKILL.md thiếu lệnh CLI trong cli_atoms (Rule A7): {missing_cli}"
```

### Lệnh kiểm thử copy-paste được
```powershell
cd d:\Code\nh-router
python -m pytest -v
```
Lệnh quét nhanh toàn bộ bản đồ Micro-Atom (đã kiểm chứng trên PowerShell 5.1 & pwsh):
```powershell
Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern '^"""\[ATOM\]|CLI:|Tool:|Tx:'
```

---

## 7. Chưa làm / Chưa verify (tính tới `2026-11-20`)

- **Chưa làm:** Chưa tạo thư mục mã nguồn `d:\Code\nh-router\app\`, chưa kích hoạt bài test runtime `tests/test_atomic_architecture.py` (mã nguồn mẫu ở Mục 6 sẽ được đưa vào khi khởi tạo Pha 1), và chưa triển khai CLI `nhctl`.
- **Chưa verify:** Chưa đo benchmark độ trễ Dual-Mode giữa `nhctl` và `nhctl serve` qua loopback cục bộ, và chưa kiểm chứng thực tế việc tách `stream_executor.py` thành 4 micro-atoms với test suite thu hồi socket B94/B95.

---

## 8. Bảng Đối Chiếu Đóng 10 Bug & 10 Cải Tiến (`AB-01`..`AB-10`, `AI-01`..`AI-10`)

| Mã Audit | Cách xử lý đã cập nhật vào `ATOMIC-ARCHITECTURE-RULES.md` (`0.1.1-rules`) |
|---|---|
| `AB-01` / `AI-01` | Thay toàn bộ lệnh `Select-String -Path "app\**\*.py"` bằng `Get-ChildItem app -Recurse -Filter *.py \| Select-String ...` và thêm `nhctl map --json`. |
| `AB-02` / `AI-02` | Sửa chính xác số đếm cây §3.1 thành **76 Micro-Atoms + 9 Thin Facades + 6 HTTP API Adapters**. |
| `AB-03` / `AI-03` | Bổ sung 4 dòng phân rã còn thiếu vào §3.2 (`schema_migration.py`, `failover_policy.py`, `provider_admin_endpoints.py`, `main.py`). |
| `AB-04` / `AI-04` | Đồng bộ danh sách tool 2 chiều giữa `SKILL.md §2`, `BACKEND-PLAN.md` và `cli_atoms` (`rename_template`, `reorder_templates`, `stage_client_changes`, `undo_version`) + kiểm tra parity tự động trong guard §6. |
| `AB-05` / `AI-05` | Chốt 1 nguồn schema duy nhất `tool_schema_and_aliases.py` (`--mode` canonical, thêm `--expected-revision`, `--base-version`, `--draft-revision` cho exit code `5`). |
| `AB-06` / `AI-06` | Mở rộng guard §6 kiểm tra depth ≤ 2 cấp, AST import DAG `A5`, parity `A7` với `SKILL.md`, và `pytest.skip(...)` có lý do thay cho `return` im lặng. |
| `AB-07` / `AI-07` | Bổ sung trường `Tx: owner \| participant \| none` vào header `[ATOM]`; whitelist `maintenance_retention_60d.py` & `snapshot_store.py`; AST kiểm tra dựa trên `Tx:`. |
| `AB-08` / `AI-08` | Sửa Dual-Mode §4.3 thành Single Writer Path (SQLite) + tín hiệu read-only `reload-snapshot`; thêm `process_start_time` + `db_path_realpath` + token TTL theo tiến trình + ACL chặt. |
| `AB-09` / `AI-09` | Sửa mô tả 2 file `norm_*_resp.py` thành 1 chiều duy nhất và bổ sung ma trận hướng dịch 8 tổ hợp tại §3.3. |
| `AB-10` / `AI-10` | Làm sạch bảng exit codes (`4` luôn cho validate fail, thêm `7 INTERNAL_ERROR`, map `argparse` exit `2`) và thêm `schema_version: "1.0"` vào JSON envelope. |
