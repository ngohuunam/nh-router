"""[ATOM] L1_persistence/sqlite_lock_registry — Canonical SQLite lock keys and RLock serialization registry
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: DbPath | sqlite3.Connection | None -> Outputs: Path | str | threading.RLock
"""
from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeAlias
from urllib.parse import unquote, urlsplit

from app.config import get_settings

DEFAULT_BUSY_TIMEOUT_MS: int = 5000
DbPath: TypeAlias = Path | str | os.PathLike[str]
_LOCKS_GUARD = threading.Lock()
_DB_LOCKS: dict[str, threading.RLock] = {}
_ACTIVE_RAW_LOCKS: dict[int, list[Any]] = {}
_READ_TX_DEPTH: dict[int, int] = {}


class SqliteTxError(sqlite3.OperationalError):
    """Raised on invalid SQLite connection state or readonly write-transaction attempts."""


class _NhConnection(sqlite3.Connection):
    _nh_io_lock: threading.RLock
    _nh_lock_key: str | None
    _nh_mem_lock: threading.RLock | None


def resolve_db_path(db_path: DbPath | None = None) -> Path | str:
    """Resolve explicit db_path or dynamically read get_settings().db_path."""
    if db_path is None:
        return get_settings().db_path
    if isinstance(db_path, str):
        stripped = db_path.strip()
        if not stripped:
            raise ValueError("db_path must not be empty")
        if stripped == ":memory:" or stripped.startswith("file:"):
            return stripped
        return Path(db_path)
    if isinstance(db_path, os.PathLike):
        raw = os.fspath(db_path)
        text = raw.decode() if isinstance(raw, bytes) else raw
        if not text.strip():
            raise ValueError("db_path must not be empty")
        return Path(text)
    raise ValueError(f"Unsupported db_path type: {type(db_path).__name__}")


def _normalize_uri_lock_key(uri: str) -> str:
    parts = urlsplit(uri)
    params = [p for p in parts.query.split("&") if p and p not in {"mode=ro", "mode=rw", "mode=rwc"}]
    is_local_file = (
        parts.scheme == "file"
        and "mode=memory" not in params
        and parts.netloc in {"", "localhost"}
        and parts.path
    )
    if is_local_file:
        raw_path = unquote(parts.path)
        if os.name == "nt" and len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
            raw_path = raw_path[1:]
        return os.path.normcase(str(Path(raw_path).resolve()))
    base = f"{parts.scheme}:{parts.path}" if parts.scheme else parts.path
    return f"{base}?{'&'.join(params)}" if params else base


def _inspect_raw_conn_key(conn: sqlite3.Connection) -> str:
    try:
        rows = conn.execute("PRAGMA database_list").fetchall()
    except sqlite3.Error as exc:
        raise SqliteTxError("SQLite connection is closed or unusable") from exc
    file_path = next((row[2] or "" for row in rows if row[1] == "main"), "")
    return os.path.normcase(str(Path(file_path).resolve())) if file_path else f"conn:{id(conn)}"


def _canonical_lock_key(db_path: DbPath | None) -> str:
    target = resolve_db_path(db_path)
    if target == ":memory:":
        return ":memory:"
    if isinstance(target, str):
        return _normalize_uri_lock_key(target)
    return os.path.normcase(str(target.resolve()))


def _check_conn_open(conn: sqlite3.Connection) -> None:
    try:
        _ = conn.in_transaction
    except sqlite3.Error as exc:
        raise SqliteTxError("SQLite connection is closed or unusable") from exc


def canonical_db_key(db_path_or_conn: DbPath | sqlite3.Connection | None) -> str:
    """Return canonical cache/lock key for a DbPath or sqlite3.Connection."""
    if db_path_or_conn is None:
        return ":none:"
    if isinstance(db_path_or_conn, _NhConnection):
        _check_conn_open(db_path_or_conn)
        return db_path_or_conn._nh_lock_key or f"conn:{id(db_path_or_conn)}"
    if isinstance(db_path_or_conn, sqlite3.Connection):
        _check_conn_open(db_path_or_conn)
        return _inspect_raw_conn_key(db_path_or_conn)
    return _canonical_lock_key(db_path_or_conn)


def enter_read_tx(conn: sqlite3.Connection) -> None:
    cid = id(conn)
    with _LOCKS_GUARD:
        _READ_TX_DEPTH[cid] = _READ_TX_DEPTH.get(cid, 0) + 1


def exit_read_tx(conn: sqlite3.Connection) -> None:
    cid = id(conn)
    with _LOCKS_GUARD:
        cur = _READ_TX_DEPTH.get(cid, 0) - 1
        if cur > 0:
            _READ_TX_DEPTH[cid] = cur
        else:
            _READ_TX_DEPTH.pop(cid, None)


def is_in_read_tx(conn: sqlite3.Connection) -> bool:
    with _LOCKS_GUARD:
        return _READ_TX_DEPTH.get(id(conn), 0) > 0


@contextmanager
def _acquire_conn_locks(conn: sqlite3.Connection) -> Iterator[tuple[threading.RLock, threading.RLock]]:
    _check_conn_open(conn)
    if isinstance(conn, _NhConnection):
        with _LOCKS_GUARD:
            if conn._nh_mem_lock is not None:
                db_lock = conn._nh_mem_lock
            else:
                db_lock = _DB_LOCKS.setdefault(conn._nh_lock_key or ":memory:", threading.RLock())
        yield db_lock, conn._nh_io_lock
        return
    cid = id(conn)
    with _LOCKS_GUARD:
        entry = _ACTIVE_RAW_LOCKS.get(cid)
    raw_key = _inspect_raw_conn_key(conn) if entry is None else None
    with _LOCKS_GUARD:
        entry = _ACTIVE_RAW_LOCKS.get(cid)
        if entry is None:
            assert raw_key is not None
            entry = [_DB_LOCKS.setdefault(raw_key, threading.RLock()), threading.RLock(), 0]
            _ACTIVE_RAW_LOCKS[cid] = entry
        entry[2] += 1
        db_lock, io_lock = entry[0], entry[1]
    try:
        yield db_lock, io_lock
    finally:
        with _LOCKS_GUARD:
            entry[2] -= 1
            if entry[2] <= 0:
                _ACTIVE_RAW_LOCKS.pop(cid, None)


def get_db_lock(db_path_or_conn: DbPath | sqlite3.Connection | None = None) -> threading.RLock:
    """Return the process-wide reentrant lock for a canonical database path or connection."""
    if isinstance(db_path_or_conn, _NhConnection):
        _check_conn_open(db_path_or_conn)
        if db_path_or_conn._nh_mem_lock is not None:
            return db_path_or_conn._nh_mem_lock
        with _LOCKS_GUARD:
            return _DB_LOCKS.setdefault(db_path_or_conn._nh_lock_key or ":memory:", threading.RLock())
    if isinstance(db_path_or_conn, sqlite3.Connection):
        _check_conn_open(db_path_or_conn)
        with _LOCKS_GUARD:
            entry = _ACTIVE_RAW_LOCKS.get(id(db_path_or_conn))
            if entry is not None:
                return entry[0]
        raw_key = _inspect_raw_conn_key(db_path_or_conn)
        with _LOCKS_GUARD:
            return _DB_LOCKS.setdefault(raw_key, threading.RLock())
    key = _canonical_lock_key(db_path_or_conn)
    with _LOCKS_GUARD:
        return _DB_LOCKS.setdefault(key, threading.RLock())
