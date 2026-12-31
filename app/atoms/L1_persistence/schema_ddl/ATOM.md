# ATOM: L1_persistence/schema_ddl

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_ddl.py
Verified At: 2026-12-25 18:05

## 1. Trách Nhiệm Nguyên Tử
Áp dụng DDL SQLite, di trú cột và dữ liệu cũ, khởi tạo `routing_state_meta`, `routing_versions(1)` và client nội bộ `"Assistant"`. Hàm điều phối `init_database(db_path)` chạy trong một transaction `BEGIN IMMEDIATE` của `L1/sqlite_tx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `EXPECTED_TABLES: tuple[str, ...]` (21 bảng theo thứ tự khởi tạo)
  - `EXPECTED_INDEXES: tuple[str, ...]` (30 chỉ mục, gồm 24 chỉ mục DDL và 6 chỉ mục sau di trú)
  - `ASSISTANT_CLIENT_ID: str = "cli-assistant"`
  - `ASSISTANT_CLIENT_NAME: str = "Assistant"`
  - `DDL_STATEMENTS: tuple[str, ...]` (45 câu lệnh gồm 21 `CREATE TABLE IF NOT EXISTS` và 24 `CREATE INDEX IF NOT EXISTS`)
  - `SchemaInitResult` (`@dataclass(frozen=True, slots=True)`: `db_path: str | None`, `tables_count: int`, `applied_migrations: tuple[str, ...]`, `seeded_meta: bool`, `seeded_baseline_version: bool`, `seeded_assistant: bool`)
  - `apply_schema(conn: sqlite3.Connection) -> int`
  - `migrate_schema(conn: sqlite3.Connection) -> tuple[str, ...]`
  - `seed_defaults(conn: sqlite3.Connection, *, now: float | None = None) -> tuple[bool, bool, bool]`
  - `init_database(db_path: DbPath | None = None) -> SchemaInitResult`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Khi thêm `clients.continuity_revision`, SQLite yêu cầu `ALTER TABLE` có giá trị mặc định hằng cho bảng có dữ liệu. Migration gán revision ngẫu nhiên cho mỗi client hiện có rồi cài trigger `clients_seed_continuity_revision` cho các lần `INSERT` sau này. DB mới dùng biểu thức ngẫu nhiên mặc định trực tiếp. Hai đường đều hỗ trợ client do Assistant, Antigravity hoặc CRUD tạo.
- `Tx: participant`: Tuyệt đối không gọi `.commit()`, `.rollback()`, `.executescript()` hay `sqlite3.connect()` trong `schema_ddl`; mọi câu lệnh DDL/DML chạy qua `conn.execute(...)` để tương thích với transaction ngoài của caller.
- 4 điều chỉnh Greenfield bắt buộc:
  1. `providers.protocol` nhận đủ 6 giá trị `('openai', 'anthropic', 'openai_responses', 'gemini', 'gemini_v1beta', 'other')`.
  2. Cột `protocol_capabilities_json TEXT NOT NULL DEFAULT '{}'` có trên cả `providers` và `legs` (tách biệt hoàn toàn khỏi `legs.capabilities_json` và `legs.catalog_capabilities_json`).
  3. Cột `cache_write_tokens INTEGER NOT NULL DEFAULT 0` và `reasoning_tokens INTEGER NOT NULL DEFAULT 0` có trên cả `request_logs` và `request_attempts`.
  4. `leg_credentials` không có cột `provider_id`; `request_logs` và `request_attempts` không có cột `client_token`.
- `migrate_schema(conn)` kiểm tra `PRAGMA table_info(<table>)` theo `row[1]`, thêm các cột còn thiếu trong `_GREENFIELD_COLUMN_MIGRATIONS` (bao gồm `turn_limit_scope` và các cột logging), tự tái tạo `leg_credentials` khi ràng buộc `CHECK (status IN ...)` thiếu `'disabled'` (`_rebuild_leg_credentials_for_disabled`), tạo & backfill `template_items` từ `template_legs` (`_migrate_template_items`), tạo `LOGGING_POST_MIGRATION_INDEXES`, gom `turn_id` lịch sử cho `openai_responses` tool-loop (`coalesce_historical_turn_ids`, ghi mốc `0002_turn_loop_coalesce_v0512`), và ghi `schema_migrations`; chạy lặp lại trả `()`.
- `seed_defaults(conn)` idempotent: không ghi đè `routing_state_meta(id=1)` hay `routing_versions(version=1)` nếu đã tồn tại, và không xoay vòng token của `cli-assistant` nếu client nội bộ (`id='cli-assistant'` hoặc `is_internal=1`) đã có. Token thô sinh bằng `secrets` và mã hóa AEAD qua `L0/crypto_aead` (`encrypt_secret`, `hash_token`, `mask_secret`).

## 4. Kết Quả Kiểm Chứng
- Command: `python.exe -m pytest -v tests/atoms/test_L1_schema_ddl.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `12/12` (`test_L1_schema_ddl.py`, `21` bảng, `30` indexes, tái tạo `leg_credentials` thêm `'disabled'`, backfill `template_items` & `request_logs.turn_id_coalesce`; thêm ca di trú `clients.unused_capabilities_json`)
