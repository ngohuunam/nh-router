"""Unit tests for L1_persistence/repo_logs_sessions."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_metrics import export_logs, query_dashboard_metrics
from app.atoms.L1_persistence.repo_logs_sessions import (
    build_session_having,
    build_session_order_by,
    query_session_logs,
    query_session_turns,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def _seed_sessions_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-sessions-repo-key")
    db = tmp_path / "sessions.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {
            "id": "prov-x", "name": "Xingchi", "prefix": "X", "base_url": "https://api.example.com",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 105, "allow_requests_per_turn": 105, "turn_limit_scope": "session",
        }, now=1.0)
        create_leg(conn, {"id": "X-1", "provider_id": "prov-x", "name": "X1", "model_id": "gpt-4o",
                          "max_requests_per_turn": 20, "allow_requests_per_turn": 18, "turn_limit_scope": "turn"}, now=1.0)
        # Session s1: 2 turns, 3 requests (2 ok + 1 error)
        record_request_log(conn, {
            "request_id": "s1-r1", "session_id": "s1", "session_source": "header", "turn_id": "t1",
            "timestamp": 100.0, "client_id": "cli-a", "client_label": "Claude", "provider_id": "prov-x",
            "leg_id": "X-1", "src_proto": "anthropic", "protocol": "openai", "status_code": 200,
            "outcome_category": "success", "input_tokens": 1000, "cached_tokens": 500, "output_tokens": 100,
            "cost_vnd": 15.0, "latency_ms": 200.0,
        })
        record_request_log(conn, {
            "request_id": "s1-r2", "session_id": "s1", "session_source": "header", "turn_id": "t1",
            "timestamp": 110.0, "client_id": "cli-a", "client_label": "Claude", "provider_id": "prov-x",
            "leg_id": "X-1", "src_proto": "anthropic", "protocol": "openai", "status_code": 200,
            "outcome_category": "recovered", "input_tokens": 500, "cached_tokens": 250, "output_tokens": 50,
            "cost_vnd": 10.0, "latency_ms": 300.0,
        })
        record_request_log(conn, {
            "request_id": "s1-r3", "session_id": "s1", "session_source": "header", "turn_id": "t2",
            "timestamp": 120.0, "client_id": "cli-a", "client_label": "Claude", "provider_id": "prov-x",
            "leg_id": "X-1", "status_code": 502, "outcome_category": "final_error", "final_error_class": "5xx",
            "cost_vnd": 5.0, "latency_ms": 100.0,
        })
        # Session s2: 1 turn, 1 ok request
        record_request_log(conn, {
            "request_id": "s2-r1", "session_id": "s2", "session_source": "header", "turn_id": "t1",
            "timestamp": 200.0, "client_id": "cli-b", "client_label": "Codex", "provider_id": "prov-x",
            "leg_id": "X-1", "status_code": 200, "outcome_category": "success",
            "input_tokens": 200, "cached_tokens": 0, "output_tokens": 40, "cost_vnd": 2.0, "latency_ms": 50.0,
        })
        # Raw empty session_id row should be excluded from session queries
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category) "
            "VALUES ('empty-sid', 300.0, '', 't0', 'TEXT_TOOL', 'success')"
        )
    return db


def test_query_session_logs_summary_fields_and_empty_sid_excluded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _seed_sessions_db(tmp_path, monkeypatch)
    with transaction(db) as conn:
        res = query_session_logs(conn)
        assert res["total"] == 2
        assert [it["session_id"] for it in res["items"]] == ["s2", "s1"]
        assert res["summary"]["total_sessions"] == 2
        assert res["summary"]["total_turns"] == 3
        assert res["summary"]["total_requests"] == 4
        assert res["summary"]["total_cost_vnd"] == 32.0
        assert res["summary"]["avg_cost_per_session_vnd"] == 16.0

        s1 = res["items"][1]
        assert s1["turn_count"] == 2
        assert s1["request_count"] == 3
        assert s1["ok_request_count"] == 2
        assert s1["session_status"] == "error"
        assert s1["recovered_count"] == 1
        assert s1["providers"] == ["prov-x"]
        assert s1["legs"] == ["X-1"]
        # Session-scoped provider limit headlines the session row (2/105)
        assert s1["limit_usage"][0]["scope"] == "session"
        assert s1["limit_usage"][0]["used"] == 2 and s1["limit_usage"][0]["allow"] == 105
        assert s1["limit_usage"][1]["scope"] == "turn" and s1["limit_usage"][1]["used"] == 2


def test_session_scope_having_sorting_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _seed_sessions_db(tmp_path, monkeypatch)
    with transaction(db) as conn:
        req_scoped = query_session_logs(conn, outcome="final_error", session_scope="requests")
        assert req_scoped["total"] == 1
        assert req_scoped["items"][0]["request_count"] == 1 and req_scoped["items"][0]["cost_vnd"] == 5.0

        sess_scoped = query_session_logs(conn, outcome="final_error", session_scope="sessions")
        assert sess_scoped["total"] == 1
        assert sess_scoped["items"][0]["request_count"] == 3 and sess_scoped["items"][0]["cost_vnd"] == 30.0

        sorted_tc = query_session_logs(conn, sort_by="turn_count", sort_dir="desc", include_summary=False)
        assert sorted_tc["summary"] is None
        assert [it["session_id"] for it in sorted_tc["items"]] == ["s1", "s2"]

        heavy = query_session_logs(conn, min_session_requests=2, min_session_cost_vnd=20.0)
        assert [it["session_id"] for it in heavy["items"]] == ["s1"]

        with pytest.raises(ValueError):
            build_session_order_by("bad_col", "desc")
        with pytest.raises(ValueError):
            build_session_having(min_session_requests=0)
        with pytest.raises(ValueError):
            query_session_logs(conn, session_scope="bad")


def test_session_turns_drilldown_export_and_dashboard_live_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = _seed_sessions_db(tmp_path, monkeypatch)
    with transaction(db) as conn:
        drill = query_session_turns(conn, "s1")
        assert drill["session_totals"]["turn_count"] == 2
        assert drill["session_totals"]["request_count"] == 3
        assert [t["turn_id"] for t in drill["items"]] == ["t2", "t1"]
        assert drill["items"][0]["limit_usage"][0]["used"] == 2

        jsonl_raw = export_logs(conn, fmt="jsonl", view="sessions")
        rows_j = [json.loads(line) for line in jsonl_raw.strip().splitlines()]
        assert [r["session_id"] for r in rows_j] == ["s2", "s1"]
        assert rows_j[1]["limit_usage"][0]["used"] == 2

        csv_raw = export_logs(conn, fmt="csv", view="sessions")
        rows_c = list(csv.DictReader(io.StringIO(csv_raw)))
        assert len(rows_c) == 2 and rows_c[0]["session_id"] == "s2"

        dash = query_dashboard_metrics(conn, window_seconds=86400, now=250.0)
        live_reqs = dash["live_activity"]["requests"]
        s2_req = next(r for r in live_reqs if r["request_id"] == "s2-r1")
        assert s2_req["session_id"] == "s2"
        assert s2_req["limit_usage"][0]["allow"] in (18, 105)
        assert len(dash["live_activity"]["sessions"]) == 2
        assert dash["live_activity"]["sessions"][0]["session_id"] == "s2"
        s2_turn = next(t for t in dash["live_activity"]["turns"] if t["session_id"] == "s2")
        assert s2_turn["limit_usage"]
