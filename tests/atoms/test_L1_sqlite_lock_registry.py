"""Unit tests for L1_persistence/sqlite_lock_registry."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.atoms.L1_persistence.sqlite_lock_registry import (
    SqliteTxError,
    _acquire_conn_locks,
    _canonical_lock_key,
    _check_conn_open,
    get_db_lock,
    resolve_db_path,
)


def test_resolve_db_path_and_canonical_lock_keys(tmp_path: Path) -> None:
    assert resolve_db_path(":memory:") == ":memory:"
    assert resolve_db_path("file:memdb1?mode=memory&cache=shared") == "file:memdb1?mode=memory&cache=shared"
    with pytest.raises(ValueError):
        resolve_db_path("   ")

    db_file = tmp_path / "test.db"
    uri_ro = f"{db_file.resolve().as_uri()}?mode=ro"
    assert _canonical_lock_key(db_file) == _canonical_lock_key(uri_ro)
    assert get_db_lock(db_file) is get_db_lock(uri_ro)


def test_raw_conn_lock_acquisition_and_closed_conn_rejected() -> None:
    conn = sqlite3.connect(":memory:")
    _check_conn_open(conn)
    with _acquire_conn_locks(conn) as (db_lock, io_lock):
        assert db_lock is get_db_lock(conn)
        assert io_lock is not None
    conn.close()
    with pytest.raises(SqliteTxError):
        _check_conn_open(conn)
