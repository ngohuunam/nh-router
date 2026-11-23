"""Unit tests for L1_persistence/repo_logs_query."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_logs_query import (
    export_logs,
    get_request_detail,
    get_turn_requests,
    query_request_logs,
    query_turn_logs,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_query_request_and_turn_logs_and_gate_blocked_alias(tmp_path: Path) -> None:
    db = tmp_path / "lquery.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {
                "request_id": "r1",
                "session_id": "s1",
                "turn_id": "t1",
                "timestamp": 100.0,
                "input_tokens": 100,
                "cached_tokens": 50,
                "output_tokens": 20,
                "outcome_category": "gate_blocked_all",
                "status_code": 503,
            },
            attempts=[{"leg_id": "L-1", "attempt_kind": "gate_blocked"}],
        )
        res = query_request_logs(conn, outcome="gate_blocked_only")
        assert res["total"] == 1
        assert res["items"][0]["cache_pct"] == 50.0
        t_res = query_turn_logs(conn, cache_status="hit")
        assert t_res["total"] == 1
        assert t_res["items"][0]["turn_status"] == "error"
        detail = get_request_detail(conn, "r1")
        assert detail is not None and len(detail["attempts"]) == 1
        turn_reqs = get_turn_requests(conn, "s1", "t1")
        assert turn_reqs["turn_totals"]["cnt"] == 1
        assert turn_reqs["items"][0]["cache_pct"] == 50.0


def test_export_logs_formats_and_validation(tmp_path: Path) -> None:
    db = tmp_path / "lexport.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(conn, {"request_id": "r2", "timestamp": 200.0})
        data = json.loads(export_logs(conn, fmt="json", view="requests"))
        assert len(data) == 1
        assert "r2" in export_logs(conn, fmt="csv", view="requests")
        with pytest.raises(ValueError):
            export_logs(conn, fmt="xml")


def test_m7_r2_imp9_csv_formula_injection_neutralized(tmp_path: Path) -> None:
    import csv
    import io

    db = tmp_path / "lexport_csv.db"
    init_database(db)
    with transaction(db) as conn:
        for idx, prefix in enumerate(("=CMD()", "+SUM(1,2)", "-1+1", "@SUM(1)", "\tcmd", "\rcmd")):
            record_request_log(
                conn,
                {
                    "request_id": f"req-csv-{idx}",
                    "timestamp": 200.0 + idx,
                    "user_prompt": prefix,
                    "final_error_message": f"{prefix}err",
                },
            )
        csv_text = export_logs(conn, fmt="csv", view="requests")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(rows) == 6
        for r in rows:
            assert r["user_prompt"].startswith("'")
            assert r["final_error_message"].startswith("'")
            assert r["predicted_cached_tokens"] == "-1"
