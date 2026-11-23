# ATOM: L1_persistence/sqlite_lock_registry

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_sqlite_lock_registry.py
Verified At: 2026-11-23 06:20

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa đường dẫn DB (`resolve_db_path`, URI `file:` và `:memory:`), quản lý bảng khóa tái nhập theo đường dẫn DB canonical (`_DB_LOCKS`, `_ACTIVE_RAW_LOCKS`), và cấp khóa tuần tự hóa cho cả `_NhConnection` lẫn `sqlite3.Connection` thô. Được gọi bởi `L1_persistence/sqlite_tx`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `DEFAULT_BUSY_TIMEOUT_MS`, `DbPath`, `SqliteTxError`, `_NhConnection`, `_LOCKS_GUARD`, `_DB_LOCKS`, `_ACTIVE_RAW_LOCKS`, `resolve_db_path`, `_normalize_uri_lock_key`, `_inspect_raw_conn_key`, `_canonical_lock_key`, `_check_conn_open`, `_acquire_conn_locks`, `get_db_lock`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `resolve_db_path(None)` đọc động `get_settings().db_path`; chuỗi rỗng hoặc kiểu sai ném `ValueError`.
- `_check_conn_open` kiểm tra `conn.in_transaction` và ném `SqliteTxError` nếu kết nối đã đóng.
- Kết nối `:memory:` dùng `_nh_mem_lock` riêng trên instance, không rò rỉ `_DB_LOCKS`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_sqlite_lock_registry.py`
- Passed: `2/2` (`test_L1_sqlite_lock_registry.py`) (`atom.py` 144` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
