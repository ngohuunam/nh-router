"""Tests for L1_persistence/sqlite_tx (Atom #4)."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest

from app.atoms.L1_persistence.sqlite_tx import (
    DEFAULT_BUSY_TIMEOUT_MS,
    SqliteTxError,
    get_db_lock,
    open_connection,
    read_connection,
    read_transaction,
    resolve_db_path,
    transaction,
)


def test_open_connection_creates_parents_and_wal_pragmas(tmp_path: Path) -> None:
    db_file = tmp_path / "nested dir" / "sub" / "nh router.db"
    conn = open_connection(db_file)
    try:
        assert db_file.parent.is_dir()
        assert conn.row_factory is sqlite3.Row
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1
        assert conn.execute("PRAGMA temp_store").fetchone()[0] == 2
        assert conn.execute("PRAGMA query_only").fetchone()[0] == 0

        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT NOT NULL)")
        conn.execute("INSERT INTO items (label) VALUES (?)", ("alpha",))
        row = conn.execute("SELECT id, label FROM items").fetchone()
        assert row["label"] == "alpha"
    finally:
        conn.close()


def test_dynamic_settings_db_path_and_env_aliases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_one = tmp_path / "one.db"
    db_two = tmp_path / "two.db"

    monkeypatch.setenv("NH_ROUTER_DB", str(db_one))
    assert resolve_db_path() == db_one
    with transaction() as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t (v) VALUES ('one')")

    monkeypatch.delenv("NH_ROUTER_DB", raising=False)
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_two))
    assert resolve_db_path() == db_two
    with transaction() as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t (v) VALUES ('two')")

    with read_connection() as rconn:
        assert rconn.execute("SELECT v FROM t").fetchone()["v"] == "two"

    monkeypatch.setenv("NH_ROUTER_DB", str(db_one))
    with read_connection() as rconn:
        assert rconn.execute("SELECT v FROM t").fetchone()["v"] == "one"


def test_readonly_open_and_read_connection_on_wal_and_non_wal_dbs(tmp_path: Path) -> None:
    missing_db = tmp_path / "nonexistent" / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        with read_connection(missing_db):
            pass
    assert not missing_db.parent.exists()

    legacy_db = tmp_path / "legacy delete mode.db"
    raw = sqlite3.connect(str(legacy_db))
    try:
        raw.execute("PRAGMA journal_mode = DELETE")
        raw.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v INTEGER)")
        raw.execute("INSERT INTO kv VALUES ('a', 42)")
        raw.commit()
    finally:
        raw.close()

    with read_connection(legacy_db) as rconn:
        assert rconn.execute("PRAGMA query_only").fetchone()[0] == 1
        assert rconn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert rconn.execute("SELECT v FROM kv WHERE k = 'a'").fetchone()["v"] == 42
        with pytest.raises(sqlite3.OperationalError):
            rconn.execute("INSERT INTO kv VALUES ('b', 99)")

    wal_db = tmp_path / "wal.db"
    with transaction(wal_db) as wconn:
        wconn.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v INTEGER)")
        wconn.execute("INSERT INTO kv VALUES ('w', 7)")
    with read_connection(wal_db) as rconn:
        assert rconn.execute("PRAGMA query_only").fetchone()[0] == 1
        assert rconn.execute("SELECT v FROM kv WHERE k = 'w'").fetchone()["v"] == 7


def test_memory_and_shared_uri_connections() -> None:
    assert resolve_db_path(":memory:") == ":memory:"
    uri = "file:nh_sqlite_tx_shared?mode=memory&cache=shared"
    assert resolve_db_path(uri) == uri

    keeper = open_connection(uri)
    try:
        with transaction(uri) as wconn:
            wconn.execute("CREATE TABLE mem_items (x INTEGER)")
            wconn.execute("INSERT INTO mem_items VALUES (123)")
        with read_connection(uri) as rconn:
            assert rconn.execute("PRAGMA query_only").fetchone()[0] == 1
            assert rconn.execute("SELECT x FROM mem_items").fetchone()[0] == 123
            with pytest.raises(sqlite3.OperationalError):
                rconn.execute("INSERT INTO mem_items VALUES (456)")
    finally:
        keeper.close()

    mem_conn = open_connection(":memory:")
    try:
        mem_conn.execute("CREATE TABLE m (v TEXT)")
        mem_conn.execute("INSERT INTO m VALUES ('ok')")
        assert mem_conn.execute("SELECT v FROM m").fetchone()[0] == "ok"
    finally:
        mem_conn.close()


def test_invalid_inputs_raise_value_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        resolve_db_path("")
    with pytest.raises(ValueError):
        resolve_db_path("   ")
    with pytest.raises(ValueError):
        open_connection(tmp_path / "bad.db", timeout_ms=-1)
    with pytest.raises(ValueError):
        open_connection(tmp_path / "bad.db", timeout_ms=True)


def test_transaction_commit_and_rollback_on_exception_and_fk_violation(tmp_path: Path) -> None:
    db_file = tmp_path / "tx.db"
    with transaction(db_file) as conn:
        conn.execute("CREATE TABLE parents (id TEXT PRIMARY KEY)")
        conn.execute(
            "CREATE TABLE children (id TEXT PRIMARY KEY, parent_id TEXT NOT NULL REFERENCES parents(id))"
        )
        conn.execute("INSERT INTO parents VALUES ('p1')")

    with pytest.raises(RuntimeError):
        with transaction(db_file) as conn:
            conn.execute("INSERT INTO parents VALUES ('p2')")
            raise RuntimeError("boom")

    class _CancelLike(BaseException):
        pass

    with pytest.raises(_CancelLike):
        with transaction(db_file) as conn:
            conn.execute("INSERT INTO parents VALUES ('p3')")
            raise _CancelLike("cancelled")

    with pytest.raises(sqlite3.IntegrityError):
        with transaction(db_file) as conn:
            conn.execute("INSERT INTO parents VALUES ('p4')")
            conn.execute("INSERT INTO children VALUES ('c1', 'missing-parent')")

    with read_connection(db_file) as rconn:
        rows = [r["id"] for r in rconn.execute("SELECT id FROM parents ORDER BY id").fetchall()]
        assert rows == ["p1"]


def test_transaction_existing_connection_and_savepoint_nesting(tmp_path: Path) -> None:
    db_file = tmp_path / "nested.db"
    conn = open_connection(db_file)
    try:
        conn.execute("CREATE TABLE log (msg TEXT)")
        with transaction(conn) as outer:
            assert outer is conn
            outer.execute("INSERT INTO log VALUES ('outer-1')")
            with pytest.raises(ValueError):
                with transaction(conn) as inner:
                    inner.execute("INSERT INTO log VALUES ('inner-fail')")
                    raise ValueError("inner aborted")
            with transaction(conn) as inner_ok:
                inner_ok.execute("INSERT INTO log VALUES ('inner-ok')")
            assert conn.in_transaction is True

        assert conn.in_transaction is False
        msgs = [r["msg"] for r in conn.execute("SELECT msg FROM log ORDER BY rowid").fetchall()]
        assert msgs == ["outer-1", "inner-ok"]

        with pytest.raises(RuntimeError):
            with transaction(conn) as outer2:
                outer2.execute("INSERT INTO log VALUES ('outer2')")
                with transaction(conn) as inner2:
                    inner2.execute("INSERT INTO log VALUES ('inner2')")
                raise RuntimeError("outer2 aborted")
        msgs_after = [r["msg"] for r in conn.execute("SELECT msg FROM log ORDER BY rowid").fetchall()]
        assert msgs_after == ["outer-1", "inner-ok"]
    finally:
        conn.close()

    with pytest.raises(SqliteTxError):
        with transaction(conn):
            pass

    ro_conn = open_connection(db_file, readonly=True)
    try:
        with pytest.raises(SqliteTxError):
            with transaction(ro_conn):
                pass
    finally:
        ro_conn.close()


def test_concurrent_threads_and_rlock_normalization(tmp_path: Path) -> None:
    db_a = tmp_path / "Sub" / "conc.db"
    db_b = tmp_path / "Sub" / "other.db"
    with transaction(db_a) as conn:
        conn.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, val INTEGER NOT NULL)")
        conn.execute("INSERT INTO counter (id, val) VALUES (1, 0)")

    lock_path = get_db_lock(db_a)
    lock_str = get_db_lock(str(db_a))
    lock_case = get_db_lock(str(db_a).upper())
    assert lock_path is lock_str
    assert lock_path is lock_case
    assert get_db_lock(db_b) is not lock_path

    conn_a = open_connection(db_a)
    try:
        assert get_db_lock(conn_a) is lock_path
    finally:
        conn_a.close()

    errors: list[BaseException] = []
    barrier = threading.Barrier(8)

    def _worker() -> None:
        try:
            barrier.wait(timeout=5)
            for _ in range(10):
                with transaction(db_a) as c:
                    cur = c.execute("SELECT val FROM counter WHERE id = 1").fetchone()["val"]
                    c.execute("UPDATE counter SET val = ? WHERE id = 1", (cur + 1,))
        except BaseException as exc:  # pragma: no cover - captured for assertion
            errors.append(exc)

    threads = [threading.Thread(target=_worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert not errors
    with read_connection(db_a) as rconn:
        assert rconn.execute("SELECT val FROM counter WHERE id = 1").fetchone()["val"] == 80


def test_open_connection_closes_handle_on_base_exception_during_pragma(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Cancelled(BaseException):
        pass

    closed_flags: list[bool] = []
    real_connect = sqlite3.connect

    class _FailPragmaConn(sqlite3.Connection):
        def execute(self, sql: str, parameters: tuple[object, ...] = ()) -> sqlite3.Cursor:
            if "journal_mode" in sql:
                raise _Cancelled("cancelled during WAL pragma")
            return super().execute(sql, parameters)

        def close(self) -> None:
            closed_flags.append(True)
            super().close()

    def _fake_connect(*args: object, **kwargs: object) -> sqlite3.Connection:
        kwargs["factory"] = _FailPragmaConn
        return real_connect(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(sqlite3, "connect", _fake_connect)
    with pytest.raises(_Cancelled):
        open_connection(tmp_path / "cancel.db")
    assert closed_flags == [True]


def test_shared_connection_concurrent_transactions_across_threads(tmp_path: Path) -> None:
    db_file = tmp_path / "shared_conn.db"
    shared_conn = open_connection(db_file, check_same_thread=False)
    try:
        shared_conn.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, val INTEGER NOT NULL)")
        shared_conn.execute("INSERT INTO counter (id, val) VALUES (1, 0)")

        errors: list[BaseException] = []
        barrier = threading.Barrier(8)

        def _worker() -> None:
            try:
                barrier.wait(timeout=5)
                for _ in range(10):
                    with transaction(shared_conn) as c:
                        cur = c.execute("SELECT val FROM counter WHERE id = 1").fetchone()["val"]
                        c.execute("UPDATE counter SET val = ? WHERE id = 1", (cur + 1,))
            except BaseException as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        assert not errors
        assert shared_conn.execute("SELECT val FROM counter WHERE id = 1").fetchone()["val"] == 80
    finally:
        shared_conn.close()


def test_read_transaction_snapshot_uri_normalization_and_memory_no_leak(tmp_path: Path) -> None:
    db_file = tmp_path / "weird # % dir" / "my db.sqlite"
    with transaction(db_file) as conn:
        conn.execute("CREATE TABLE items (k TEXT PRIMARY KEY, v INTEGER NOT NULL)")
        conn.execute("INSERT INTO items VALUES ('a', 1)")

    uri = db_file.resolve().as_uri()
    assert get_db_lock(db_file) is get_db_lock(uri)
    assert get_db_lock(db_file) is get_db_lock(f"{uri}?mode=ro")

    ro_uri_conn = open_connection(f"{uri}?mode=rw", readonly=True)
    try:
        assert ro_uri_conn.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(SqliteTxError):
            with transaction(ro_uri_conn):
                pass
    finally:
        ro_uri_conn.close()

    with read_transaction(db_file) as rtx:
        assert rtx.in_transaction is True
        assert rtx.execute("SELECT v FROM items WHERE k = 'a'").fetchone()["v"] == 1
        with transaction(db_file) as wconn:
            wconn.execute("UPDATE items SET v = 2 WHERE k = 'a'")
        # Snapshot isolation: read_transaction still sees v=1 until exit
        assert rtx.execute("SELECT v FROM items WHERE k = 'a'").fetchone()["v"] == 1

    # Idle existing connection enters DEFERRED and rolls back cleanly even on 0-table OperationalError
    empty_db = tmp_path / "empty_zero_tables.db"
    open_connection(empty_db).close()
    idle_conn = open_connection(empty_db, readonly=True)
    try:
        with read_transaction(idle_conn) as rconn:
            assert rconn.in_transaction is True
            with pytest.raises(sqlite3.OperationalError):
                rconn.execute("SELECT * FROM missing_table")
        assert idle_conn.in_transaction is False
    finally:
        idle_conn.close()

    # Active write transaction is preserved when read_transaction(conn) is nested
    with transaction(db_file) as wconn:
        wconn.execute("UPDATE items SET v = 3 WHERE k = 'a'")
        with read_transaction(wconn) as nested:
            assert nested is wconn
            assert nested.execute("SELECT v FROM items WHERE k = 'a'").fetchone()["v"] == 3
        assert wconn.in_transaction is True
    with read_transaction(db_file) as verify_conn:
        assert verify_conn.execute("SELECT v FROM items WHERE k = 'a'").fetchone()["v"] == 3

    from app.atoms.L1_persistence.sqlite_tx import atom as sqlite_tx_atom

    locks_before = len(sqlite_tx_atom._DB_LOCKS)
    for _ in range(5):
        mc = open_connection(":memory:")
        with transaction(mc):
            mc.execute("CREATE TABLE m (x INT)")
        mc.close()
    assert len(sqlite_tx_atom._DB_LOCKS) == locks_before


def test_m7_r2_bug6_operational_error_wrapped_into_sqlite_tx_error(tmp_path: Path) -> None:
    db_file = tmp_path / "lock_wrap.db"
    conn = open_connection(db_file)
    try:
        with pytest.raises(SqliteTxError):
            with transaction(conn):
                raise sqlite3.OperationalError("database is locked")
    finally:
        conn.close()
