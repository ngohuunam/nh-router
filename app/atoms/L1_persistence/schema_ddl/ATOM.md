# ATOM: L1_persistence/schema_ddl

Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none
Tool: none
Test File: tests/atoms/test_L1_schema_ddl.py
Verified At: 2026-11-23 05:42

## 1. Trách Nhiệm Nguyên Tử
Cung cấp toàn bộ DDL SQLite 16 bảng và 14 chỉ mục chuẩn `v0.3.0-greenfield` (kèm 4 điều chỉnh Greenfield cho `protocol-bridge 1.0.0` và `ui/dist/`), di trú cột bổ sung bất biến (`migrate_schema`), khởi tạo hạt giống mặc định (`seed_defaults`: `routing_state_meta`, `routing_versions(1)`, client nội bộ `"Assistant"`), và hàm điều phối `init_database(db_path)` chạy trong 1 transaction `BEGIN IMMEDIATE` của `L1/sqlite_tx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `EXPECTED_TABLES: tuple[str, ...]` (16 bảng theo thứ tự khởi tạo)
  - `EXPECTED_INDEXES: tuple[str, ...]` (14 chỉ mục)
  - `ASSISTANT_CLIENT_ID: str = "cli-assistant"`
  - `ASSISTANT_CLIENT_NAME: str = "Assistant"`
  - `DDL_STATEMENTS: tuple[str, ...]` (16 `CREATE TABLE IF NOT EXISTS` + 14 `CREATE INDEX IF NOT EXISTS`)
  - `SchemaInitResult` (`@dataclass(frozen=True, slots=True)`: `db_path: str | None`, `tables_count: int`, `applied_migrations: tuple[str, ...]`, `seeded_meta: bool`, `seeded_baseline_version: bool`, `seeded_assistant: bool`)
  - `apply_schema(conn: sqlite3.Connection) -> int`
  - `migrate_schema(conn: sqlite3.Connection) -> tuple[str, ...]`
  - `seed_defaults(conn: sqlite3.Connection, *, now: float | None = None) -> tuple[bool, bool, bool]`
  - `init_database(db_path: DbPath | None = None) -> SchemaInitResult`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `Tx: participant`: Tuyệt đối không gọi `.commit()`, `.rollback()`, `.executescript()` hay `sqlite3.connect()` trong `schema_ddl`; mọi câu lệnh DDL/DML chạy qua `conn.execute(...)` để tương thích với transaction ngoài của caller.
- 4 điều chỉnh Greenfield bắt buộc:
  1. `providers.protocol` nhận đủ 6 giá trị `('openai', 'anthropic', 'openai_responses', 'gemini', 'gemini_v1beta', 'other')`.
  2. Cột `protocol_capabilities_json TEXT NOT NULL DEFAULT '{}'` có trên cả `providers` và `legs` (tách biệt hoàn toàn khỏi `legs.capabilities_json` và `legs.catalog_capabilities_json`).
  3. Cột `cache_write_tokens INTEGER NOT NULL DEFAULT 0` và `reasoning_tokens INTEGER NOT NULL DEFAULT 0` có trên cả `request_logs` và `request_attempts`.
  4. `leg_credentials` không có cột `provider_id`; `request_logs` và `request_attempts` không có cột `client_token`.
- `migrate_schema(conn)` kiểm tra `PRAGMA table_info(<table>)` theo vị trí `row[1]` (hoạt động cả khi `row_factory=None`), chỉ `ALTER TABLE ... ADD COLUMN` khi bảng tồn tại và thiếu cột tương ứng; chạy lặp lại trả `()`.
- `seed_defaults(conn)` idempotent: không ghi đè `routing_state_meta(id=1)` hay `routing_versions(version=1)` nếu đã tồn tại, và không xoay vòng token của `cli-assistant` nếu client nội bộ (`id='cli-assistant'` hoặc `is_internal=1`) đã có. Token thô sinh bằng `secrets` và mã hóa AEAD qua `L0/crypto_aead` (`encrypt_secret`, `hash_token`, `mask_secret`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_schema_ddl.py tests/atoms/test_arch_guard.py`
- Passed: 7/7 (`test_L1_schema_ddl.py`) + 10/10 (`test_arch_guard.py`) = 17/17 PASS (`atom.py` 112` dòng)
- Chưa verify: Tương thích đọc/ghi thực tế với các atom `repo_*` và `snapshot_ram_cache` (sẽ kiểm chứng ở bước kế tiếp).
