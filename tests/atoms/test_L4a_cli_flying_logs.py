"""Read-only metadata contract for the floating logs adapter."""
from __future__ import annotations

import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_flying_logs import read_recent_logs
from app.atoms.L4a_cli.cli_flying_logs import atom


@pytest.fixture
def log_db(tmp_path: Path) -> Path:
    db = tmp_path / "logs # ü.db"
    init_database(db)
    with transaction(db) as conn:
        for i in range(20):
            record_request_log(conn, {
                "request_id": f"req-{i:02d}", "session_id": f"session-{i:02d}", "turn_id": f"turn-{i:02d}",
                "timestamp": 1700000000 + i * 60, "model_id": "test-model", "client_label": "test-client",
                "status_code": 200, "outcome_category": "success", "input_tokens": 100,
                "cached_tokens": 75, "output_tokens": 20,
            })
        conn.execute("UPDATE request_logs SET user_prompt='PRIVATE PROMPT', final_error_message='PRIVATE BODY'")
    return db


@pytest.mark.parametrize("tab,prefix", [("req", "req"), ("prompt", "turn"), ("session", "session")])
@pytest.mark.parametrize("limit", [5, 15])
def test_latest_rows_bounded_and_content_free(log_db: Path, tab: str, prefix: str, limit: int) -> None:
    rows = read_recent_logs(log_db, tab, limit)
    assert len(rows) == limit
    for n, row in enumerate(rows):
        assert set(row) == {"time", "summary", "detail", "status"}
        assert all(isinstance(value, str) for value in row.values())
        assert f"{prefix}-{19-n:02d}" in row["summary"]
        assert row["time"] == datetime.fromtimestamp(1700000000 + (19-n) * 60).strftime("%H:%M:%S")
        assert row["status"] == "ok"
        assert "PRIVATE" not in str(row)
        assert "cache" in row["detail"] and "75" in row["detail"]
        assert "test-client" in row["summary"]
    assert len(read_recent_logs(log_db)) == 15


@pytest.mark.parametrize("tab", ["prompt", "session"])
def test_aggregates_follow_latest_activity(log_db: Path, tab: str) -> None:
    with transaction(log_db) as conn:
        record_request_log(conn, {
            "request_id": "late", "session_id": "session-00", "turn_id": "turn-00",
            "timestamp": 1700005000, "status_code": 200, "outcome_category": "success",
        })
    rows = read_recent_logs(log_db, tab, 5)
    assert "00" in rows[0]["summary"]
    assert rows[0]["time"] == datetime.fromtimestamp(1700005000).strftime("%H:%M:%S")
    assert "2 req" in rows[0]["detail"]


@pytest.mark.parametrize("tab", ["req", "prompt", "session"])
def test_status_redaction_controls_and_length(log_db: Path, tab: str) -> None:
    secret = "sk-" + "a" * 32
    with transaction(log_db) as conn:
        conn.execute("UPDATE request_logs SET client_label=?, model_id=? WHERE request_id='req-19'",
                     (f"Client\n\x1b\u202e {secret}", "model\t" + "x" * 1000))
        conn.execute("UPDATE request_logs SET warning_count=1 WHERE request_id='req-19'")
        conn.execute("UPDATE request_logs SET status_code=503, outcome_category='final_error' WHERE request_id='req-18'")
        conn.execute("UPDATE request_logs SET status_code=499, outcome_category='final_error', final_error_class='client_disconnected' WHERE request_id='req-17'")
    rows = read_recent_logs(log_db, tab, 5)
    assert [r["status"] for r in rows[:3]] == ["warning", "error", "warning"]
    assert secret not in str(rows) and "[REDACTED]" in str(rows)
    assert all(len(value) <= 300 for row in rows for value in row.values())
    assert all(not unicodedata.category(c).startswith("C") for row in rows for value in row.values() for c in value)


@pytest.mark.parametrize("tab,limit", [("bad", 5), ("Req", 5), ("req", 0), ("req", 16),
                                       ("req", True), ("req", 5.0), ("req", "5")])
def test_invalid_arguments_never_create_db(tmp_path: Path, tab: str, limit: object) -> None:
    db = tmp_path / "missing.db"
    with pytest.raises(ValueError):
        read_recent_logs(db, tab, limit)
    assert not db.exists()


def test_missing_or_invalid_db_recoverable_without_creation(tmp_path: Path) -> None:
    db = tmp_path / "missing" / "new.db"
    with pytest.raises(OSError, match="Logs database unavailable"):
        read_recent_logs(db)
    assert not db.parent.exists()
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database")
    with pytest.raises(OSError, match="Logs database unavailable"):
        read_recent_logs(bad)
    assert bad.read_bytes() == b"not a database"


@pytest.mark.parametrize("tab,query_name", [("req", "query_request_logs"), ("prompt", "query_turn_logs"),
                                           ("session", "query_session_logs")])
def test_reuses_queries_readonly_no_summary(log_db: Path, monkeypatch: pytest.MonkeyPatch, tab: str, query_name: str) -> None:
    original = getattr(atom, query_name)
    calls = []
    before = log_db.read_bytes()

    def checked(conn: sqlite3.Connection, **kwargs: object) -> dict:
        assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("CREATE TABLE forbidden (x)")
        calls.append(kwargs)
        return original(conn, **kwargs)

    monkeypatch.setattr(atom, query_name, checked)
    assert len(read_recent_logs(log_db, tab, 5)) == 5
    assert calls == [{"page": 1, "page_size": 5, "sort_by": "timestamp", "sort_dir": "desc", "include_summary": False}]
    assert log_db.read_bytes() == before


@pytest.mark.parametrize("tab", ["prompt", "session"])
def test_mixed_disconnect_and_true_error_stays_error(log_db: Path, tab: str) -> None:
    with transaction(log_db) as conn:
        conn.execute("UPDATE request_logs SET status_code=499, outcome_category='final_error', "
                     "final_error_class='client_disconnected' WHERE request_id='req-19'")
        record_request_log(conn, {
            "request_id": "true-error", "session_id": "session-19", "turn_id": "turn-19",
            "timestamp": 1700005000, "status_code": 503, "outcome_category": "final_error",
        })
    assert read_recent_logs(log_db, tab, 5)[0]["status"] == "error"


def test_query_deadline_is_recoverable(log_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ticks = iter([0.0, 3.0])
    monkeypatch.setattr(atom, "monotonic", lambda: next(ticks), raising=False)

    def slow_query(conn: sqlite3.Connection, **kwargs: object) -> dict:
        conn.execute("WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<100000) SELECT SUM(x) FROM n").fetchone()
        return {"items": []}

    monkeypatch.setattr(atom, "query_request_logs", slow_query)
    with pytest.raises(OSError, match="Logs database unavailable"):
        read_recent_logs(log_db)


def test_empty_database(tmp_path: Path) -> None:
    db = tmp_path / "empty.db"
    init_database(db)
    assert all(read_recent_logs(db, tab) == [] for tab in ("req", "prompt", "session"))
