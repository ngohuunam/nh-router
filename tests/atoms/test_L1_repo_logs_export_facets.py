"""Unit tests for L1_persistence/repo_logs_export_facets."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events, insert_system_events
from app.atoms.L1_persistence.repo_logs_export_facets import (
    export_logs,
    iter_export_logs,
    query_log_facets,
    query_turn_requests,
)
from app.atoms.L1_persistence.repo_logs_tags_wallet import add_log_tag
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_query_log_facets_counts_outcomes_ignoring_outcome_filter_and_counters(tmp_path: Path) -> None:
    db = tmp_path / "facets.db"
    init_database(db)
    with transaction(db) as conn:
        pk1 = record_request_log(
            conn,
            {
                "request_id": "rf-1", "trace_id": "trc-1", "timestamp": 1000.0, "session_id": "s1", "turn_id": "t1",
                "client_id": "cli-a", "client_label": "Claude", "provider_id": "prov-a", "leg_id": "A-1",
                "model_id": "gpt-5", "template_id": "tpl-1", "template_name": "Main",
                "src_proto": "anthropic", "protocol": "openai_responses", "outcome_category": "recovered",
                "status_code": 200, "warning_count": 2, "drift_count": 1, "config_version": 3,
            },
            attempts=[
                {"attempt_no": 1, "leg_id": "A-0", "error_class": "turn_limit", "error_code": "turn_limit_reached", "status_code": 429},
                {"attempt_no": 2, "leg_id": "A-1", "script_action": "rc11_retry", "recovered": True, "status_code": 200},
            ],
        )
        record_request_log(
            conn,
            {
                "request_id": "rf-2", "trace_id": "trc-2", "timestamp": 1001.0, "session_id": "s1", "turn_id": "t1",
                "client_id": "cli-a", "client_label": "Claude", "provider_id": "prov-b", "leg_id": "B-1",
                "model_id": "claude-4", "template_id": "tpl-1", "template_name": "Main",
                "src_proto": "anthropic", "protocol": "anthropic", "outcome_category": "final_error",
                "status_code": 499, "final_error_class": "client_disconnected", "config_version": 3,
            },
        )
        insert_diagnostic_events(
            conn,
            [{"severity": "WARNING", "category": "stream_drift", "event_code": "sse_malformed_json",
              "source": "pb", "request_id": "rf-1", "trace_id": "trc-1"}],
            request_log_id=pk1,
        )
        add_log_tag(conn, "rf-1", "hotfix", target_type="request")

        facets = query_log_facets(conn, outcome="recovered")
    assert facets["total"] == 1
    out_map = {x["value"]: x["count"] for x in facets["outcomes"]}
    assert out_map == {"recovered": 1, "final_error": 1}
    assert facets["clients"] == [{"value": "cli-a", "label": "Claude", "count": 1}]
    assert facets["providers"] == [{"value": "prov-a", "count": 1}]
    assert facets["models"] == [{"value": "gpt-5", "count": 1}]
    assert facets["templates"] == [{"value": "tpl-1", "label": "Main", "count": 1}]
    assert facets["warning_codes"] == [{"value": "sse_malformed_json", "count": 1}]
    assert facets["tags"] == [{"value": "hotfix", "count": 1}]
    assert facets["src_protos"] == [{"value": "anthropic", "count": 1}]
    assert facets["dst_protos"] == [{"value": "openai_responses", "count": 1}]
    assert facets["config_versions"] == [{"value": "3", "count": 1}]
    assert facets["counters"] == {
        "has_failover": 1, "has_drift": 1, "has_warnings": 1,
        "has_turn_limit": 1, "has_rc11_recovery": 1, "protocol_bridged": 1, "disconnected": 0,
    }


def test_iter_export_logs_keyset_requests_and_turns_no_duplicates(tmp_path: Path) -> None:
    db = tmp_path / "exp_stream.db"
    init_database(db)
    with transaction(db) as conn:
        for i in range(60):
            record_request_log(
                conn,
                {"request_id": f"rs-{i:03d}", "session_id": f"s-{i // 2:02d}", "turn_id": "t1",
                 "timestamp": 2000.0 + (i // 3), "latency_ms": float(100 + i)},
            )
        chunks = list(iter_export_logs(conn, fmt="jsonl", view="requests", max_rows=55, batch_size=13))
        assert len(chunks) >= 4
        lines = "".join(chunks).splitlines()
        assert len(lines) == 55
        ids = [json.loads(ln)["request_id"] for ln in lines]
        assert len(set(ids)) == 55

        sorted_json = json.loads(export_logs(conn, fmt="json", view="requests", sort_by="latency_ms", sort_dir="asc", max_rows=5))
        assert [r["latency_ms"] for r in sorted_json] == [100.0, 101.0, 102.0, 103.0, 104.0]

        turn_rows = json.loads(export_logs(conn, fmt="json", view="turns", max_rows=20))
        assert len(turn_rows) == 20


def test_export_logs_diagnostics_and_system_views_csv_jsonl_json(tmp_path: Path) -> None:
    db = tmp_path / "exp_diag.db"
    init_database(db)
    with transaction(db) as conn:
        insert_diagnostic_events(
            conn,
            [
                {"ts_utc": utc_iso_ms(1000.0 + i), "severity": "WARNING", "category": "stream_drift",
                 "event_code": "sse_malformed_json", "source": "pb", "leg_id": "L1", "message_redacted": f"msg-{i}"}
                for i in range(5)
            ],
        )
        insert_system_events(
            conn,
            [{"ts_utc": utc_iso_ms(1010.0), "severity": "ERROR", "category": "lifecycle",
              "event_code": "NH_SYS_ERR", "component": "main", "message_redacted": "crash", "details": {"x": 1}}],
        )
        diag_jsonl = export_logs(conn, fmt="jsonl", view="diagnostics", leg_id="L1", q="msg-", max_rows=3).splitlines()
        assert len(diag_jsonl) == 3
        assert json.loads(diag_jsonl[0])["message_redacted"] == "msg-4"

        sys_json = json.loads(export_logs(conn, fmt="json", view="system", severity="ERROR"))
        assert len(sys_json) == 1 and sys_json[0]["details"] == {"x": 1}
        sys_csv = export_logs(conn, fmt="csv", view="system")
        assert "NH_SYS_ERR" in sys_csv


def test_query_turn_requests_with_filters_and_totals(tmp_path: Path) -> None:
    db = tmp_path / "turn_reqs.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {"request_id": "tr-1", "session_id": "s1", "turn_id": "t1", "timestamp": 100.0,
             "leg_id": "L1", "outcome_category": "success", "status_code": 200, "cost_vnd": 10.0},
        )
        record_request_log(
            conn,
            {"request_id": "tr-2", "session_id": "s1", "turn_id": "t1", "timestamp": 101.0,
             "leg_id": "L2", "outcome_category": "final_error", "final_error_class": "429", "status_code": 429, "cost_vnd": 5.0},
        )
        all_res = query_turn_requests(conn, "s1", "t1")
        assert all_res["turn_totals"]["cnt"] == 2 and all_res["turn_totals"]["cost_vnd"] == 15.0
        err_res = query_turn_requests(conn, "s1", "t1", outcome="final_error", error_class="429", leg_id="L2")
        assert err_res["turn_totals"]["cnt"] == 1
        assert [r["request_id"] for r in err_res["items"]] == ["tr-2"]


def test_export_logs_csv_formula_injection_and_invalid_args(tmp_path: Path) -> None:
    db = tmp_path / "exp_sec.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(conn, {"request_id": "r-sec", "timestamp": 100.0, "final_error_message": "=HYPERLINK()"})
        rows = list(csv.DictReader(io.StringIO(export_logs(conn, fmt="csv", view="requests"))))
        assert len(rows) == 1 and rows[0]["final_error_message"].startswith("'")
        assert export_logs(conn, fmt="json", view="requests", client_id="none") == "[]"
        assert export_logs(conn, fmt="csv", view="requests", client_id="none") == ""
        with pytest.raises(ValueError):
            export_logs(conn, fmt="xml", view="requests")
        with pytest.raises(ValueError):
            export_logs(conn, fmt="jsonl", view="invalid")
