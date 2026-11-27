"""Unit tests for L4a_cli/cli_logs_sessions."""
from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_runtime import EXIT_OK, EXIT_VALIDATION, run_cli


def _prep(tmp_path: Path, monkeypatch) -> Path:
    db = tmp_path / "cli_sess.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-cli-sessions-key")
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {
            "id": "prov-c", "name": "CliProv", "prefix": "C", "base_url": "https://api.example.com",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 50, "allow_requests_per_turn": 48, "turn_limit_scope": "session",
        }, now=1.0)
        create_leg(conn, {"id": "C-1", "provider_id": "prov-c", "name": "C1", "model_id": "gpt-4o"}, now=1.0)
        record_request_log(conn, {
            "request_id": "cr-1", "session_id": "cs-1", "turn_id": "ct-1", "timestamp": 100.0,
            "provider_id": "prov-c", "leg_id": "C-1", "status_code": 200, "cost_vnd": 12.0,
        })
        record_request_log(conn, {
            "request_id": "cr-2", "session_id": "cs-1", "turn_id": "ct-2", "timestamp": 110.0,
            "provider_id": "prov-c", "leg_id": "C-1", "status_code": 200, "cost_vnd": 8.0,
        })
    return db


def test_cli_logs_sessions_drilldown_export_and_dashboard(tmp_path: Path, monkeypatch) -> None:
    _prep(tmp_path, monkeypatch)
    code, env = run_cli(["logs", "sessions", "--json"])
    assert code == EXIT_OK
    assert env["data"]["total"] == 1
    assert env["data"]["summary"]["total_cost_vnd"] == 20.0
    assert env["data"]["items"][0]["limit_usage"][0]["used"] == 2

    code, env = run_cli(["logs", "session-turns", "cs-1", "--json"])
    assert code == EXIT_OK
    drill = env["data"]
    assert drill["session_totals"]["turn_count"] == 2
    assert [t["turn_id"] for t in drill["items"]] == ["ct-2", "ct-1"]

    code, env = run_cli(["logs", "export", "--view", "sessions", "--format", "jsonl", "--json"])
    assert code == EXIT_OK
    exp = env["data"]
    assert exp["view"] == "sessions"
    assert "cs-1" in exp["content"]

    code, env = run_cli(["dashboard", "metrics", "--json"])
    assert code == EXIT_OK
    dash = env["data"]
    assert dash["live_activity"]["sessions"][0]["session_id"] == "cs-1"
    assert dash["live_activity"]["requests"][0]["session_id"] == "cs-1"
    assert dash["live_activity"]["requests"][0]["limit_usage"][0]["used"] == 2


def test_cli_logs_sessions_validation_errors(tmp_path: Path, monkeypatch) -> None:
    _prep(tmp_path, monkeypatch)
    code, _ = run_cli(["logs", "sessions", "--sort-by", "bogus", "--json"])
    assert code == EXIT_VALIDATION
    code, _ = run_cli(["logs", "sessions", "--min-session-requests", "0", "--json"])
    assert code == EXIT_VALIDATION
    code, _ = run_cli(["logs", "session-turns", "cs-1", "--offset", "-1", "--json"])
    assert code == EXIT_VALIDATION
