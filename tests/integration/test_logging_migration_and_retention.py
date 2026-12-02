"""Integration tests for v0.4.0 DB migration, selective retention, size-cap WAL truncation, and nhctl diagnostics."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    get_db_file_sizes,
    get_request_diagnostics_bundle,
    insert_diagnostic_events,
    insert_system_events,
    query_diagnostic_events,
    query_system_events,
)
from app.atoms.L1_persistence.repo_logs_metrics import query_request_logs, record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_log_writer import run_wal_checkpoint_autocommit
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from app.cli.__main__ import main as cli_main
import app.main as app_main_mod
from app.main import _run_retention_pass, create_app

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
UI_DIST_DIR = ROOT_DIR / "ui" / "dist"


def test_legacy_db_migration_retention_size_cap_wal_and_nhctl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    db_path = tmp_path / "legacy_v040.db"
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DAEMON_FILE", str(tmp_path / "daemon.json"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "mig-ret-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)

    now = time.time()
    # 1. Seed a legacy pre-v0.4.0 database with unredacted legacy user_prompt and run migration
    legacy_db = tmp_path / "legacy_pre040.db"
    raw = sqlite3.connect(str(legacy_db))
    try:
        raw.execute(
            "CREATE TABLE request_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE NOT NULL, "
            "timestamp REAL NOT NULL, session_id TEXT NOT NULL, turn_id TEXT NOT NULL, "
            "client_id TEXT NOT NULL DEFAULT '', leg_id TEXT NOT NULL DEFAULT '', "
            "verification_status TEXT NOT NULL DEFAULT 'unverified', "
            "request_type TEXT NOT NULL, outcome_category TEXT NOT NULL, user_prompt TEXT NOT NULL DEFAULT '')"
        )
        raw.execute(
            "CREATE TABLE request_attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "request_log_id INTEGER NOT NULL, attempt_no INTEGER NOT NULL, leg_id TEXT NOT NULL, "
            "attempt_kind TEXT NOT NULL, timestamp REAL NOT NULL)"
        )
        raw.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category, user_prompt) "
            "VALUES ('req-legacy-5d', ?, 's-leg', 't-leg', 'TEXT_TOOL', 'success', 'LEGACY_SECRET_PROMPT')",
            (now - 5 * 86400.0,),
        )
        raw.commit()
    finally:
        raw.close()

    mig_res = init_database(legacy_db)
    assert mig_res.tables_count == 21
    assert "request_logs.trace_id" in mig_res.applied_migrations

    with read_connection(legacy_db) as rx:
        leg_row = rx.execute("SELECT trace_id, user_prompt FROM request_logs WHERE request_id = 'req-legacy-5d'").fetchone()
        assert leg_row["trace_id"] == "" and leg_row["user_prompt"] == ""
        assert rx.execute("SELECT version FROM schema_migrations").fetchone()["version"] == "0001_logging_v040"
        bnd_leg = get_request_diagnostics_bundle(rx, "req-legacy-5d")
        assert bnd_leg is not None and bnd_leg["request"]["request_id"] == "req-legacy-5d"

    # 2. Initialize full v0.4.0 DB for retention, size-cap, WAL checkpoint, and nhctl CLI checks
    init_database(db_path)

    # 3. Seed recent + expired rows across request_logs, diagnostic_events (DEBUG 7d vs 60d), and system_events (60d vs 180d)
    with transaction(db_path) as tx:
        record_request_log(tx, {"request_id": "req-old-75d", "timestamp": now - 75 * 86400.0, "session_id": "s1", "turn_id": "t1"})
        pk_keep = record_request_log(
            tx,
            {"request_id": "req-keep-5d", "trace_id": "trc-keep-5d", "timestamp": now - 5 * 86400.0,
             "session_id": "s2", "turn_id": "t2", "final_error_class": "429"},
            attempts=[{"attempt_no": 1, "attempt_uid": "req-keep-5d:a1", "leg_id": "L1", "status_code": 429}],
        )
        insert_diagnostic_events(
            tx,
            [
                {"ts_utc": utc_iso_ms(now - 10 * 86400.0), "severity": "DEBUG", "category": "request_coercion",
                 "event_code": "D_EXPIRED", "source": "pb"},
                {"ts_utc": utc_iso_ms(now - 2 * 86400.0), "severity": "DEBUG", "category": "request_coercion",
                 "event_code": "D_RECENT", "source": "pb", "request_id": "req-keep-5d", "trace_id": "trc-keep-5d", "attempt_no": 1},
                {"ts_utc": utc_iso_ms(now - 75 * 86400.0), "severity": "WARNING", "category": "response_drift",
                 "event_code": "W_EXPIRED", "source": "pb"},
                {"ts_utc": utc_iso_ms(now - 2 * 86400.0), "severity": "WARNING", "category": "response_drift",
                 "event_code": "W_RECENT", "source": "pb", "request_id": "req-keep-5d", "trace_id": "trc-keep-5d", "attempt_no": 1},
            ],
            request_log_id=pk_keep,
        )
        insert_system_events(
            tx,
            [
                {"ts_utc": utc_iso_ms(now - 200 * 86400.0), "severity": "INFO", "category": "lifecycle",
                 "event_code": "SYS_EXPIRED_200D", "component": "main"},
                {"ts_utc": utc_iso_ms(now - 75 * 86400.0), "severity": "INFO", "category": "control_audit",
                 "event_code": "AUDIT_KEPT_75D", "component": "http.client"},
                {"ts_utc": utc_iso_ms(now - 200 * 86400.0), "severity": "INFO", "category": "control_audit",
                 "event_code": "AUDIT_EXPIRED_200D", "component": "http.client"},
            ],
        )

    # 4. Run lifespan initial retention pass via FastAPI TestClient
    app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    try:
        with TestClient(app):
            for _ in range(40):
                with read_connection(db_path) as rx:
                    reqs = {r["request_id"] for r in query_request_logs(rx)["items"]}
                if "req-old-75d" not in reqs:
                    break
                time.sleep(0.05)

        with read_connection(db_path) as rx:
            reqs = {r["request_id"] for r in query_request_logs(rx)["items"]}
            assert reqs == {"req-keep-5d"}
            diag_codes = {d["event_code"] for d in query_diagnostic_events(rx)["items"]}
            assert diag_codes == {"D_RECENT", "W_RECENT"}
            sys_codes = {s["event_code"] for s in query_system_events(rx)["items"]}
            assert "SYS_EXPIRED_200D" not in sys_codes
            assert "AUDIT_EXPIRED_200D" not in sys_codes
            assert {"AUDIT_KEPT_75D", "NH_SYS_STARTUP", "NH_SYS_SHUTDOWN"} <= sys_codes
    finally:
        reset_bridge_pool()

    # 5. CLI trace BEFORE size-cap purge confirms req-keep-5d + diagnostics are queryable
    capsys.readouterr()
    assert cli_main(["--json", "logs", "trace", "trc-keep-5d"]) == 0
    trc_before = json.loads(capsys.readouterr().out)
    assert trc_before["ok"] is True and trc_before["data"]["request_id"] == "req-keep-5d"

    # 6. Size-cap enforcement + TRUNCATE WAL checkpoint pass deletes oldest rows (req-keep-5d) while keeping newest (req-cap-3)
    with transaction(db_path) as tx:
        for i in range(4):
            record_request_log(tx, {"request_id": f"req-cap-{i}", "timestamp": now - (40 - i)})

    calls = 0

    def _fake_sizes(path: Path | str) -> tuple[int, int]:
        nonlocal calls
        calls += 1
        return (2 * 1024 * 1024, 512) if calls == 1 else (1024, 0)

    monkeypatch.setattr(app_main_mod, "get_db_file_sizes", _fake_sizes)
    cap_out = _run_retention_pass(db_path, 60, 180, diag_debug_days=7, max_db_mb=1)
    assert cap_out.get("size_cap_deleted", 0) > 0
    monkeypatch.undo()
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "mig-ret-secret-key-0123456789abcd")

    chk = run_wal_checkpoint_autocommit(db_path, mode="TRUNCATE")
    assert len(chk) == 3 and chk[0] == 0
    db_b, wal_b = get_db_file_sizes(db_path)
    assert db_b > 0 and wal_b == 0

    # 7. Size-cap batch (1000) cleared all 5 request rows; verify CLI doctor, diagnostics, system, and purged trace return 3
    with read_connection(db_path) as rx:
        assert query_request_logs(rx)["total"] == 0
    for argv in (
        ["--json", "doctor"],
        ["--json", "logs", "diagnostics"],
        ["--json", "logs", "system"],
    ):
        capsys.readouterr()
        assert cli_main(argv) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True
    capsys.readouterr()
    assert cli_main(["--json", "logs", "trace", "req-cap-3"]) == 3
