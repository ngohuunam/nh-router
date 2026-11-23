# ATOM: L1_persistence/sqlite_tx

Status: APPROVED
Layer: L1_persistence
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L1_sqlite_tx.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Sở hữu kết nối SQLite WAL, chuẩn hóa đường dẫn DB động từ `app.config.get_settings().db_path`, tuần tự hóa ghi đồng thời bằng `threading.RLock` theo đường dẫn chuẩn hóa, và quản lý ranh giới transaction tường minh (`BEGIN IMMEDIATE`, `COMMIT`, `ROLLBACK`, `SAVEPOINT`). Được gọi bởi `L1/schema_ddl`, `L1/snapshot_ram_cache`, `L1/repo_*`, `L2_domain`, `L4a_cli`, `L4b_http` (gián tiếp qua `L1`/`L2`), và `app/main.py`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `DEFAULT_BUSY_TIMEOUT_MS: int = 5000`
  - `DbPath = Path | str | os.PathLike[str]`
  - `SqliteTxError(sqlite3.OperationalError)`
  - `resolve_db_path(db_path: DbPath | None = None) -> Path | str`
  - `get_db_lock(db_path_or_conn: DbPath | sqlite3.Connection | None = None) -> threading.RLock`
  - `open_connection(db_path: DbPath | None = None, *, readonly: bool = False, timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS, check_same_thread: bool = False) -> sqlite3.Connection`
  - `read_connection(db_path: DbPath | None = None, *, timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS, check_same_thread: bool = False) -> Iterator[sqlite3.Connection]` (`@contextmanager`)
  - `read_transaction(db_path_or_conn: DbPath | sqlite3.Connection | None = None, *, timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS, check_same_thread: bool = False) -> Iterator[sqlite3.Connection]` (`@contextmanager`)
  - `transaction(db_path_or_conn: DbPath | sqlite3.Connection | None = None, *, timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS, check_same_thread: bool = False) -> Iterator[sqlite3.Connection]` (`@contextmanager`)

## 3. Bất Biến & Các Trường Hợp Lỗi
- `resolve_db_path(None)` luôn đọc động `get_settings().db_path` mỗi lần gọi (không cache tĩnh lúc import); chuỗi rỗng/chỉ khoảng trắng hoặc kiểu không hợp lệ ném `ValueError`; giữ nguyên `":memory:"` và URI `"file:..."` dưới dạng `str`.
- `timeout_ms` phải là `int` (không phải `bool`) `>= 0`, nếu sai ném `ValueError`.
- `open_connection(..., readonly=False)`: tạo `parent.mkdir(parents=True, exist_ok=True)` với `Path` thường; thiết lập `isolation_level=None`, `row_factory=sqlite3.Row`, `PRAGMA busy_timeout = <timeout_ms>` (trước `WAL`), `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, `PRAGMA synchronous = NORMAL`. Nếu cấu hình PRAGMA lỗi (kể cả `BaseException`), đóng `conn` rồi ném ngoại lệ (không rò rỉ handle).
- `open_connection(..., readonly=True)`: không tạo thư mục cha, mở URI `?mode=ro` với `Path` thường (hoặc chuẩn hóa `mode=ro` thay thế `mode=rw`/`mode=rwc` cho URI `file:` không phải `mode=memory`), chạy `PRAGMA busy_timeout`, `PRAGMA foreign_keys = ON`, `PRAGMA query_only = ON`, và **bỏ qua** `PRAGMA journal_mode = WAL` / `synchronous = NORMAL` để tránh `OperationalError: attempt to write a readonly database`.
- `get_db_lock(...)`: chuẩn hóa key canonical theo `os.path.normcase(str(path.resolve()))` cho cả `Path` và URI `file:///...` (unquote), giữ URI `mode=memory` sau khi strip `mode=ro`/`rw`/`rwc`; với connection mở qua `open_connection` tra khóa thuần Python không chạy `PRAGMA` ngoài khóa (và `:memory:` dùng lock riêng trên connection, không rò rỉ `_DB_LOCKS`).
- `read_transaction(db_path_or_conn)`: đảm bảo mọi `SELECT` đọc cùng một snapshot nhất quán (`BEGIN DEFERRED`, `rollback()` trong `finally` nếu `in_transaction`). Nếu nhận `sqlite3.Connection` đã ở trong transaction (`conn.in_transaction == True`), yield trực tiếp không đụng trạng thái transaction của caller; nếu nhận `DbPath | None`, mở `read_connection` riêng cho reader.
- `transaction(db_path_or_conn)`:
  - Nếu nhận `DbPath | None`: giữ `RLock`, mở connection ghi mới, chạy `BEGIN IMMEDIATE`, `commit()` khi thoát sạch, `rollback()` trên mọi `BaseException`, luôn `conn.close()` trong `finally`.
  - Nếu nhận `sqlite3.Connection` có sẵn: kiểm tra còn mở và giữ khóa `(db_lock, io_lock)` rồi mới kiểm tra `PRAGMA query_only != 1` (nếu đóng hoặc `query_only == 1` thì ném `SqliteTxError`). Nếu `conn.in_transaction` đang `True` thì dùng `SAVEPOINT nh_sp_<n>` / `RELEASE SAVEPOINT` / `ROLLBACK TO SAVEPOINT`; nếu chưa trong transaction thì chạy `BEGIN IMMEDIATE` / `commit()` / `rollback()`. Không bao giờ tự đóng `conn` của caller.
  - Bất biến re-entrancy: cùng một thread đã mở `transaction(path)` tuyệt đối không được gọi lồng `transaction(path)` bằng path/None (sẽ mở connection thứ 2 bị SQLite single-writer lock chặn); các hàm lồng nhau phải truyền `conn` vào `transaction(conn)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L1_sqlite_tx.py tests/atoms/test_arch_guard.py`
- Passed: 12/12 (`test_L1_sqlite_tx.py`) + 10/10 (`test_arch_guard.py`) = 21/21 PASS
- Chưa verify: Tương tranh đa tiến trình thật giữa CLI `nhctl` và daemon `uvicorn` (sẽ kiểm chứng ở Pha 4A/5/6).
