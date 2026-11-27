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


def test_extended_log_filters_on_requests_turns_and_export(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events

    db = tmp_path / "lquery_ext.db"
    init_database(db)
    with transaction(db) as conn:
        pk1 = record_request_log(
            conn,
            {
                "request_id": "rx1", "trace_id": "trc-x1", "session_id": "s1", "turn_id": "t1",
                "timestamp": 100.0, "outcome_category": "recovered", "final_error_class": "429",
            },
            attempts=[{"attempt_no": 1, "leg_id": "L1", "error_class": "429"}],
        )
        record_request_log(
            conn,
            {
                "request_id": "rx2", "trace_id": "trc-x2", "session_id": "s1", "turn_id": "t2",
                "timestamp": 50.0, "outcome_category": "success",
            },
        )
        insert_diagnostic_events(
            conn,
            [{"severity": "WARNING", "category": "stream_drift", "event_code": "sse_malformed_json",
              "source": "pb", "request_id": "rx1", "trace_id": "trc-x1"}],
            request_log_id=pk1,
        )
        assert query_request_logs(conn, trace_id="trc-x1")["total"] == 1
        assert query_request_logs(conn, error_class="429")["total"] == 1
        assert query_request_logs(conn, warning_code="sse_malformed_json")["total"] == 1
        assert query_request_logs(conn, since_ts=80.0)["total"] == 1
        assert query_turn_logs(conn, trace_id="trc-x1", error_class="429", warning_code="sse_malformed_json",
                               since_ts=80.0)["total"] == 1
        assert "rx1" in export_logs(conn, fmt="jsonl", view="requests", trace_id="trc-x1")


def test_query_turn_logs_returns_enriched_types_proto_drift_and_error_stages(tmp_path: Path) -> None:
    db = tmp_path / "lquery_turns_rich.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {
                "request_id": "rt-1", "session_id": "s-rich", "turn_id": "turn-rich", "timestamp": 100.0,
                "request_type": "VISION", "src_proto": "openai", "protocol": "gemini_v1beta",
                "warning_count": 1, "drift_count": 2, "outcome_category": "final_error",
                "final_error_class": "timeout", "status_code": 504, "input_tokens": 100, "cached_tokens": 20, "output_tokens": 10,
            },
        )
        record_request_log(
            conn,
            {
                "request_id": "rt-2", "session_id": "s-rich", "turn_id": "turn-rich", "timestamp": 101.0,
                "request_type": "TEXT_TOOL", "src_proto": "openai", "protocol": "gemini_v1beta",
                "outcome_category": "gate_blocked_all", "status_code": 503,
            },
        )
        res = query_turn_logs(conn)
    assert res["total"] == 1
    item = res["items"][0]
    assert set(item["request_types"]) == {"VISION", "TEXT_TOOL"}
    assert item["src_proto"] == "openai"
    assert item["protocol"] == "gemini_v1beta"
    assert item["warning_count"] >= 1
    assert item["drift_count"] >= 2
    assert "timeout" in item["error_classes"]
    assert item["gate_blocked_count"] == 1
    assert item["turn_status"] == "error"


def test_export_logs_pagination_across_page_boundary_no_duplicates_or_drops(tmp_path: Path) -> None:
    db = tmp_path / "lexport_pages.db"
    init_database(db)
    with transaction(db) as conn:
        for i in range(260):
            record_request_log(
                conn,
                {"request_id": f"req-{i:03d}", "session_id": f"s-{i:03d}", "turn_id": "t1", "timestamp": 1000.0 + i},
            )
        req_lines = export_logs(conn, fmt="jsonl", view="requests", max_rows=250).splitlines()
        assert len(req_lines) == 250
        req_ids = [json.loads(line)["request_id"] for line in req_lines]
        assert len(set(req_ids)) == 250
        assert req_ids == [f"req-{i:03d}" for i in range(259, 9, -1)]

        turn_lines = export_logs(conn, fmt="jsonl", view="turns", max_rows=250).splitlines()
        assert len(turn_lines) == 250
        turn_sids = [json.loads(line)["session_id"] for line in turn_lines]
        assert len(set(turn_sids)) == 250


def test_multi_select_exclusions_entity_proto_status_and_config_version(tmp_path: Path) -> None:
    db = tmp_path / "lquery_multi.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {
                "request_id": "rm-1", "timestamp": 100.0, "client_id": "c1", "provider_id": "p1", "model_id": "gpt-5",
                "template_id": "tpl-1", "src_proto": "anthropic", "protocol": "openai_responses", "config_version": 2,
                "outcome_category": "recovered", "status_code": 200, "key_fingerprint": "fp-1",
            },
        )
        record_request_log(
            conn,
            {
                "request_id": "rm-2", "timestamp": 101.0, "client_id": "c2", "provider_id": "p2", "model_id": "claude-4",
                "template_id": "tpl-2", "src_proto": "openai", "protocol": "anthropic", "config_version": 3,
                "outcome_category": "final_error", "status_code": 502, "final_error_class": "5xx",
            },
        )
        record_request_log(
            conn,
            {
                "request_id": "rm-3", "timestamp": 102.0, "client_id": "cli-assistant", "provider_id": "p2",
                "outcome_category": "final_error", "status_code": 499, "final_error_class": "client_disconnected",
            },
        )
        assert query_request_logs(conn, outcome="recovered,final_error", exclude_client_id="cli-assistant")["total"] == 2
        assert query_request_logs(conn, status_code="5xx")["total"] == 1
        assert query_request_logs(conn, provider_id="p1", model_id="gpt-5", dst_proto="openai_responses", config_version="2")["total"] == 1
        assert query_request_logs(conn, exclude_outcome="client_disconnected")["total"] == 2
        assert query_request_logs(conn, since=100.5, until=101.5)["total"] == 1


def test_boolean_triage_attempt_filters_ranges_sort_and_include_summary_false(tmp_path: Path) -> None:
    db = tmp_path / "lquery_triage.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {
                "request_id": "rt-a", "timestamp": 100.0, "src_proto": "anthropic", "protocol": "openai",
                "outcome_category": "recovered", "status_code": 200, "latency_ms": 1500.0, "cost_vnd": 50.0,
                "input_tokens": 800, "output_tokens": 200, "warning_count": 2, "drift_count": 1,
            },
            attempts=[
                {"attempt_no": 1, "leg_id": "L1", "attempt_kind": "gate_blocked", "gate_reason": "turn_limit_blocked"},
                {"attempt_no": 2, "leg_id": "L2", "attempt_kind": "upstream_call", "error_code": "turn_limit_reached",
                 "script_action": "rc11_retry", "recovered": True, "status_code": 200},
            ],
        )
        record_request_log(
            conn,
            {
                "request_id": "rt-b", "timestamp": 200.0, "src_proto": "openai", "protocol": "openai",
                "outcome_category": "success", "status_code": 200, "latency_ms": 200.0, "cost_vnd": 5.0,
                "input_tokens": 100, "output_tokens": 50,
            },
        )
        assert query_request_logs(conn, has_failover=True, has_drift=True, has_warnings=True, has_turn_limit=True,
                                  has_rc11_recovery=True, protocol_bridged=True)["total"] == 1
        assert query_request_logs(conn, attempt_kind="gate_blocked", gate_reason="turn_limit_blocked")["total"] == 1
        assert query_request_logs(conn, min_latency_ms=1000, min_cost_vnd=20, min_tokens=500)["total"] == 1
        res_nosum = query_request_logs(conn, sort_by="latency_ms", sort_dir="asc", include_summary=False)
        assert res_nosum["summary"] is None
        assert [it["request_id"] for it in res_nosum["items"]] == ["rt-b", "rt-a"]


def test_turn_scope_turns_vs_requests_and_having_thresholds(tmp_path: Path) -> None:
    db = tmp_path / "lquery_tscope.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {"request_id": "ts-1", "session_id": "s1", "turn_id": "t1", "timestamp": 100.0,
             "outcome_category": "success", "cost_vnd": 20.0},
        )
        record_request_log(
            conn,
            {"request_id": "ts-2", "session_id": "s1", "turn_id": "t1", "timestamp": 101.0,
             "outcome_category": "final_error", "cost_vnd": 10.0},
        )
        record_request_log(
            conn,
            {"request_id": "ts-3", "session_id": "s2", "turn_id": "t2", "timestamp": 102.0,
             "outcome_category": "success", "cost_vnd": 5.0},
        )
        req_scoped = query_turn_logs(conn, outcome="final_error", turn_scope="requests")
        assert req_scoped["total"] == 1
        assert req_scoped["items"][0]["request_count"] == 1 and req_scoped["items"][0]["cost_vnd"] == 10.0

        turn_scoped = query_turn_logs(conn, outcome="final_error", turn_scope="turns")
        assert turn_scoped["total"] == 1
        assert turn_scoped["items"][0]["request_count"] == 2 and turn_scoped["items"][0]["cost_vnd"] == 30.0

        heavy = query_turn_logs(conn, min_turn_requests=2, min_turn_cost_vnd=25.0, include_summary=False)
        assert heavy["total"] == 1 and heavy["summary"] is None


def test_q_does_not_match_user_prompt_and_matches_provider_model_path(tmp_path: Path) -> None:
    db = tmp_path / "lquery_q.db"
    init_database(db)
    with transaction(db) as conn:
        record_request_log(
            conn,
            {
                "request_id": "rq-1", "timestamp": 100.0, "provider_id": "openrouter-main",
                "model_id": "deepseek-r1", "path_summary": "A-1 (429) -> B-2", "user_prompt": "SECRET_CANARY_999",
            },
        )
        assert query_request_logs(conn, q="SECRET_CANARY_999")["total"] == 0
        assert query_request_logs(conn, q="openrouter-main")["total"] == 1
        assert query_request_logs(conn, q="deepseek-r1")["total"] == 1
        assert query_request_logs(conn, q="B-2")["total"] == 1

