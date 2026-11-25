"""[ATOM] L1_persistence/sqlite_tx — SQLite WAL connection factory and explicit Tx owner
Layer: L1_persistence
CLI: none | Tool: none
Tx: owner | Inputs: DbPath | sqlite3.Connection | None -> Outputs: sqlite3.Connection
"""
from __future__ import annotations

import itertools
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from app.atoms.L1_persistence.sqlite_lock_registry import (
    _DB_LOCKS,
    DEFAULT_BUSY_TIMEOUT_MS,
    DbPath,
    SqliteTxError,
    _acquire_conn_locks,
    _canonical_lock_key,
    _NhConnection,
    enter_read_tx,
    exit_read_tx,
    get_db_lock,
    is_in_read_tx,
    resolve_db_path,
)

_SAVEPOINT_SEQ = itertools.count(1)


def _validate_timeout_ms(timeout_ms: int) -> int:
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or timeout_ms < 0:
        raise ValueError("timeout_ms must be a non-negative integer")
    return timeout_ms


def _prepare_connect_target(target: Path | str, *, readonly: bool) -> tuple[str, bool]:
    if target == ":memory:":
        return ":memory:", False
    if isinstance(target, str):
        if readonly:
            parts = urlsplit(target)
            params = [p for p in parts.query.split("&") if p]
            if "mode=memory" not in params:
                filtered = [p for p in params if p not in {"mode=rw", "mode=rwc"}]
                extra = [] if "mode=ro" in params else ["mode=ro"]
                params = filtered + extra
                base = f"{parts.scheme}:{parts.path}" if parts.scheme else parts.path
                return f"{base}?{'&'.join(params)}", True
        return target, True
    resolved = target.resolve()
    if readonly:
        return f"{resolved.as_uri()}?mode=ro", True
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return str(resolved), False


def open_connection(
    db_path: DbPath | None = None,
    *,
    readonly: bool = False,
    timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    check_same_thread: bool = False,
) -> sqlite3.Connection:
    """Open a configured SQLite connection (WAL + FK for writes; mode=ro + query_only for reads)."""
    _validate_timeout_ms(timeout_ms)
    target = resolve_db_path(db_path)
    lock_key = _canonical_lock_key(target)
    conn_arg, use_uri = _prepare_connect_target(target, readonly=readonly)
    try:
        conn = sqlite3.connect(
            conn_arg,
            timeout=timeout_ms / 1000.0,
            isolation_level=None,
            uri=use_uri,
            check_same_thread=check_same_thread,
            factory=_NhConnection,
        )
    except sqlite3.OperationalError as exc:
        raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
    conn._nh_io_lock = threading.RLock()
    conn._nh_mem_lock = threading.RLock() if lock_key == ":memory:" else None
    conn._nh_lock_key = None if lock_key == ":memory:" else lock_key
    try:
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout = {timeout_ms}")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA query_only = ON" if readonly else "PRAGMA journal_mode = WAL")
        if not readonly:
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA temp_store = MEMORY")
    except sqlite3.OperationalError as exc:
        conn.close()
        raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def read_connection(
    db_path: DbPath | None = None,
    *,
    timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    check_same_thread: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a readonly SQLite connection without acquiring write locks."""
    conn = open_connection(db_path, readonly=True, timeout_ms=timeout_ms, check_same_thread=check_same_thread)
    try:
        yield conn
    finally:
        conn.close()


def _safe_rollback(conn: sqlite3.Connection) -> None:
    try:
        if conn.in_transaction:
            conn.rollback()
    except sqlite3.ProgrammingError:
        pass


@contextmanager
def _run_tx(conn: sqlite3.Connection, begin_sql: str, *, commit_on_exit: bool) -> Iterator[sqlite3.Connection]:
    try:
        conn.execute(begin_sql)
    except sqlite3.OperationalError as exc:
        raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
    try:
        yield conn
    except BaseException as exc:
        _safe_rollback(conn)
        if isinstance(exc, sqlite3.OperationalError) and not isinstance(exc, SqliteTxError):
            raise SqliteTxError(str(exc)) from exc
        raise
    if commit_on_exit and conn.in_transaction:
        try:
            conn.commit()
        except sqlite3.OperationalError as exc:
            _safe_rollback(conn)
            raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
    elif not commit_on_exit:
        _safe_rollback(conn)


@contextmanager
def read_transaction(
    db_path_or_conn: DbPath | sqlite3.Connection | None = None,
    *,
    timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    check_same_thread: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Yield a connection inside a consistent BEGIN DEFERRED read snapshot without committing."""
    _validate_timeout_ms(timeout_ms)
    if isinstance(db_path_or_conn, sqlite3.Connection):
        with _acquire_conn_locks(db_path_or_conn) as (_, io_lock):
            with io_lock:
                enter_read_tx(db_path_or_conn)
                try:
                    if db_path_or_conn.in_transaction:
                        yield db_path_or_conn
                    else:
                        with _run_tx(db_path_or_conn, "BEGIN DEFERRED", commit_on_exit=False):
                            yield db_path_or_conn
                finally:
                    exit_read_tx(db_path_or_conn)
        return
    with read_connection(db_path_or_conn, timeout_ms=timeout_ms, check_same_thread=check_same_thread) as conn:
        enter_read_tx(conn)
        try:
            with _run_tx(conn, "BEGIN DEFERRED", commit_on_exit=False):
                yield conn
        finally:
            exit_read_tx(conn)


@contextmanager
def transaction(
    db_path_or_conn: DbPath | sqlite3.Connection | None = None,
    *,
    timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    check_same_thread: bool = False,
) -> Iterator[sqlite3.Connection]:
    """Serialize writes via RLock and manage BEGIN IMMEDIATE / SAVEPOINT commit & rollback."""
    _validate_timeout_ms(timeout_ms)
    if isinstance(db_path_or_conn, sqlite3.Connection):
        conn = db_path_or_conn
        if is_in_read_tx(conn):
            raise SqliteTxError("Cannot start write transaction inside read_transaction")
        with _acquire_conn_locks(conn) as (db_lock, io_lock):
            with db_lock, io_lock:
                try:
                    row = conn.execute("PRAGMA query_only").fetchone()
                except sqlite3.Error as exc:
                    raise SqliteTxError("SQLite connection is closed or unusable") from exc
                if row is not None and int(row[0]) == 1:
                    raise SqliteTxError("Cannot start write transaction on a query_only connection")
                if conn.in_transaction:
                    sp = f"nh_sp_{next(_SAVEPOINT_SEQ)}"
                    try:
                        conn.execute(f"SAVEPOINT {sp}")
                    except sqlite3.OperationalError as exc:
                        raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
                    try:
                        yield conn
                    except BaseException as exc:
                        for sp_sql in (f"ROLLBACK TO SAVEPOINT {sp}", f"RELEASE SAVEPOINT {sp}"):
                            try:
                                conn.execute(sp_sql)
                            except sqlite3.Error:
                                pass
                        if isinstance(exc, sqlite3.OperationalError) and not isinstance(exc, SqliteTxError):
                            raise SqliteTxError(str(exc)) from exc
                        raise
                    try:
                        conn.execute(f"RELEASE SAVEPOINT {sp}")
                    except sqlite3.OperationalError as exc:
                        raise exc if isinstance(exc, SqliteTxError) else SqliteTxError(str(exc)) from exc
                else:
                    with _run_tx(conn, "BEGIN IMMEDIATE", commit_on_exit=True):
                        yield conn
        return
    with get_db_lock(db_path_or_conn):
        conn = open_connection(
            db_path_or_conn,
            readonly=False,
            timeout_ms=timeout_ms,
            check_same_thread=check_same_thread,
        )
        try:
            with _run_tx(conn, "BEGIN IMMEDIATE", commit_on_exit=True):
                yield conn
        finally:
            conn.close()
