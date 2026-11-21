"""SQLite Storage Facade & Unit-of-Work Transaction Manager (<= 100 dòng)."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.db.db_atoms.schema_ddl import apply_schema_ddl, seed_default_state


class StorageManager:
    """Quản lý kết nối SQLite WAL và ranh giới transaction tập trung."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._memory_conn: sqlite3.Connection | None = None
        self._init_schema()

    def _open_conn(self) -> sqlite3.Connection:
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
                self._configure_conn(self._memory_conn, is_memory=True)
            return self._memory_conn
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False, isolation_level=None, timeout=5.0)
        self._configure_conn(conn, is_memory=False)
        return conn

    @staticmethod
    def _configure_conn(conn: sqlite3.Connection, is_memory: bool) -> None:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        if not is_memory:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")

    def _init_schema(self) -> None:
        with self.transaction() as conn:
            apply_schema_ddl(conn)
            seed_default_state(conn)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Mở transaction BEGIN IMMEDIATE duy nhất; tự commit hoặc rollback."""
        with self._lock:
            conn = self._open_conn()
            conn.execute("BEGIN IMMEDIATE;")
            try:
                yield conn
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise
            finally:
                if self.db_path != ":memory:":
                    conn.close()

    @contextmanager
    def read_conn(self) -> Iterator[sqlite3.Connection]:
        """Mở kết nối chỉ đọc (dưới RLock nếu là :memory:)."""
        with self._lock:
            conn = self._open_conn()
            try:
                yield conn
            finally:
                if self.db_path != ":memory:":
                    conn.close()

    def close(self) -> None:
        with self._lock:
            if self._memory_conn is not None:
                self._memory_conn.close()
                self._memory_conn = None
