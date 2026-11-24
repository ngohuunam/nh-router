# LOGGING-IMPLEMENTATION-PLAN — Kế Hoạch Triển Khai Hệ Thống Ghi Log Khoa Học (`nh-router`)

> **Version:** `v0.4.0` (`nh-router v0.3.0-greenfield` + `protocol-bridge v1.0.0`)
> **Status:** `IMPLEMENTED` (Hoàn tất triển khai `P0–P5`: `99/99` Micro-Atoms `APPROVED`, `Rule B1–B10` PASS)
> **Date:** `2026-11-24`
> **Companion Specification (100% Authoritative):** `d:\Code\nh-router\docs\backend\LOGGING-SPEC.md`
> **Target Scope:** Chỉ sửa mã nguồn và test trong `d:\Code\nh-router` (KHÔNG sửa `D:\Code\protocol-bridge`, KHÔNG sửa `d:\Code\nh-router\ui\` theo `Rule B10`).
> **Architecture Guards:** `d:\Code\nh-router\AGENTS.md`, `d:\Code\nh-router\docs\backend\ATOM-DEV-GUIDE.md`, `d:\Code\nh-router\tests\atoms\test_arch_guard.py` (`B1–B10`).

---

## Mục Lục Nhanh (Dành cho AI Agent)
1. [§1. Lộ trình Triển khai Theo Pha (`P0–P5`) & Lệnh Kiểm Chứng Copy-Paste](#1-lộ-trình-triển-khai-theo-pha-p0p5--lệnh-kiểm-chứng-copy-paste)
2. [§2. Phân rã Micro-Atom `B1–B10` (`L0–L4b`, `app/config.py`, `app/cli/tray.py`, `app/main.py`)](#2-phân-rã-micro-atom-b1b10-l0l4b-appconfigpy-appclitraypy-appmainpy)
3. [§3. Kế hoạch Cập nhật Schema Guard, TDD Tests & Lệnh Chạy (`tests/atoms/`, `tests/integration/`)](#3-kế-hoạch-cập-nhật-schema-guard-tdd-tests--lệnh-chạy-testsatoms-testsintegration)
4. [§4. Đề xuất Cải tiến Tùy chọn cho `D:\Code\protocol-bridge` (Không sửa trong đợt này)](#4-đề-xuất-cải-tiến-tùy-chọn-cho-dcodeprotocol-bridge-không-sửa-trong-đợt-này)
5. [§5. Điều kiện Dừng, Bẫy Kỹ thuật & Dấu hiệu Hỏng](#5-điều-kiện-dừng-bẫy-kỹ-thuật--dấu-hiệu-hỏng)
6. [§6. Mục "Chưa làm / Chưa verify" (Planning-Only Baseline `2026-11-24`)](#6-mục-chưa-làm--chưa-verify-planning-only-baseline-2026-11-24)

---

## 1. Lộ trình Triển khai Theo Pha (`P0–P5`) & Lệnh Kiểm Chứng Copy-Paste

Tuân thủ quy trình TDD 5 bước của từng atom (`SPECIFIED` → `TEST_RED` → `IMPLEMENTED` → `TEST_GREEN` → `APPROVED`) và DAG 1 chiều 6 lớp (`L0_foundation` ← `L1_persistence` ← `L2_domain` ← `L3_protocol_bridge` / `L4a_cli` ← `L4b_http` ← `app/main.py`):

| Pha | Tên Pha & Mục tiêu | Atoms Mới | Atoms / Modules Sửa Đổi | Điều kiện Hoàn tất Gate |
|---|---|---|---|---|
| **P0** | **Foundation Correlation, Redaction & Config** (`L0` + `app/config.py`) | `L0_foundation/log_correlation` | `d:\Code\nh-router\app\config.py`, `L0_foundation/crypto_aead` | `test_L0_log_correlation.py`, `test_L0_crypto_aead.py` (`?apikey=`/`?auth=`/short Bearer/`_DICT_KEYS`) + `test_arch_guard.py` (`B1–B6`, `B8–B10`) PASS; cô lập `ContextVar` & `_ACTIVE_SECRETS` giữa >= 10 `asyncio` tasks song song. |
| **P1** | **SQLite Schema, Migrations, Repos & Non-Blocking Writer** (`L1`) | `L1_persistence/schema_logging_ddl`, `L1_persistence/repo_logs_diagnostics`, `L1_persistence/sqlite_log_writer` | `sqlite_tx`, `schema_statements`, `schema_ddl`, `repo_logs_write`, `repo_logs_query`, `repo_logs_tags_wallet`, `repo_logs_metrics` | `schema_statements` đạt `19` `EXPECTED_TABLES`, `23` post-init `EXPECTED_INDEXES` (`14 + 9`), `41` `DDL_STATEMENTS` (`19` tables + `22` non-migrated indexes), `20` `_GREENFIELD_COLUMN_MIGRATIONS`; `idx_logs_trace` chạy trong `migrate_schema()` **strictly AFTER** `ALTER TABLE request_logs ADD COLUMN trace_id` + `UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''` trong `0001_logging_v040`; `AsyncSqliteLogWriter` (`WeakKeyDictionary` + post-commit SSE + `wal_checkpoint` ngoài `transaction()`) PASS. |
| **P2** | **Domain Decision Visibility** (`L2`) | *(không thêm atom mới)* | `routing_candidate_picker`, `billing_pricing_resolver`, `error_script_engine` | `RouteSelection.reason` không còn rỗng khi chọn leg thành công; `RequestCostSummary.to_log_fields()` giữ `billing_certainty`; `cap_reached` truyền ra `AttemptTrace`. |
| **P3** | **Protocol-Bridge Event Pipeline, Stream & Zero-Content** (`L3`) | `L3_protocol_bridge/log_event_pipeline` | `bridge_diagnostics` (1-way `-> log_event_pipeline`), `inbound_session_freeze`, `outbound_translator`, `upstream_exec_types`, `upstream_attempt_io`, `upstream_http_probe`, `upstream_http_executor`, `upstream_stream_outcome`, `stream_live_sse`, `stream_sse_consumer`, `stream_and_response_bridge`, `stream_log_flusher` | Sửa dứt điểm `G01–G09`: `user_prompt=""`, `to_attempt_dict()` giữ 8 field mới qua `serialize_attempt_for_db`, `sidecar_ttl_expired`/`sidecar_lru_evicted` thường tách khỏi per-request collector (`G04`/`G05`), `_PrimedStreamIter` re-bind `bind_log_context` cho chunk `2..N`, `RC11` re-bind `attempt_no = len(attempts) + 1`, `NH_CLIENT_DISCONNECTED` (`499`, `final_error`) vs `NH_STREAM_INCOMPLETE` (`ERROR`), `tr.terminal_error` + `ProtocolBridgeError.args[0]` redact, non-blocking flush (`G06`), 5 canary invariants PASS. |
| **P4A** | **Agent-First CLI & Windows Tray Logging** (`L4a_cli` + `app/cli/tray.py`) | `L4a_cli/cli_logs_diagnostics` | `cli_runtime_core`, `cli_logs_ask`, `cli_system_commands`, `cli_tray_daemon`, `cli_tray_platform`, `app/cli/tray.py` *(giữ `cli_tray_app` 249L UNMODIFIED)* | `nhctl logs trace <req_or_trace> [--compact|--full]`, `diagnostics`, `system --json`, `logs turns` không `TypeError`, `open_cli_ro_db()` (`?mode=ro`), `nhctl doctor --json` PASS; `SKILL.md` giữ nguyên 22 rows (`test_b7_skill_tool_cli_parity` PASS); Tray `nh-router-tray.log` + `excepthook` qua `app/cli/tray.py` -> `cli_tray_platform` PASS. |
| **P4B** | **Additive Read-Only HTTP & Pre-Bridge Audit** (`L4b_http`) | `L4b_http/http_logs_diagnostics` | `http_proxy`, `http_control_support`, `http_routing`, `http_routing_drafts`, `http_agent_gateway`, `http_catalog`, `http_catalog_legs`, `http_catalog_keys`, `http_clients` | `GET /api/logs/requests/{id}/diagnostics` (có fallback `diagnostic_events`), `GET /api/logs/diagnostics`, `GET /api/logs/system` PASS; pre-bridge `400/401/403/413/500/503` & toàn bộ 7 control-plane mutation routers ghi `NH_CTRL_MUTATION` vào SQLite; `L4b_http` không import `sqlite3`, mỗi `atom.py <= 120L`; `ui/` untouched (`Rule B10`). |
| **P5** | **Lifespan Integration, Retention & Full Conformance Verification** (`app/main.py` + `tests/integration/`) | *(không thêm atom mới)* | `d:\Code\nh-router\app\main.py`, `tests/integration/*` | `NH_SYS_STARTUP`, `NH_SYS_CAPABILITY_AUDIT`, `NH_SYS_SIDECAR_SUMMARY`, `NH_SYS_RETENTION_PURGE` + `PRAGMA wal_checkpoint(TRUNCATE)` ngoài `transaction()`, `NH_SYS_SHUTDOWN` (`flush_and_close`) PASS; full suite (`628+` tests + tests mới) PASS 100%. |

### Lệnh Kiểm Chứng Copy-Paste Cho Từng Pha (`PowerShell`, `cwd = d:\Code\nh-router`)

```powershell
# Pha P0 — Foundation Correlation, Crypto Redaction & Architecture Guards
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_log_correlation.py tests/atoms/test_L0_crypto_aead.py tests/atoms/test_arch_guard.py

# Pha P1 — SQLite 19-Table Schema, Migrations, Repos & AsyncSqliteLogWriter
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_logging_ddl.py tests/atoms/test_L1_schema_statements.py tests/atoms/test_L1_schema_ddl.py tests/atoms/test_L1_sqlite_tx.py tests/atoms/test_L1_repo_logs_diagnostics.py tests/atoms/test_L1_sqlite_log_writer.py tests/atoms/test_L1_repo_logs_write.py tests/atoms/test_L1_repo_logs_query.py tests/atoms/test_L1_repo_logs_tags_wallet.py tests/atoms/test_L1_repo_logs_metrics.py tests/atoms/test_arch_guard.py

# Pha P2 — Domain Decision Visibility
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_routing_candidate_picker.py tests/atoms/test_L2_billing_pricing_resolver.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_arch_guard.py

# Pha P3 — Protocol-Bridge Event Pipeline, Streaming, RC11 & Zero-Content
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_log_event_pipeline.py tests/atoms/test_L3_bridge_diagnostics.py tests/atoms/test_L3_inbound_session_freeze.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_upstream_exec_types.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_upstream_http_probe.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_sse_consumer.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_stream_log_flusher.py tests/atoms/test_arch_guard.py

# Pha P4A — Agent-First CLI, Read-Only DB & Windows Tray Logging
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L4a_cli_runtime_core.py tests/atoms/test_L4a_cli_logs_diagnostics.py tests/atoms/test_L4a_cli_logs_ask.py tests/atoms/test_L4a_cli_system_commands.py tests/atoms/test_L4a_cli_tray_daemon.py tests/atoms/test_L4a_cli_tray_platform.py tests/atoms/test_L4a_cli_tray_app.py tests/atoms/test_arch_guard.py
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli doctor --json
C:\Python314\python.exe -m app.cli logs diagnostics --min-severity WARNING --since 1h --limit 20 --json
C:\Python314\python.exe -m app.cli logs system --min-severity WARNING --since 24h --limit 20 --json
C:\Python314\python.exe -m app.cli logs trace req-abc123 --json

# Pha P4B — Additive Read-Only HTTP & Pre-Bridge Audit
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_logs_diagnostics.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_control_support.py tests/atoms/test_L4b_http_routing.py tests/atoms/test_L4b_http_routing_drafts.py tests/atoms/test_L4b_http_agent_gateway.py tests/atoms/test_L4b_http_catalog.py tests/atoms/test_L4b_http_catalog_legs.py tests/atoms/test_L4b_http_catalog_keys.py tests/atoms/test_L4b_http_clients.py tests/atoms/test_arch_guard.py

# Pha P5 — Lifespan, Concurrency, Migration, Retention & Full Conformance
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/integration/test_logging_concurrency_e2e.py tests/integration/test_logging_migration_and_retention.py tests/integration/test_L3_conformance_harness.py tests/integration/test_app_main.py tests/test_design_spec.py tests/atoms/test_arch_guard.py
```

---

## 2. Phân rã Micro-Atom `B1–B10` (`L0–L4b`, `app/config.py`, `app/cli/tray.py`, `app/main.py`)

Mọi thư mục atom đều tuân thủ cấu trúc 3 file (`ATOM.md`, `__init__.py` chỉ chứa import + `__all__`, `atom.py` có header `[ATOM]` 4 dòng), trần `<= 250` dòng (`L0–L3`, `L4a_cli`) hoặc `<= 120` dòng (`L4b_http`), tối đa `140` cột/dòng (từ dòng 5 trở đi), cấm `;`, IIFE lambda, single-line suite (`Rule B1–B5`), và cấm gán thuộc tính kiểu `UPPER.attr = ...` (`Rule B8`).

### 2.1. `app/config.py` & Tầng `L0_foundation`

#### A. `d:\Code\nh-router\app\config.py` (Hiện `128L` → Dự kiến `~148L`)
- **Mục tiêu:** Thêm 5 tham số cấu hình chuẩn hóa cho logging, queue, file rotation và retention (không vi phạm `B4`: `app/config.py` chỉ import stdlib/`app.config`).
- **Trường mới trong `Settings`:**
  - `max_db_mb: int = 512` (env `NH_ROUTER_MAX_DB_MB`, `>= 32`)
  - `diag_debug_retention_days: int = 7` (env `NH_DIAG_DEBUG_RETENTION_DAYS`, `>= 1`)
  - `log_queue_maxsize: int = 2048` (env `NH_LOG_QUEUE_MAXSIZE`, `>= 128`)
  - `log_file_max_bytes: int = 10 * 1024 * 1024` (env `NH_LOG_FILE_MAX_BYTES`, `>= 1024 * 1024`)
  - `log_file_backups: int = 5` (env `NH_LOG_FILE_BACKUPS`, `>= 1`)

#### B. `[MỚI]` `d:\Code\nh-router\app\atoms\L0_foundation\log_correlation\` (Ngân sách: `~160L <= 250L`)
- **Header `[ATOM]` 4 dòng dự kiến (`atom.py`):**
  ```python
  """[ATOM] L0_foundation/log_correlation — ContextVar correlation context and bounded per-request event collector
  Layer: L0_foundation
  CLI: none | Tool: none
  Tx: none | Inputs: correlation ids and event payloads -> Outputs: immutable contexts and buffered events
  """
  ```
- **Chữ ký & Hằng số xuất khẩu (`__all__`):**
  - Hằng số khớp `LOGGING-SPEC.md §5.3`: `MAX_EVENTS_PER_REQUEST = 64`, `ERROR_RESERVE_SLOTS = 4`, `MAX_WIRE_SHAPE_BYTES = 4096`, `MAX_ERROR_MSG_CHARS = 1024`, `MAX_EVENT_DETAIL_BYTES = 4096`.
  - `utc_iso_ms(ts: float | None = None) -> str` (định dạng `%Y-%m-%dT%H:%M:%S.<ms>Z` khớp `LOGGING-SPEC.md §6.2`).
  - `LogCorrelationContext` (`@dataclass(frozen=True, slots=True)`): `request_id`, `trace_id`, `attempt_no: int | None = None`, `attempt_uid: str = ""`, `leg_id: str = ""`, `provider_id: str = ""`, `session_id: str = ""`, `turn_id: str = ""`, `client_id: str = ""`, `stage: str = "http"`; phương thức `with_attempt(...)` và `with_fields(...)`.
  - `RequestEventCollector` (`slots=True`): `events: list[dict[str, Any]]`, `seen_dedupe: set[tuple[str, str, str, int | None]]`, `max_events: int = 64`, `dropped_events: int = 0`, `_lock: threading.Lock` (bắt buộc giữ `with self._lock:` trong mọi thao tác `append(...)`, `snapshot()`, `drain_with_cap_summary()`, để an toàn đa luồng khi `BridgeRecordCaptureHandler.emit()` chạy từ `asyncio.to_thread`), `append(event, *, dedupe_key=None) -> bool` (giữ `4` slot cuối dự phòng cho `severity == "ERROR"`), `drain_with_cap_summary() -> list[dict[str, Any]]` (tự phát 1 event `NH_EVENT_CAP_REACHED` khi `dropped_events > 0`).
  - Ephemeral secret context (tuyệt đối không serialize): `_ACTIVE_SECRETS: ContextVar[tuple[str, ...]] = ContextVar("nh_active_secrets", default=())`, hàm `get_active_secrets() -> tuple[str, ...]`.
  - `bind_log_context(ctx: LogCorrelationContext | None = None, *, collector: RequestEventCollector | None = None, active_secrets: tuple[str, ...] | None = None, **overrides: Any) -> Iterator[LogCorrelationContext]` (`@contextmanager`, merge deduplicated vào `_ACTIVE_SECRETS`, luôn `.reset(token)` cho mọi `ContextVar` trong `finally:`), `get_log_context() -> LogCorrelationContext | None`, `get_event_collector() -> RequestEventCollector | None`, `record_context_event(event: Mapping[str, Any], *, dedupe_key: tuple[str, str, str, int | None] | None = None) -> bool`, `sanitize_trace_id(raw: str | None, *, fallback_request_id: str = "") -> str`.

#### C. `[SỬA]` `d:\Code\nh-router\app\atoms\L0_foundation\crypto_aead\` (Hiện `236L` → Dự kiến `~246L <= 250L`)
- **Siết chặt regex & key dictionary theo `LOGGING-SPEC.md §5.2`:**
  - `_RE_QUERY_SECRET`: đổi `api[-_]key` thành `api[-_]?key` và bổ sung `auth` (bắt được `?apikey=...` và `?auth=...`).
  - `_RE_BEARER_SECRET`: cho phép redact token ngắn/thuần chữ thường đứng sau scheme xác thực rõ ràng (`Bearer|Basic|ApiKey|Token|OAuth`) mà không bỏ sót `"Bearer mysecretkey"` do ngưỡng `_RE_CRED_CHAR`.
  - `_DICT_KEYS`: bổ sung `token_value`, `api_secret`, `private_key`, `credential`.

---

### 2.2. Tầng `L1_persistence` (Schema, Repos `Tx: participant`, Writer `Tx: owner`)

> **Kiểm soát ngân sách dòng (`Rule B1`) & Biên Transaction (`Rule B6`):**
> `schema_statements/atom.py` hiện `212/250L`, `repo_logs_write` `225/250L`, `repo_logs_query` `237/250L`, `repo_logs_tags_wallet` `201/250L`. Do đó **bắt buộc** tách DDL mới sang `L1_persistence/schema_logging_ddl`, tách CRUD/query bảng mới & lookup `request_attempt_id` sang `L1_persistence/repo_logs_diagnostics`, và tách background batch writer sang `L1_persistence/sqlite_log_writer` (`Tx: owner`, tên không bắt đầu bằng `repo_`).

| Atom Folder (`app/atoms/L1_persistence/...`) | Hiện tại → Dự kiến | `Tx:` | Trách nhiệm & Chữ ký chính |
|---|---|---|---|
| **`schema_logging_ddl/`** `[MỚI]` | `0L → ~132L` | `none` | Lưu `LOGGING_TABLES` (`3`: `schema_migrations`, `diagnostic_events`, `system_events`), `LOGGING_INDEXES` (`8` non-migrated indexes: `6` trên `diagnostic_events` gồm `idx_diag_attempt_fk` + `2` trên `system_events`), `LOGGING_DDL_STATEMENTS` (`11` = `3` bảng + `8` index), `LOGGING_POST_MIGRATION_INDEXES` (`(("idx_logs_trace", "CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)"),)`), `LOGGING_COLUMN_MIGRATIONS` (`14` entries: `6` cột `request_logs` + `8` cột `request_attempts`), `LOGGING_MIGRATION_VERSION = "0001_logging_v040"`. |
| **`schema_statements/`** `[SỬA]` | `212L → ~224L` | `none` | Import từ `schema_logging_ddl` để mở rộng `EXPECTED_TABLES` (`16 -> 19`), `EXPECTED_INDEXES` (`14 -> 23`, gồm `14 + 8 + idx_logs_trace`), `DDL_STATEMENTS` (`30 -> 41`, gồm `19` bảng + `22` non-migrated indexes, **không** đưa `idx_logs_trace` vào `DDL_STATEMENTS`), `_GREENFIELD_COLUMN_MIGRATIONS` (`6 -> 20`). Cập nhật docstring `19-table`. *(Cấm import ngược từ `schema_logging_ddl` để không tạo cycle `B4`.)* |
| **`schema_ddl/`** `[SỬA]` | `112L → ~144L` | `participant` | Trong `migrate_schema(conn)`, sau khi chạy `_GREENFIELD_COLUMN_MIGRATIONS` (`20` entries) idempotent qua `PRAGMA table_info`, thực thi `LOGGING_POST_MIGRATION_INDEXES` (`CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)` **strictly AFTER** `ALTER TABLE request_logs ADD COLUMN trace_id`), chạy `UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''` để scrub prompt lịch sử trên DB cũ, và ghi nhận `("0001_logging_v040", "logging_v040_schema", utc_iso)` vào `schema_migrations` (`INSERT OR IGNORE`). |
| **`sqlite_tx/`** `[SỬA]` | `218L → ~221L` | `owner` | Thêm `PRAGMA temp_store = MEMORY` vào `open_connection(..., readonly=False)` (`LOGGING-SPEC.md §6.1`). |
| **`repo_logs_diagnostics/`** `[MỚI]` | `0L → ~240L` | `participant` | **Không `.commit()`/`.rollback()`!** Chứa: `fetch_attempt_id_map(conn, request_log_id: int) -> dict[int, int]` (giảm tải cho `repo_logs_write`), `insert_diagnostic_events(conn, events, *, request_log_id=None, attempt_id_map=None) -> int`, `insert_system_events(conn, events) -> int`, `query_diagnostic_events(conn, *, page=1, page_size=50, severity="", min_severity="", category="", event_code="", source="", request_id="", trace_id="", leg_id="", since_ts="", until_ts="") -> dict`, `query_system_events(conn, *, page=1, page_size=50, severity="", min_severity="", category="", event_code="", component="", since_ts="", until_ts="") -> dict`, `get_request_diagnostics_bundle(conn, id_or_trace: str, *, min_severity="", limit=200) -> dict` (hỗ trợ cả `request_id` lẫn `trace_id`, fallback đọc `diagnostic_events` khi thiếu `request_logs`), `purge_diagnostic_and_system_logs(...) -> dict`, `get_db_file_sizes(db_path: Path) -> tuple[int, int]`, `get_logging_doctor_stats(conn, db_path: Path) -> dict`. |
| **`repo_logs_write/`** `[SỬA]` | `225L → ~240L` *(<= 242L)* | `participant` | Mở rộng `INSERT INTO request_logs` thêm `6` cột (`trace_id`, `session_source`, `turn_source`, `billing_certainty`, `warning_count`, `drift_count`, ép `user_prompt=""`) và `INSERT INTO request_attempts` thêm `8` cột (`attempt_uid`, `dst_proto`, `error_code`, `error_wire_shape_json`, `warnings_count`, `cap_reached`, `matched_window_id`, `recovered`). Đổi `record_request_log` trả `int` (`request_log_id`) giữ tương thích ngược; **không** nhồi thêm truy vấn map `request_attempt_id` hay insert `diagnostic_events` vào `repo_logs_write` (gọi `repo_logs_diagnostics.fetch_attempt_id_map` / `insert_diagnostic_events` từ `sqlite_log_writer` để giữ `repo_logs_write <= 242L`). |
| **`repo_logs_query/`** `[SỬA]` | `237L → ~246L` | `participant` | Truyền compact filter mapping/spec (`filters: Mapping[str, Any] | None = None` hoặc dataclass spec tương thích backward kwargs) vào `_build_where` để hỗ trợ `error_class`, `trace_id`, `since_ts`, `warning_code` (subquery `EXISTS (SELECT 1 FROM diagnostic_events d WHERE d.request_log_id = r.id AND d.event_code = ?)` giữ nguyên `SELECT r.*` & `export_logs`), **và cập nhật đồng bộ bộ lọc nhận vào của `query_turn_logs()`** để `nhctl logs turns` (dùng chung `_filters(ns)` của `cli_logs_ask`) không gặp `TypeError`. |
| **`repo_logs_tags_wallet/`** `[SỬA]` | `201L → ~230L` | `participant` | Thêm `run_wal_checkpoint(conn, mode="TRUNCATE") -> tuple[int, int, int]` (`PRAGMA wal_checkpoint(TRUNCATE)`) để gọi trên kết nối autocommit **ngoài** `transaction()`, và hỗ trợ xóa thêm lô `request_logs` cũ nhất khi `db_bytes + wal_bytes > max_db_mb * 1024 * 1024`. |
| **`repo_logs_metrics/`** `[SỬA]` | `hiện tại → +4L` | `participant` | Loại trừ `final_error_class = 'client_disconnected'` khỏi KPI `errors_24h` / tỷ lệ lỗi router (`LOGGING-SPEC.md §3.3, §4.1.3`). |
| **`sqlite_log_writer/`** `[MỚI]` | `0L → ~205L` | **`owner`** | `AsyncSqliteLogWriter(db_path, *, maxsize=2048, batch_size=64, flush_interval_ms=200, known_secrets=())`: `start()`, `enqueue_request_bundle(...) -> bool`, `enqueue_diagnostic_event(...) -> bool`, `enqueue_system_event(...) -> bool`, `flush_and_close(timeout_s=5.0)`. Worker nền gọi `await asyncio.to_thread(_flush_batch_sync, ...)` mở **1** `with transaction(db_path) as conn:` cho cả lô, gọi `repo_logs_diagnostics.fetch_attempt_id_map` + `insert_diagnostic_events` + `insert_system_events`, và **chỉ phát SSE `on_request_logged` strictly post-commit** (kèm `log_pk` thật). Backpressure `> 85%` (chỉ rớt `DEBUG`/`INFO` rời trước), fallback `nh-router.log` nếu SQLite lỗi (không ném lỗi ra caller). Đăng ký qua `app.state.log_writer` + `WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncSqliteLogWriter]` (`register_loop_writer`, `get_active_log_writer()` — **KHÔNG dùng `ContextVar`**!). Bổ sung `write_system_event_sync(db_path, event)` dùng riêng `with transaction(db_path)` (best-effort cho Tray crash `NH_TRAY_CRASH`). Chạy `wal_checkpoint(TRUNCATE)` ngoài `transaction()`. |

- **Header `[ATOM]` 4 dòng mẫu cho `L1_persistence/repo_logs_diagnostics/atom.py` và `L1_persistence/sqlite_log_writer/atom.py`:**
  ```python
  """[ATOM] L1_persistence/repo_logs_diagnostics — Diagnostic and system event SQLite repository and trace queries
  Layer: L1_persistence
  CLI: none | Tool: none
  Tx: participant | Inputs: sqlite3.Connection and filter params -> Outputs: inserted counts and query dicts
  """
  ```
  ```python
  """[ATOM] L1_persistence/sqlite_log_writer — Bounded async queue and batched background SQLite log writer
  Layer: L1_persistence
  CLI: none | Tool: none
  Tx: owner | Inputs: db_path, log bundles, and events -> Outputs: async enqueue status and flushed batches
  """
  ```

---

### 2.3. Tầng `L2_domain` (`Tx: none`, Pure Decision Visibility)

| Atom Folder (`app/atoms/L2_domain/...`) | Hiện tại → Dự kiến | Thay đổi chính (`G07`) |
|---|---|---|
| **`routing_candidate_picker/`** `[SỬA]` | `109L → ~118L` | Khi `allowed` không rỗng (`outcome_category == "success"`), thay `reason=""` thành chuỗi giải thích gọn: `f"matched {first.leg_id} window={first.matched_window_id or 'default'} eligible={len(allowed)}/{len(decisions)}"` (vẫn tương thích `routing_selector` & UI `route_reason`). |
| **`billing_pricing_resolver/`** `[SỬA]` | `228L → ~234L` | Bổ sung `"billing_certainty": self.billing_certainty` vào `RequestCostSummary.to_log_fields()`. |
| **`error_script_engine/`** `[SỬA]` | `152L → ~162L` | Đảm bảo `ErrorScriptDecision.cap_reached` và lý do `skipped_stale_generation` (khi `mutations`) được trả về nhất quán để `L3` ghi vào `AttemptTrace` & `NH_ATTEMPT_FAILED`. |

---

### 2.4. Tầng `L3_protocol_bridge` (Pipeline Tích hợp `protocol-bridge`, Streaming & Flusher)

> **Kiểm soát ngân sách dòng (`Rule B1`) & Phá Cycle DAG (`Rule B4`):**
> `bridge_diagnostics` hiện `243/250L`, `upstream_exec_types` `239/250L`, `stream_and_response_bridge` `237/250L`, `stream_live_sse` `228/250L`, `stream_log_flusher` `225/250L`.
> **Quy tắc import 1 chiều bắt buộc trong `L3`:** `bridge_diagnostics -> log_event_pipeline` (**100% 1 chiều, TUYỆT ĐỐI CẤM `log_event_pipeline` import từ `bridge_diagnostics`** để không tạo cycle nội tầng vi phạm `Rule B4`!). Toàn bộ implementation mới nằm tại `log_event_pipeline`, còn `bridge_diagnostics` chỉ ủy quyền/re-export giữ tương thích ngược dưới `~235L <= 250L`.

#### A. `[MỚI]` `d:\Code\nh-router\app\atoms\L3_protocol_bridge\log_event_pipeline\` (Ngân sách: `~235L <= 250L`, `Tx: none`)
- **Header `[ATOM]` 4 dòng:**
  ```python
  """[ATOM] L3_protocol_bridge/log_event_pipeline — Bridge log capture handler, severity taxonomy, redaction, and routing
  Layer: L3_protocol_bridge
  CLI: none | Tool: none
  Tx: none | Inputs: LogRecord, DiagnosticWarning, or exception -> Outputs: bounded redacted event dicts
  """
  ```
- **Thành phần & Hợp đồng bắt buộc (tự cài đặt độc lập, KHÔNG import `bridge_diagnostics`):**
  1. `classify_pb_warning(code: str, wire_shape: dict[str, Any] | None, *, message: str = "", levelno: int | None = None) -> tuple[str, str]` trả `(severity, category)`:
     - `14` mã `from_canonical_ir` (`mid_conversation_system_dropped`, `assistant_prefill_stripped`, `user_citations_stripped_2026_10_21`, `assistant_document_stripped_2026_10_21`, `tool_choice_downgraded`, `sampling_params_dropped`, `sampling_top_p_dropped`, `thinking_disabled_unsupported`, `effort_clamped`, `dummy_thought_signature_injected`, `chat_tools_with_reasoning_unsupported`, `responses_stream_options_filtered`, `native_tool_stripped`, `unbroken_run_trimmed_prefix`) → `("DEBUG", "request_coercion")`.
     - `sidecar_ttl_expired` → `("DEBUG", "sidecar_lifecycle")` **(Sửa G05)**.
     - `sidecar_lru_evicted` → `("WARNING", "sidecar_lifecycle")` nếu `"exceeds max_total_bytes"` in `message` hoặc `(levelno is not None and levelno >= logging.WARNING)` hoặc `(wire_shape or {}).get("oversized")`, ngược lại `("DEBUG", "sidecar_lifecycle")` **(Sửa G05)**.
     - `sidecar_zip_bomb_rejected`, `corrupt_sidecar_payload`, `invalid_sidecar_record`, `sidecar_entry_too_large`, `sidecar_issuer_mismatch` → `("WARNING", "sidecar_security")`.
     - `sse_*` (`7` mã) + `sse_non_sse_content_type` → `("WARNING", "stream_drift")`.
     - `response_*` (`7` mã) → `("WARNING", "response_drift")` (nâng `ERROR` nếu gắn cờ `fatal=True`).
     - `recovery_unmatched_400` → `("WARNING", "recovery")`; `unknown_capability_key` → `("WARNING", "capability_audit")`.
  2. `redact_nested_secrets(obj: Any, *, known_secrets: Iterable[str] = ()) -> Any`: đệ quy quét **cả dict keys lẫn dict values** (nếu dict key khớp `known_secrets` hoặc `redact_secrets(key, ...) != key`, đổi tên key thành `"[REDACTED_KEY]"`).
  3. `summarize_upstream_error(...)`, `summarize_unexpected_payload(...)`, `truncate_redacted_message(text, *, known_secrets=(), max_chars=MAX_ERROR_MSG_CHARS)`, `truncate_json_field(obj, *, known_secrets=(), max_bytes=MAX_WIRE_SHAPE_BYTES)`, `serialize_attempt_for_db(attempt: Any) -> dict[str, Any]` (xây đủ 8 field DB mới + cắt trần `error_wire_shape_json` để `upstream_exec_types` giữ `< 250L`).
  4. `BridgeJsonFormatter(logging.Formatter)`: xuất JSON giữ `"message"` (qua `redact_secrets(..., known_secrets=get_active_secrets())`), `"request_id"`, `"trace_id"`, `"attempt_no"`, `"leg_id"` (từ `LogRecord` hoặc `get_log_context()`), `"exc_text"` (redacted).
  5. `BridgeRecordCaptureHandler(logging.Handler)`:
     - Gắn lên `"protocol_bridge"` (`LOGGER_NAME`) và `"app"` dưới `_LOG_LOCK`.
     - **Chống double-capture `pb_drift`:** `emit()` bắt buộc kiểm tra và **bỏ qua** nếu `getattr(record, "pb_drift", None) is not None` (`emit_bridge_warnings` đã nạp trực tiếp qua `record_context_event`).
     - **Cách ly Sidecar (`G04`):** Bắt buộc **loại trừ** `sidecar_ttl_expired` và `sidecar_lru_evicted` thường (`severity == "DEBUG"`) khỏi per-request `RequestEventCollector` (chỉ thu thập định kỳ qua `sidecar.drain_warnings()` ở `_retention_loop` → `NH_SYS_SIDECAR_SUMMARY` trong `system_events`); giữ `sidecar_zip_bomb_rejected`, `corrupt_sidecar_payload`, `sidecar_issuer_mismatch`, và `sidecar_lru_evicted` oversized trên request path.
     - Đọc `get_log_context()`, `get_active_secrets()`, chuẩn hóa `dedupe_key = ("protocol_bridge", pb_code, pb_field, attempt_no)`, định tuyến `record_context_event(...)` hoặc `AsyncSqliteLogWriter.enqueue_system_event(...)` (ngoài request khi `WARNING`/`ERROR`).
  6. `collect_attempt_warnings(...)`, `attach_runtime_file_handlers(...)`, `emit_system_event(...)`, `build_http_proxy_context(...)`, `record_http_rejection(...)`.

#### B. Các Atom `L3_protocol_bridge` Hiện Có Cần Sửa Đổi

| Atom Folder (`L3_protocol_bridge/...`) | Hiện tại → Dự kiến | Thay đổi chính & Ràng buộc Dòng |
|---|---|---|
| **`bridge_diagnostics/`** `[SỬA]` | `243L → ~235L` *(giảm dòng)* | Chuyển implementation sang `log_event_pipeline`, `bridge_diagnostics` chỉ **import 1 chiều từ `log_event_pipeline`** và re-export `BridgeJsonFormatter`, `redact_nested_secrets`, `summarize_upstream_error`, `summarize_unexpected_payload`; cập nhật `configure_bridge_observability` / `teardown_bridge_observability` (gắn/tháo `BridgeRecordCaptureHandler`) và `emit_bridge_warnings` (dùng `classify_pb_warning` + `record_context_event`) giữ nguyên public symbols cho unit tests cũ. |
| **`inbound_session_freeze/`** `[SỬA]` | `206L → ~198L` | Xóa trích xuất văn bản chat trong `extract_user_prompt_preview` (trả `""` — sửa **`G01`**). Giữ nguyên `prefix_hash`, `session_source`, `turn_source`. |
| **`outbound_translator/`** `[SỬA]` | `213L → ~225L` | Bọc `translate_request` trong `with bind_log_context(stage="translate_req", leg_id=..., provider_id=...):`, scrub `ProtocolBridgeError.args[0]` qua `sanitize_error_message`, và đưa `tx.warnings` qua `collect_attempt_warnings`. |
| **`upstream_exec_types/`** `[SỬA]` | `239L → ~246L` | Mở rộng `AttemptTrace` thêm `attempt_uid: str = ""`, `cap_reached: bool = False`, `matched_window_id: str = ""`; trong `to_attempt_dict()`, ủy quyền đóng gói/cắt trần 8 field mới cho `serialize_attempt_for_db` của `L3/log_event_pipeline` để giữ `<= 246L`. |
| **`upstream_attempt_io/`** `[SỬA]` | `130L → ~144L` | Khi `response_to_ir` / `translate_response` ném `InvalidProtocolPayloadError`, trích `exc.details.get("wire_shape")` + `redact_nested_secrets` + `truncate_json_field` → `error_wire_shape`, scrub `exc.args[0]` qua `sanitize_error_message`, và phát `NH_UPSTREAM_INVALID_PAYLOAD` (`ERROR`) qua `record_context_event`. |
| **`upstream_http_probe/`** `[SỬA]` | `190L → ~198L` | Trong nhánh `on_rc11` (recovery `HTTP 400 -> r_idx == 1`), sau khi `_rec_400` ghi attempt `#k`, bắt buộc **re-bind `bind_log_context(attempt_no=len(attempts) + 1, stage="rc11_retry")`** để log recovery của `protocol_bridge` gắn đúng `attempt_no` mới; thu thập `rec_warnings` (`NH_RC11_ATTEMPTED`/`NH_RC11_RECOVERED`). |
| **`upstream_http_executor/`** `[SỬA]` | `226L → ~238L` | Bọc vòng attempt trong `bind_log_context(ctx.with_attempt(attempt_no=len(attempts) + 1, leg_id=..., provider_id=...), active_secrets=...)`; xử lý `InvalidProtocolPayloadError` + `resp_warnings` + `rec_warnings` + `matched_window_id`; phát `NH_ATTEMPT_FAILED`. |
| **`upstream_stream_outcome/`** `[SỬA]` | `222L → ~238L` | Gán `cap_reached`, `matched_window_id`, `attempt_uid` trên failed `AttemptTrace` trong `handle_attempt_failure`; bọc/offload các thao tác SQLite đồng bộ (`persist_credential_success`, `read_live_key_generation`, `persist_script_mutations`) qua `asyncio.to_thread` với xử lý lỗi non-fatal trên đường thành công (`200 OK`, `G06`). |
| **`stream_live_sse/`** `[SỬA]` | `228L → ~242L` | (1) Xóa `drain_sidecar_warnings(sc)` (**`G04`**) & đặt `user_prompt=""` (**`G01`**); (2) `_PrimedStreamIter` / `iter_live_sse_stream` mang theo `(stream_ctx, collector, active_secrets)` và bọc vòng lặp chunk `2..N` + `tr.finalize()` trong `with bind_log_context(stream_ctx, collector=collector, active_secrets=active_secrets):` ngay trong generator; (3) bắt `except (asyncio.CancelledError, GeneratorExit):` phát `NH_CLIENT_DISCONNECTED` (`INFO`, `outcome_category="final_error"`, `status_code=499`, `final_error_class="client_disconnected"`) rồi **BẮT BUỘC `raise` lại**; (4) `not tr.is_complete and tr.terminal_error is None` → `NH_STREAM_INCOMPLETE` (`ERROR`); (5) `tr.terminal_error is not None` → `summarize_upstream_error` + `sanitize_error_message` → `NH_STREAM_TERMINAL_ERROR` (**`G09`**); (6) thu thập `tr.warnings`. |
| **`stream_sse_consumer/`** `[SỬA]` | `179L → ~198L` | Trong `consume_upstream_stream` (buffered SSE / `stream=False`): (1) khi `tr.terminal_error is not None`, redact qua `summarize_upstream_error` + `sanitize_error_message` và phát `NH_STREAM_TERMINAL_ERROR`; (2) bắt `asyncio.CancelledError` phát `NH_CLIENT_DISCONNECTED` (`499`, `client_disconnected`) và **re-raise**; (3) thu thập `tr.warnings` & phát `NH_STREAM_INCOMPLETE` nếu thiếu chunk kết thúc. |
| **`stream_and_response_bridge/`** `[SỬA]` | `237L → ~246L` | Bọc `bridge_proxy_request` trong `bind_log_context(...)` (nếu gọi trực tiếp không qua `http_proxy`); xóa `drain_sidecar_warnings(sc)` (**`G04`**); đặt `user_prompt=""` (**`G01`**); truyền `(stream_ctx, collector, active_secrets)` vào `_PrimedStreamIter` cho đường `StreamingResponse`; áp dụng Adaptive Deep Capture (giữ `DEBUG` nếu request lỗi/drift hoặc `NH_BRIDGE_LOG_LEVEL == "DEBUG"`) trước khi giao `ShieldedLogFlusher`. |
| **`stream_log_flusher/`** `[SỬA]` | `225L → ~244L` | (1) Tra `get_active_log_writer()` (loop registry, không dùng `ContextVar`) → gọi `writer.enqueue_request_bundle(log_data, attempts, diag_events, on_logged=...)` non-blocking (SSE `request_logged` bắn strictly post-commit); fallback `await asyncio.to_thread(flush_proxy_log_sync, ...)` khi chạy unit test không có daemon writer, không biến `200 OK` thành `503` (**`G06`**); (2) điền `trace_id`, `session_source`, `turn_source`, `billing_certainty`, `warning_count`, `drift_count`, `route_reason` vào `_build_log_bundle`. |

---

### 2.5. Tầng `L4a_cli` (Agent-First CLI & Windows Console-Less Tray)

> **Cảnh báo `Rule B7` & `Rule B1`:**
> - KHÔNG sửa bảng công cụ trong `skills/routing-studio-agent/SKILL.md` (`22` tools cố định).
> - **`cli_tray_app/atom.py` đang ở `249/250L` — GIỮ NGUYÊN KHÔNG SỬA (`0` dòng thêm)!** Theo `Rule B4`, `app/cli/tray.py` được phép import từ `L4a_cli` (`cli_tray_platform`), nên gọi `configure_tray_logging(...)` tại `app/cli/tray.py` và đặt toàn bộ `RotatingFileHandler`, `excepthook`, và wrapper log an toàn cho `copy_to_clipboard` / `iconbitmap` trong `cli_tray_platform`.

| Atom / Module (`app/atoms/L4a_cli/...` & `app/cli/tray.py`) | Hiện tại → Dự kiến | `Tx:` | Thay đổi chính |
|---|---|---|---|
| **`cli_runtime_core/`** `[SỬA]` | `216L → ~232L` | `none` | Thêm `open_cli_ro_db()` dùng `read_connection` (`?mode=ro`, `PRAGMA query_only = ON`, `PRAGMA busy_timeout = 5000`) cho tất cả lệnh CLI chỉ đọc khi DB tồn tại, tránh lấy `BEGIN IMMEDIATE` / tranh chấp write-lock với proxy/retention. |
| **`cli_logs_diagnostics/`** `[MỚI]` | `0L → ~205L` | `none` | Thêm 3 lệnh dưới nhóm `nhctl logs` (đều dùng `open_cli_ro_db()` + `Permission.LOGS_READ`): (1) `logs trace <request_id_or_trace_id> [--severity] [--limit] [--compact \| --full]`: chấp nhận cả `req-...` lẫn `trc-...`, fallback đọc `diagnostic_events` khi thiếu `request_logs` (chỉ thoát mã `3` nếu cả 2 đều trống), mặc định `--compact` cắt preview `wire_shape`/`error_wire_shape`/`context` tại `512B` (`_preview_truncated: true`) trừ khi truyền `--full`; (2) `logs diagnostics [...]`; (3) `logs system [...]` (parse `--since` `30m/1h/24h/7d`/ISO-8601). |
| **`cli_logs_ask/`** `[SỬA]` | `214L → ~238L` | `none` | Chuyển các lệnh đọc sang `open_cli_ro_db()`, đăng ký subparsers từ `cli_logs_diagnostics`, thêm `--error-class`, `--warning-code`, `--trace-id`, `--since` vào `_add_filter_flags` / `_filters` (khớp đồng bộ với `query_turn_logs()` để `nhctl logs turns` không lỗi). |
| **`cli_system_commands/`** `[SỬA]` | `204L → ~234L` | `none` | Mở rộng `nhctl doctor --json` dùng `open_cli_ro_db()` trả thêm `data.database` (`db_size_bytes`, `wal_size_bytes`, `schema_migrations_latest`) và `data.logging` (`errors_24h` loại trừ `client_disconnected`, `warnings_24h`, `drift_24h`, `system_errors_24h`, `log_files`). |
| **`cli_tray_daemon/`** `[SỬA]` | `215L → ~228L` | `none` | Trong `ManagedRouterProcess.start()`, truyền thêm `--log-level warning` cho `uvicorn` để stderr bootstrap gọn, nhường runtime rotation `10 MiB x 5` cho `RotatingFileHandler` nội bộ trong `app/main.py` (`G08`). |
| **`cli_tray_platform/`** `[SỬA]` | `188L → ~222L` | `none` | Thêm `TRAY_LOGGER = logging.getLogger("app.tray")`, `configure_tray_logging(data_dir: Path, db_path: Path \| None = None)`: gắn `RotatingFileHandler(<data_dir>/logs/nh-router-tray.log, 2 MiB x 3)`, cài `sys.excepthook` + `threading.excepthook` đã bọc `redact_secrets()`, gọi best-effort `sqlite_log_writer.write_system_event_sync` (`NH_TRAY_CRASH`, bọc `try/except`), và thay `pass` trong `copy_to_clipboard` / `iconbitmap` bằng `TRAY_LOGGER.warning(...)` đã redact. |
| **`cli_tray_app/`** *(KHÔNG SỬA)* | `249L → 249L` | `none` | **Giữ nguyên 100% (`0` dòng sửa/thêm)** để tuyệt đối an toàn dưới trần `250L` (`Rule B1`). |
| **`d:\Code\nh-router\app\cli\tray.py`** `[SỬA]` | `23L → ~32L` | `none` | Gọi `configure_tray_logging(settings.data_dir, settings.db_path)` ngay trước khi khởi tạo `TrayApp` trong `pythonw -m app.cli.tray` (`Rule B4` cho phép `app/cli/* -> L4a_cli`). |

---

### 2.6. Tầng `L4b_http` (`<= 120L` / Atom, Cấm `sqlite3` theo `Rule B4`/`B6`)

| Atom Folder (`app/atoms/L4b_http/...`) | Hiện tại → Dự kiến | Thay đổi chính & Bảo vệ Trần `120L` |
|---|---|---|
| **`http_logs_diagnostics/`** `[MỚI]` | `0L → ~110L` | Cung cấp `router` với 3 route GET chỉ đọc dưới `Permission.LOGS_READ` (`run_ro`): (1) `GET /api/logs/requests/{request_id}/diagnostics` (hỗ trợ tra `request_id`/`trace_id`, fallback `diagnostic_events` khi thiếu `request_logs`, chỉ `404` khi cả hai trống); (2) `GET /api/logs/diagnostics`; (3) `GET /api/logs/system`. Ngoài ra chứa helper gọn `record_prebridge_http_event(...)` và `audit_control_mutation(...)` (ủy quyền sang `L3/log_event_pipeline`, **0** `sqlite3`) để giảm tải cho `http_proxy` và `http_control_support`. |
| **`http_proxy/`** `[SỬA]` | `113L → ~118L` | Tạo `request_id`/`trace_id` + `RequestEventCollector`, bọc `bind_log_context(...)` quanh xử lý request, và chỉ gọi 1 dòng `record_prebridge_http_event(...)` (từ `http_logs_diagnostics` / `L3/log_event_pipeline`) ở các nhánh `401/403/400/413/500/503` để giữ chặt `<= 118L`. |
| **`http_control_support/`** `[SỬA]` | `118L → ~120L` | Gọi 1 dòng helper tại `to_http_error` (`401/403/500`) qua `http_logs_diagnostics` / `L3/log_event_pipeline` để giữ nguyên trần `<= 120L`. |
| **Toàn bộ `7` Control-Plane Mutation Routers** (`http_routing`, `http_routing_drafts`, `http_agent_gateway`, `http_catalog`, `http_catalog_legs`, `http_catalog_keys`, `http_clients`) `[SỬA]` | `+2–4L` mỗi router *(đều giữ `<= 120L`)* | Gọi `audit_control_mutation(request, action, target_id)` tại các endpoint mutate (`commit`, `undo`, `catalog_mutate`, `leg_mutate`, `key_mutate`, `client_mutate`, agent tool `commit`/`undo_version`) để ghi `NH_CTRL_MUTATION` non-blocking vào `system_events`. |

---

### 2.7. `d:\Code\nh-router\app\main.py` (Hiện `180L` → Dự kiến `~228L`)

1. **Startup Lifespan (theo đúng thứ tự):**
   - `init_database(eff_db)` (tạo/migrate `19` bảng + `23` post-init indexes + scrub `user_prompt` + `schema_migrations`).
   - `attach_runtime_file_handlers(eff_data_dir, level=...)` (`<data_dir>/logs/nh-router.log`, `10 MiB x 5`).
   - `configure_bridge_observability(level=live_settings.bridge_log_level)` (kèm `BridgeRecordCaptureHandler`).
   - Khởi tạo & `await log_writer.start()` (`AsyncSqliteLogWriter(eff_db, maxsize=..., known_secrets=...)`), gán `app.state.log_writer = log_writer` và `register_loop_writer(asyncio.get_running_loop(), log_writer)` (**không dùng `ContextVar`**).
   - Chạy `audit_snapshot_capabilities(snap)` (`RC05`) và ghi `NH_SYS_STARTUP` + `NH_SYS_CAPABILITY_AUDIT` vào `system_events`.
   - Khởi tạo `init_bridge_pool` / `warmup_bridge_pool`, ghi `data/daemon.json`, start `_retention_loop`.
2. **`_retention_loop` định kỳ:**
   - Gọi `await asyncio.to_thread(_run_maintenance_cycle, eff_db, settings)`:
     - Trong `with transaction(eff_db) as conn:` chạy `purge_expired_logs` + `purge_diagnostic_and_system_logs` (theo ngày `7/60/180` và ngưỡng dung lượng `NH_ROUTER_MAX_DB_MB=512`).
     - Sau khi `with transaction(eff_db):` đã commit & nhả lock, mở kết nối autocommit riêng **hoàn toàn ngoài `transaction()`** để chạy `run_wal_checkpoint(conn, "TRUNCATE")` (`conn.in_transaction == False`).
     - Ghi `NH_SYS_RETENTION_PURGE` nếu có bản ghi bị xóa hoặc checkpoint thu hồi trang WAL.
   - Gọi `poll_sidecar_diagnostics(LOGGER, get_protocol_sidecar())` và ghi tổng hợp `NH_SYS_SIDECAR_SUMMARY` (`ttl_expired`, `lru_evicted` thường) vào `system_events` (`G04`).
   - Bọc trong `try/except Exception:` ghi `NH_SYS_UNHANDLED_EXCEPTION` (non-fatal).
3. **Shutdown Lifespan (theo đúng thứ tự tránh mất log):**
   - Ghi `NH_SYS_SHUTDOWN` (`uptime_s`, `writer_dropped_total`).
   - Đóng `sse_hub`, xóa `daemon.json`, hủy `retention_task`.
   - **`await log_writer.flush_and_close(timeout_s=5.0)`** (đảm bảo xả hết queue xuống SQLite trước khi đóng pool/observability!).
   - Gỡ loop writer registry (`register_loop_writer(..., None)`) → `await close_bridge_pool()` → `teardown_bridge_observability()`.

---

## 3. Kế hoạch Cập nhật Schema Guard, TDD Tests & Lệnh Chạy (`tests/atoms/`, `tests/integration/`)

### 3.1. Cập nhật Schema Guard (`test_L1_schema_ddl.py` & `test_L1_schema_statements.py`)

Hai file test `d:\Code\nh-router\tests\atoms\test_L1_schema_ddl.py` (`:35-38,56-57`) và `d:\Code\nh-router\tests\atoms\test_L1_schema_statements.py` (`:16-18,30`) hiện đang assert các hằng số đếm `v0.3.0`. Khi triển khai **Pha P1**, bắt buộc cập nhật khớp **100%** với `LOGGING-SPEC.md §6.2–§6.3`:

| Hằng số / Assertion | Giá trị hiện tại (`v0.3.0`) | Giá trị mục tiêu (`LOGGING-SPEC.md §6.2–§6.3`) | Quy tắc thực thi & Thứ tự Migration |
|---|---|---|---|
| `len(EXPECTED_TABLES)` & `result.tables_count` | `16` | **`19`** (`+3`: `schema_migrations`, `diagnostic_events`, `system_events`) | Khớp 100% `LOGGING-SPEC.md §6.2`. |
| `len(EXPECTED_INDEXES)` (post-init) | `14` | **`23`** (`14` cũ + `6` trên `diagnostic_events` gồm `idx_diag_attempt_fk` + `2` trên `system_events` + `1` `idx_logs_trace` trên `request_logs`) | Đảm bảo `diagnostic_events(request_attempt_id)` có `idx_diag_attempt_fk` tránh full-scan khi retention cascade xóa `request_attempts`. |
| `len(DDL_STATEMENTS)` | `30` | **`41`** (`19` bảng + `22` non-migrated indexes) | **`idx_logs_trace` KHÔNG nằm trong `DDL_STATEMENTS`** (tránh `no such column: trace_id` khi `apply_schema()` chạy trước `migrate_schema()` trên DB `16` bảng cũ). |
| `len(_GREENFIELD_COLUMN_MIGRATIONS)` | `6` | **`20`** (`6` cũ + `6` cột `request_logs` + `8` cột `request_attempts`) | Trong `migrate_schema()`: chạy `20` column migrations idempotent qua `PRAGMA table_info`, **strictly AFTER** `ALTER TABLE request_logs ADD COLUMN trace_id` mới chạy `CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)`, chạy `UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''` trong `0001_logging_v040`, rồi ghi `schema_migrations`. |

### 3.2. Ma trận Unit Tests Cho Từng Atom (`tests/atoms/test_<layer>_<atom>.py`)

Tuân thủ tuyệt đối `Rule B8–B9` (mỗi atom `APPROVED` có file `test_<layer_code>_<atom>.py` tương ứng, `>= 1` assertion thật, cấm `pytest.skip` / `xfail`, cấm gán `UPPER.attr = ...` trong `app/atoms/**`, mọi test đụng `"protocol_bridge"` logger phải bọc `try ... finally: teardown_bridge_observability()`):

| Pha | File Test (`d:\Code\nh-router\tests\atoms\...`) | Phạm vi & Ca kiểm thử Bắt buộc (Behavior & Edge Cases) |
|---|---|---|
| **P0** | `test_L0_log_correlation.py` `[MỚI]`, `test_L0_crypto_aead.py` | Cô lập `_LOG_CTX`, `_EVENT_COLLECTOR`, `_ACTIVE_SECRETS` giữa `>= 10` `asyncio` tasks song song; `.reset(token)` khi task ném exception; thread-safety (`threading.Lock`) của `RequestEventCollector` khi gọi đồng thời từ thread worker, `MAX_EVENTS_PER_REQUEST = 64`, giữ `4` slot cuối cho `ERROR`, phát `NH_EVENT_CAP_REACHED`, dedupe `4`-tuple; `sanitize_trace_id`. `crypto_aead` redact `?apikey=...`, `?auth=...`, `"Bearer mysecretkey"`, và `_DICT_KEYS` mới (`token_value`, `api_secret`, `private_key`, `credential`). |
| **P1** | `test_L1_schema_logging_ddl.py` `[MỚI]`, `test_L1_schema_statements.py`, `test_L1_schema_ddl.py`, `test_L1_sqlite_tx.py` | DB mới trên `tmp_path` (`19` bảng, `23` indexes, `41` DDL statements, `20` migrations); **migration test** seed DB `16` bảng cũ có `request_logs.user_prompt = 'CANARY_OLD_PROMPT'` → `init_database` chạy `ALTER TABLE ... ADD COLUMN trace_id` **trước** `idx_logs_trace`, xóa sạch `user_prompt` về `""` (`0001_logging_v040`), ghi `schema_migrations`, chạy lại lần 2 idempotent không lỗi; `sqlite_tx` bật `PRAGMA temp_store = MEMORY`. |
| **P1** | `test_L1_repo_logs_diagnostics.py` `[MỚI]`, `test_L1_sqlite_log_writer.py` `[MỚI]` | `fetch_attempt_id_map`, insert/query `diagnostic_events` & `system_events`; `get_request_diagnostics_bundle` với cả `request_id`, `trace_id` và fallback `diagnostic_events`; `purge_diagnostic_and_system_logs` (`7/60/180` ngày). `AsyncSqliteLogWriter`: đăng ký qua `WeakKeyDictionary` + `app.state.log_writer` (không `ContextVar`), batch flush `<= 64 / 200ms`, backpressure `> 85%`, lỗi SQLite không ném ra caller, SSE `on_request_logged` bắn **strictly post-commit** kèm `log_pk` thật, `write_system_event_sync`, `flush_and_close(5.0)`. |
| **P1** | `test_L1_repo_logs_write.py`, `test_L1_repo_logs_query.py`, `test_L1_repo_logs_tags_wallet.py`, `test_L1_repo_logs_metrics.py` | Ghi & đọc `6 + 8` cột mới (`repo_logs_write <= 242L`); `user_prompt == ""`; `query_request_logs`, `query_turn_logs`, `export_logs` dùng chung filter spec (`error_class`, `trace_id`, `since_ts`, `warning_code`) không gây `TypeError`; `_csv_cell` chặn formula injection; `run_wal_checkpoint("TRUNCATE")` chạy trên connection autocommit ngoài `transaction()`; `repo_logs_metrics` loại trừ `final_error_class == "client_disconnected"` khỏi `errors_24h`. |
| **P2** | `test_L2_routing_candidate_picker.py`, `test_L2_billing_pricing_resolver.py`, `test_L2_error_script_engine.py` | `RouteSelection.reason` khác rỗng khi chọn leg thành công; `RequestCostSummary.to_log_fields()` chứa `billing_certainty`; `ErrorScriptDecision.cap_reached` lan truyền đúng khi đụng trần `6`/`24`. |
| **P3** | `test_L3_log_event_pipeline.py` `[MỚI]`, `test_L3_bridge_diagnostics.py` | Kiểm thử đủ `35` mã `DiagnosticWarning` (`G05`: `sidecar_ttl_expired` → `DEBUG`, `sidecar_lru_evicted` thường → `DEBUG`, oversized → `WARNING`); `BridgeRecordCaptureHandler.emit()` bỏ qua `pb_drift` chống double-capture; loại trừ `sidecar_ttl_expired` & `sidecar_lru_evicted` thường khỏi per-request collector (`G04`) trong khi giữ mã bảo mật sidecar trên request path; redact cả dict keys & values (`[REDACTED_KEY]`) + `CANARY_SHORT="mysecret99"` + `ProtocolBridgeError.args[0]`; cắt trần `4096B` / `1024` chars; xác minh DAG 1 chiều `bridge_diagnostics -> log_event_pipeline`. |
| **P3** | `test_L3_inbound_session_freeze.py`, `test_L3_outbound_translator.py`, `test_L3_upstream_exec_types.py`, `test_L3_upstream_attempt_io.py`, `test_L3_upstream_http_probe.py`, `test_L3_upstream_http_executor.py`, `test_L3_upstream_stream_outcome.py`, `test_L3_stream_live_sse.py`, `test_L3_stream_sse_consumer.py`, `test_L3_stream_and_response_bridge.py`, `test_L3_stream_log_flusher.py` | `user_prompt == ""` trên `200 OK`; `to_attempt_dict()` qua `serialize_attempt_for_db` giữ 8 field mới; `upstream_attempt_io` bắt `InvalidProtocolPayloadError.details["wire_shape"]` + redact `args[0]`; `upstream_http_probe` re-bind `attempt_no = len(attempts) + 1` ở `on_rc11` → `r_idx == 1`; `upstream_stream_outcome` gán `cap_reached`/`matched_window_id`/`attempt_uid` + offload `persist_credential_success` non-fatal; `_PrimedStreamIter` re-enter `bind_log_context` qua SSE chunks `2..N` + `tr.finalize()`; `stream_live_sse` & `stream_sse_consumer` redact `tr.terminal_error` qua `summarize_upstream_error`, bắt & **re-raise** `CancelledError`/`GeneratorExit` ghi `NH_CLIENT_DISCONNECTED` (`499`, `final_error`, `client_disconnected`); `ShieldedLogFlusher` không biến `200 OK` thành `503`. |
| **P4A** | `test_L4a_cli_runtime_core.py`, `test_L4a_cli_logs_diagnostics.py` `[MỚI]`, `test_L4a_cli_logs_ask.py`, `test_L4a_cli_system_commands.py`, `test_L4a_cli_tray_daemon.py`, `test_L4a_cli_tray_platform.py`, `test_L4a_cli_tray_app.py` | `open_cli_ro_db()` mở `?mode=ro` không chạm write-lock; `nhctl logs trace <req_or_trace> --json` mặc định `--compact` (`512B` preview) vs `--full`, fallback `diagnostic_events` khi thiếu `request_logs`; `nhctl logs turns --since 1h --json` không `TypeError`; `logs diagnostics|system --json` + RBAC (`proxy_client` → `5`, `not_found` → `3`); `nhctl doctor --json` có `data.database` + `data.logging`; `app/cli/tray.py` → `configure_tray_logging` tạo `nh-router-tray.log` & `excepthook` redact secret (`cli_tray_app` giữ nguyên 249L). |
| **P4B** | `test_L4b_http_logs_diagnostics.py` `[MỚI]`, `test_L4b_http_proxy.py`, `test_L4b_http_control_support.py`, tests 7 control-plane routers | 3 route GET mới trả JSON chuẩn, RBAC `403`, fallback `diagnostic_events` trên `/requests/{id}/diagnostics`, `404` khi cả 2 trống; pre-bridge `401/403/400/413/500/503` ghi `NH_HTTP_*` không chứa token/body; toàn bộ 7 control-plane routers (`http_routing`, `http_routing_drafts`, `http_agent_gateway`, `http_catalog`, `http_catalog_legs`, `http_catalog_keys`, `http_clients`) ghi `NH_CTRL_MUTATION`; `L4b_http` `<= 120L` & không import `sqlite3`. |

### 3.3. Integration & Conformance Tests (`d:\Code\nh-router\tests\integration\`)

1. **`test_logging_concurrency_e2e.py` `[MỚI]`:** Chạy song song `>= 8` proxy requests (kết hợp non-stream `200 OK`, `429 -> fallback`, `400 -> RC11` kiểm tra `attempt_no` tăng đúng sau `on_rc11`, SSE `StreamingResponse` `_PrimedStreamIter` chunks `2..N` bị client cancel kiểm tra `499`/`client_disconnected`/`re-raise`, SSE `terminal_error`, sidecar `sidecar_ttl_expired` chỉ vào `system_events` không lọt sang request khác, và canary `CANARY_SHORT="mysecret99"` / `?apikey=` / `ProtocolBridgeError` riêng từng request) qua ASGI `TestClient` / `httpx.AsyncClient` + `MockTransport`. Xác nhận:
   - Mọi `DiagnosticWarning` và `LogRecord("protocol_bridge")` (kể cả ở chunk `2..N` của `StreamingResponse`) gắn đúng `request_id` & `attempt_no`, không chéo sang request khác (`G04`).
   - SSE `"request_logged"` chỉ phát **sau khi** batch SQLite commit thành công (truy vấn ngay `/api/logs/requests` thấy đủ dòng & `id`).
   - 5 bất biến canary (`LOGGING-SPEC.md §5.4`) thỏa mãn trên toàn bộ SQLite (`request_logs`, `request_attempts`, `diagnostic_events`, `system_events`), `data/logs/nh-router.log`, và `/api/logs/export?format=csv`.
2. **`test_logging_migration_and_retention.py` `[MỚI]`:** Seed DB `16` bảng cũ có `request_logs.user_prompt = "CANARY_LEGACY_PROMPT"`, chạy `create_app` lifespan startup → xác nhận dữ liệu metadata cũ nguyên vẹn, `user_prompt` đã được scrub thành `""` (`0001_logging_v040`), `19` bảng + `23` indexes (`idx_logs_trace` sau `ALTER TABLE`) + `schema_migrations` sẵn sàng, `NH_SYS_STARTUP` & `NH_SYS_CAPABILITY_AUDIT` đã ghi; chạy chu kỳ retention vượt `NH_ROUTER_MAX_DB_MB` → xác nhận `NH_SYS_RETENTION_PURGE` & `wal_checkpoint(TRUNCATE)` chạy ngoài `transaction()` thu hồi trang WAL; shutdown chạy `flush_and_close` & `NH_SYS_SHUTDOWN`.
3. **Giữ xanh bộ kiểm thử hiện có:** `tests/integration/test_L3_conformance_harness.py` (`RC01–RC12`), `tests/integration/test_app_main.py`, `tests/e2e/*`, `tests/test_design_spec.py`, `tests/atoms/test_arch_guard.py`.

### 3.4. Bộ Lệnh Kiểm Chứng Tổng Hợp (Copy-Paste)

```powershell
# 1. Kiểm tra Guard Kiến trúc B1–B10 & Đặc tả Docs (luôn chạy sau mỗi thay đổi)
cd d:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# 2. Kiểm tra CLI Parity (91+ atoms map & 22/22 schema)
C:\Python314\python.exe -m app.cli --json map
C:\Python314\python.exe -m app.cli --json schema

# 3. Kiểm tra E2E Concurrency, Migration & Retention mới
C:\Python314\python.exe -m pytest -v tests/integration/test_logging_concurrency_e2e.py tests/integration/test_logging_migration_and_retention.py tests/integration/test_L3_conformance_harness.py

# 4. Chạy Full Suite & Kiểm tra Rule B10 (ui/ không đổi)
C:\Python314\python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/
git status --short ui/
```

---

## 4. Đề xuất Cải tiến Tùy chọn cho `D:\Code\protocol-bridge` (Không sửa trong đợt này)

Các phát hiện từ audit thực tế trên `D:\Code\protocol-bridge` (`v1.0.0`) dưới đây được tổng hợp để nhóm phát triển SDK cân nhắc ở một đợt phát hành sau (toàn bộ thiết kế phía `nh-router` ở §1–§3 **không phụ thuộc** vào các thay đổi này):

| # | Đề xuất Cải tiến SDK | Vị trí liên quan trong `D:\Code\protocol-bridge` | Vấn đề giải quyết cho Host Router |
|---|---|---|---|
| **1** | **Correlation Context Hook / `extra` Identity Fields** | `src/protocol_bridge/types.py`, `__init__.py`, `turn_state.py`, `stream_*.py` | Bổ sung `contextvars.ContextVar` hoặc `set_diagnostic_context(...)` tùy chọn (hoặc truyền `pb_session_id` / `pb_issuer_fp` / `pb_correlation_id` vào `LogRecord.extra`) để `LogRecord` dưới `asyncio` đồng thời tự mang ngữ cảnh định danh mà không cần host tự gắn `contextvars` handler. |
| **2** | **Trường `severity` tường minh trên `DiagnosticWarning`** | `src/protocol_bridge/types.py:75-95` | Thêm `severity: Literal["debug", "info", "warning", "error"] = "warning"` (giữ mặc định tương thích ngược) để `tx.warnings`, `tr.warnings`, `resp_warnings`, `sidecar.drain_warnings()` tự mang đúng mức độ (`debug` cho coercion/TTL/LRU thường; `warning` cho drift/mismatch/zip-bomb/oversized) thay vì host phải duy trì bảng ánh xạ `35` mã cứng. |
| **3** | **Tách `pb_message` trong `LogRecord.extra` & Tránh nhân đôi `wire_shape`** | `src/protocol_bridge/types.py:438-443` | Hiện `emit_diagnostic` nhúng `wire_shape=%s` vào chuỗi message **và** đưa `pb_wire_shape` vào `extra`. Bổ sung `pb_message` vào `extra` (hoặc chỉ đặt `wire_shape` ở `extra`) giúp JSON formatter phía host không phải tách chuỗi hay bị lặp `wire_shape`. |
| **4** | **Phát `DiagnosticWarning` & `wire_shape` redacted cho SSE `terminal_error` và đứt stream sớm** | `src/protocol_bridge/turn_state.py`, `stream_*.py` | Khi gặp `event: error` / `response.failed` hoặc `finalize()` kết thúc khi `not is_complete and terminal_error is None`, SDK hiện chỉ lưu dict thô `tr.terminal_error` và im lặng. Phát `sse_terminal_error` (đã qua `redact_error_summary()`) và `sse_incomplete_stream` giúp host nhận trực tiếp khung lỗi an toàn. |
| **5** | **Thống nhất đường log cho cảnh báo trực tiếp & `ProtocolBridgeError`** | `src/protocol_bridge/__init__.py`, `capabilities.py`, 4 module Layer 3a (`response_missing_container`) | `from_canonical_ir()` chỉ log `tx.warnings` khi `w.wire_shape is None`, bỏ sót caller gọi trực tiếp `ir_to_request()` và `unknown_capability_key` (`capabilities.py:253`); các call site `response_missing_container` đang bỏ trống `spec_ref=""`; một số `request_to_ir()` error (`StatelessGuardError`, `InvalidProtocolPayloadError`) chưa gắn `details["wire_shape"]`. |
| **6** | **Quan sát Sidecar Warning không phá hủy / theo Session** | `src/protocol_bridge/sidecar.py:227-232` | `InMemoryLRUSidecar.drain_warnings()` xóa sạch buffer dùng chung toàn tiến trình. Cung cấp API đọc theo cursor/sequence token hoặc gắn `session_id` / `issuer_fp` vào `wire_shape` của `sidecar_ttl_expired`/`sidecar_lru_evicted` (và chuẩn hóa hook trên `SidecarStore` protocol) sẽ loại bỏ hoàn toàn xung đột đọc giữa các request song song. |
| **7** | **Trần kích thước byte cứng trên `summarize_wire_shape` / `redact_error_summary`** | `src/protocol_bridge/types.py:353-402` | Ngoài `max_depth=3, max_keys=24, max_items=4`, bổ sung tham số tùy chọn `max_bytes` để đảm bảo kích thước JSON sau serialize luôn nằm trong ngưỡng an toàn cho SQLite mà không cần host cắt ghép lại ở tầng ngoài. |

---

## 5. Điều kiện Dừng, Bẫy Kỹ thuật & Dấu hiệu Hỏng

Agent triển khai **phải dừng ngay** hoặc hoàn tác phần vừa sửa nếu gặp bất kỳ điều kiện nào sau đây:

1. **Bẫy `test_b5_no_forbidden_filenames` (`d:\Code\nh-router\tests\atoms\test_arch_guard.py:474`):**
   - Guard test kiểm tra `not (ROOT_DIR / "data" / "nh_router.db").exists()`. Trên workspace ngày `2026-11-24`, `d:\Code\nh-router\data\nh_router.db` (`208,896` bytes) **đang tồn tại sẵn** từ phiên chạy Tray cục bộ khiến `test_arch_guard.py` báo `9 passed, 1 failed` (`22` total checks).
   - **Cách xử lý đúng:** Di dời/sao lưu tạm `data/nh_router.db` (và các file `-wal`/`-shm` đi kèm nếu có) sang vị trí backup ngoài repo trước khi chạy guard test sạch; **tuyệt đối không xóa mất DB thật của người dùng khi chưa được phép**, và không sửa `test_arch_guard.py` để tắt rule `B5`.
2. **Bẫy `test_b7_skill_tool_cli_parity` (`d:\Code\nh-router\tests\atoms\test_arch_guard.py:551-585`):**
   - Guard test quét **toàn bộ** `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md` bằng regex `r"^\|\s*`([a-z_]+)`\s*\|"` và assert **đúng `22` dòng**. Thêm bất kỳ bảng Markdown nào có cột 1 là `` `ten_lenh` `` vào `SKILL.md` sẽ làm gãy ngay `test_arch_guard.py`.
3. **Bẫy Giới hạn Dòng, DAG 1 Chiều & Rules `B1`, `B4`, `B6`, `B8`, `B10`:**
   - **Ngân sách dòng (`B1`):** `cli_tray_app` (`249/250L` — **giữ nguyên không sửa**, gọi `configure_tray_logging` từ `app/cli/tray.py`), `bridge_diagnostics` (`243L → ~235L`), `upstream_exec_types` (`239L → ~246L`), `repo_logs_query` (`237L → ~246L`), `stream_and_response_bridge` (`237L → ~246L`), `repo_logs_write` (`225L → <= 242L`), `http_control_support` (`118L → <= 120L`), `http_proxy` (`113L → <= 118L`). Vượt `250L` (`L0–L3, L4a_cli`), `120L` (`L4b_http`), hoặc `140` cột (từ dòng 5 trở đi) sẽ fail `B1`.
   - **Chống Cycle (`B4`) & `Tx:` (`B6`):** `L3` chỉ được import 1 chiều `bridge_diagnostics -> log_event_pipeline` (cấm chiều ngược lại). `L4b_http` cấm import `sqlite3`; `app/cli/*` chỉ import `L4a_cli`/`app.config`/`app.cli`; `L1/repo_*` bắt buộc `Tx: participant` và cấm `.commit()`/`.rollback()`; `sqlite_log_writer` (`Tx: owner`) dùng `WeakKeyDictionary` + `app.state.log_writer` (không `ContextVar`), chạy `wal_checkpoint(TRUNCATE)` ngoài `transaction()`.
   - **Rule `B8` (`UPPER.attr = ...`):** Cấm tuyệt đối mọi phép gán dạng `UPPER.attr = ...` bên trong `app/atoms/**`.
   - **`Rule B10`:** `git status --short ui/` phải luôn rỗng.
4. **Bẫy Thứ tự Migration `idx_logs_trace` & File Đang Sửa Dở (`2026-11-24`):**
   - `idx_logs_trace` **phải** chạy trong `migrate_schema()` sau `ALTER TABLE request_logs ADD COLUMN trace_id` (tuyệt đối không đặt vào `DDL_STATEMENTS`), nếu không sẽ crash `OperationalError` trên `data/nh_router.db` cũ.
   - Workspace hiện có sẵn các file unstaged từ bản vá trước đợt planning (`CHANGELOG.md`, `app/config.py`, `app/atoms/L4a_cli/cli_tray_app/ATOM.md`, `tests/atoms/test_L4a_cli_tray_app.py`, cùng 4 file index đã cập nhật liên kết) — agent triển khai cần kiểm tra `git diff` trước khi bắt đầu P0.
5. **Dấu hiệu Hỏng An toàn & Vận hành (Rollback ngay):**
   - Bất kỳ chuỗi canary nào (`CANARY_PROMPT`, `CANARY_KEY`, `CANARY_SHORT="mysecret99"`, `CANARY_THINK`) lọt vào SQLite, `nh-router.log`, `nh-router-tray.log`, hoặc CSV export; hoặc `request_logs.user_prompt != ""` trên `200 OK`.
   - `AsyncSqliteLogWriter.dropped_count > 0` dưới tải bình thường, hoặc lỗi SQLite làm request `200 OK` bị biến thành `503`, hoặc `flush_and_close()` vượt `timeout_s=5.0`, hoặc SSE `"request_logged"` bắn trước khi commit.
   - `ui/dist/` bị gãy trang Logs / Dashboard / SSE `"request_logged"` / `" -> "` trong `path_summary`.

---

## 6. Mục "Đã Hoàn Tất & Chưa Làm / Chưa Verify" (`2026-11-24`)

- **Đã hoàn tất trong đợt triển khai `P0–P5` (`IMPLEMENTED`):**
  - Đã tạo mới `8` Micro-Atoms sạch (`B1–B10`, tách `L3/log_event_pipeline` ban đầu thành `L3/log_event_codec` `181L` + `L3/log_event_pipeline` `173L` để giữ `<= 250L`), cập nhật các atom hiện hữu across `L0–L4b`, `app/config.py`, `app/cli/tray.py`, và `app/main.py` → tổng **`99/99` Micro-Atoms `APPROVED`** (`nhctl --json map`).
  - Áp dụng **Option A** trên test legacy `L3`/`L4b` và E2E (`user_prompt == ""`, `499`/`client_disconnected`, `os_obj.warnings`, không drain sidecar LRU trên mỗi request; cập nhật `test_fa5_logs_requests_and_turns_pagination_search_leg_and_type_filters` trong `tests/e2e/test_tier2_boundaries_and_rc.py` lọc theo `q=sess-flt-1` & xác nhận `q=alpha-needle-term` trả `0`, nâng ngưỡng poll ở `tests/atoms/test_L4a_cli_tray_daemon.py` lên `5.0s`).
  - Tạo & cập nhật unit tests + `test_arch_guard.py` + `tests/integration/test_logging_concurrency_e2e.py` + `tests/integration/test_logging_migration_and_retention.py`.
  - Bổ sung group-commit `done_fut: asyncio.Future[int | None]` trong `AsyncSqliteLogWriter` (`L1/sqlite_log_writer` `246L`) & `ShieldedLogFlusher` (`L3/stream_log_flusher` `246L`) để vừa gom lô async vừa đảm bảo read-your-writes ngay tức thì sau mỗi request proxy (`677/679` Full Suite sau edit `app/` cuối + `81/81` Re-Verify sau sửa 2 test PASS).
- **Chưa làm / Để ngỏ ngoài phạm vi (`D:\Code\protocol-bridge` & `ui/`):**
  - Không sửa `D:\Code\protocol-bridge` (§4 là đề xuất tùy chọn) và giữ nguyên `ui/` (`Rule B10`, `git status --short ui/` rỗng).
  - Chưa chạy `git commit` (chỉ chuẩn bị sẵn code + docs + changelog theo `GLOBAL-RULES.md`).
- **Chưa verify riêng biệt ngoài suite tự động:**
  - Chưa benchmark độc lập tải dài hạn `100+ req/s` và chưa kích hoạt crash thật trên tiến trình `pythonw.exe` GUI (đã verify `excepthook` trong pytest `test_L4a_cli_tray_platform.py`).
