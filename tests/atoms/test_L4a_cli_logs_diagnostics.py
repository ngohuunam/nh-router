"""Unit tests for L4a_cli/cli_logs_diagnostics."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    fetch_attempt_id_map,
    insert_diagnostic_events,
    insert_system_events,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_runtime import EXIT_AUTH, EXIT_NOT_FOUND, EXIT_OK, run_cli


def test_cli_logs_trace_diagnostics_and_system_ro_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "cli_diag.db"
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db))
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))

    # Missing DB file -> clean empty RO fallback without creating disk file
    rc_empty, env_empty = run_cli(["--json", "logs", "diagnostics"], emit=False)
    assert rc_empty == EXIT_OK and env_empty["data"]["total"] == 0 and not db.exists()

    rc_nf, env_nf = run_cli(["--json", "logs", "trace", "req-missing"], emit=False)
    assert rc_nf == EXIT_NOT_FOUND and env_nf["error"]["code"] == "LOG_NOT_FOUND"

    init_database(db)
    now = time.time()
    with transaction(db) as conn:
        pk = record_request_log(
            conn,
            {
                "request_id": "req-cli-d1", "trace_id": "trc-cli-d1", "timestamp": now - 5,
                "session_id": "s1", "turn_id": "t1", "outcome_category": "final_error",
                "status_code": 502, "final_error_class": "5xx", "warning_count": 1, "drift_count": 1,
            },
            attempts=[{"attempt_no": 1, "attempt_uid": "req-cli-d1:a1", "leg_id": "L1", "status_code": 502}],
        )
        amap = fetch_attempt_id_map(conn, pk)
        insert_diagnostic_events(
            conn,
            [{
                "ts_utc": utc_iso_ms(now - 4), "severity": "WARNING", "category": "response_drift",
                "event_code": "response_missing_container", "source": "pb",
                "request_id": "req-cli-d1", "trace_id": "trc-cli-d1", "attempt_no": 1,
                "message_redacted": "missing choices",
            }],
            request_log_id=pk,
            attempt_id_map=amap,
        )
        insert_system_events(
            conn,
            [{"ts_utc": utc_iso_ms(now - 3), "severity": "ERROR", "category": "lifecycle",
              "event_code": "NH_TRAY_CRASH", "component": "tray", "message_redacted": "oops"}],
        )

    rc_t, env_t = run_cli(["--json", "logs", "trace", "trc-cli-d1", "--min-severity", "WARNING"], emit=False)
    assert rc_t == EXIT_OK
    assert env_t["data"]["request"]["request_id"] == "req-cli-d1"
    assert len(env_t["data"]["diagnostics"]) == 1

    rc_d, env_d = run_cli(["--json", "logs", "diagnostics", "--code", "response_missing_container"], emit=False)
    assert rc_d == EXIT_OK and env_d["data"]["total"] == 1

    rc_s, env_s = run_cli(["--json", "logs", "system", "--component", "tray"], emit=False)
    assert rc_s == EXIT_OK and env_s["data"]["total"] == 1


def test_cli_logs_diagnostics_rbac_blocks_proxy_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(tmp_path / "rbac.db"))
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "proxy_client")
    rc, env = run_cli(["--json", "logs", "system"], emit=False)
    assert rc == EXIT_AUTH and env["error"]["code"] == "PERMISSION_DENIED"
