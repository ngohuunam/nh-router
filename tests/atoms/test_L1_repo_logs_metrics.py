"""Tests for L1_persistence/repo_logs_metrics (Atom #9)."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.repo_logs_metrics import (
    add_log_tag,
    export_logs,
    get_leg_stats,
    get_request_detail,
    get_turn_requests,
    list_tags,
    purge_expired_logs,
    query_dashboard_metrics,
    query_request_logs,
    query_turn_logs,
    record_request_log,
    remove_log_tag,
    upsert_session,
)


def _setup_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "logs.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-repo-logs-metrics-key")
    init_database(db_file)
    return db_file


def test_record_request_log_rc12_redaction_fallbacks_and_session_upsert(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        log_id = record_request_log(
            conn,
            {
                "request_id": "req-1",
                "timestamp": 1000.0,
                "session_id": "",
                "turn_id": "",
                "client_id": "cli-1",
                "client_label": "Claude Code",
                "request_type": "TEXT_TOOL",
                "provider_id": "prov-a",
                "leg_id": "A-1",
                "model_id": "claude-sonnet-4-5",
                "protocol": "anthropic",
                "path_summary": "A-1 → A-2",
                "path_full": "A-1(429) → A-2(200)",
                "outcome_category": "recovered",
                "status_code": 200,
                "final_error_class": "429",
                "final_error_message": "Authorization: Bearer sk-ant-secret-9999 failed with my-custom-secret",
                "input_tokens": 1000,
                "cached_tokens": 400,
                "cache_write_tokens": 200,
                "reasoning_tokens": 150,
                "output_tokens": 300,
                "total_tokens": 999999,  # Must be overridden to 1000 + 300 = 1300 (RC12)
                "cost_vnd": 120.0,
                "official_cost_vnd": 200.0,
                "saved_vnd": 80.0,
                "latency_ms": 450.0,
            },
            attempts=[
                {
                    "attempt_no": 1,
                    "leg_id": "A-1",
                    "provider_id": "prov-a",
                    "model_id": "claude-sonnet-4-5",
                    "attempt_kind": "upstream_call",
                    "status_code": 429,
                    "error_class": "429",
                    "error_message": "key sk-ant-secret-9999 rate limited",
                    "input_tokens": 500,
                    "cached_tokens": 0,
                    "cache_write_tokens": 50,
                    "reasoning_tokens": 25,
                    "output_tokens": 0,
                    "applied_pricing_json": {"input_per_1m": 3.0},
                    "billing_certainty": "unbilled",
                    "latency_ms": 120.0,
                    "timestamp": 999.0,
                },
                {
                    "attempt_no": 2,
                    "leg_id": "A-2",
                    "provider_id": "prov-a",
                    "model_id": "claude-sonnet-4-5",
                    "attempt_kind": "upstream_call",
                    "status_code": 200,
                    "input_tokens": 1000,
                    "cached_tokens": 400,
                    "cache_write_tokens": 200,
                    "reasoning_tokens": 150,
                    "output_tokens": 300,
                    "cost_vnd": 120.0,
                    "official_cost_vnd": 200.0,
                    "saved_vnd": 80.0,
                    "billing_certainty": "exact",
                    "latency_ms": 330.0,
                    "timestamp": 1000.0,
                },
            ],
            known_secrets=("my-custom-secret",),
        )
        assert log_id > 0

        detail = get_request_detail(conn, "req-1")
        assert detail is not None
        assert detail["session_id"] == "sess_req-1"
        assert detail["turn_id"] == "single_req-1"
        assert detail["path_summary"] == "A-1 -> A-2"
        assert detail["path_full"] == "A-1(429) -> A-2(200)"
        assert detail["total_tokens"] == 1300
        assert detail["cache_write_tokens"] == 200
        assert detail["reasoning_tokens"] == 150
        assert "sk-ant-secret-9999" not in detail["final_error_message"]
        assert "my-custom-secret" not in detail["final_error_message"]
        assert "[REDACTED]" in detail["final_error_message"]
        assert len(detail["attempts"]) == 2
        assert detail["attempts"][0]["cache_write_tokens"] == 50
        assert detail["attempts"][0]["reasoning_tokens"] == 25
        assert "sk-ant-secret-9999" not in detail["attempts"][0]["error_message"]

        sess = conn.execute(
            "SELECT total_requests, last_prompt_tokens, last_output_tokens, consecutive_errors FROM sessions WHERE session_id = 'sess_req-1'"
        ).fetchone()
        assert tuple(sess) == (1, 1000, 300, 0)

        upsert_session(
            conn,
            session_id="sess_req-1",
            prefix_hash="ph-1",
            last_prompt_tokens=1200,
            last_output_tokens=100,
            consecutive_errors=2,
            turn_counter=5,
            last_active_ts=1050.0,
        )
        sess2 = conn.execute(
            "SELECT total_requests, turn_counter, consecutive_errors FROM sessions WHERE session_id = 'sess_req-1'"
        ).fetchone()
        assert tuple(sess2) == (2, 5, 2)
        assert get_request_detail(conn, "req-missing") is None


def test_queries_filters_tags_turns_and_exports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        record_request_log(
            conn,
            {
                "request_id": "r1",
                "timestamp": 100.0,
                "session_id": "s1",
                "turn_id": "t1",
                "client_id": "cli-1",
                "client_label": "Alpha_100%",
                "request_type": "TEXT_TOOL",
                "leg_id": "A-2",
                "provider_id": "prov-a",
                "path_summary": "A-1 -> A-2",
                "outcome_category": "recovered",
                "status_code": 200,
                "input_tokens": 200,
                "cached_tokens": 100,
                "output_tokens": 50,
                "cost_vnd": 10.0,
                "saved_vnd": 5.0,
                "latency_ms": 100.0,
                "user_prompt": "fix bug_100% now",
            },
            attempts=[
                {"attempt_no": 1, "leg_id": "A-1", "attempt_kind": "upstream_call", "status_code": 500, "timestamp": 99.0},
                {"attempt_no": 2, "leg_id": "A-2", "attempt_kind": "upstream_call", "status_code": 200, "timestamp": 100.0},
            ],
        )
        record_request_log(
            conn,
            {
                "request_id": "r2",
                "timestamp": 200.0,
                "session_id": "s1",
                "turn_id": "t1",
                "client_id": "cli-1",
                "client_label": "Alpha_100%",
                "request_type": "VISION",
                "leg_id": "B-1",
                "provider_id": "prov-b",
                "path_summary": "B-1",
                "outcome_category": "gate_blocked_all",
                "status_code": 503,
                "input_tokens": 100,
                "cached_tokens": 0,
                "output_tokens": 0,
                "cost_vnd": 0.0,
                "latency_ms": 20.0,
                "user_prompt": "image check",
            },
        )

        # Tags CRUD
        t_req = add_log_tag(conn, "r1", "bugfix", target_type="request", now=210.0)
        assert t_req["tag"] == "bugfix"
        add_log_tag(conn, "r1", "bugfix", target_type="request", now=211.0)  # idempotent
        add_log_tag(conn, "s1::t1", "important", target_type="turn", color_index=3, now=212.0)
        assert len(list_tags(conn)) == 2
        assert len(list_tags(conn, target_type="request")) == 1

        # outcome="gate_blocked_only" -> gate_blocked_all
        gb = query_request_logs(conn, outcome="gate_blocked_only")
        assert gb["total"] == 1
        assert gb["items"][0]["request_id"] == "r2"

        # outcome="200" -> status_code = 200
        ok200 = query_request_logs(conn, outcome="200")
        assert ok200["total"] == 1
        assert ok200["items"][0]["request_id"] == "r1"

        # leg_id matches failover attempt A-1 even though final leg_id is A-2
        by_leg = query_request_logs(conn, leg_id="A-1")
        assert by_leg["total"] == 1
        assert by_leg["items"][0]["request_id"] == "r1"

        # LIKE wildcards % and _ escaped properly on Q_SEARCH_COLS (dead user_prompt ignored)
        q_match = query_request_logs(conn, q="Alpha_100%")
        assert q_match["total"] == 2
        assert query_request_logs(conn, q="AlphaX100Y")["total"] == 0
        assert query_request_logs(conn, q="bug_100%")["total"] == 0

        # cache_status, tag, turns & turn children
        assert query_request_logs(conn, cache_status="hit")["total"] == 1
        assert query_request_logs(conn, cache_status="miss")["total"] == 1
        assert query_request_logs(conn, tag="bugfix")["total"] == 1

        turns = query_turn_logs(conn, tag="important")
        assert turns["total"] == 1
        t_item = turns["items"][0]
        assert t_item["request_count"] == 2
        assert t_item["recovered_count"] == 1
        assert t_item["turn_status"] == "error"
        assert t_item["total_tokens"] == 350

        children = get_turn_requests(conn, "s1", "t1", offset=0, limit=1)
        assert len(children["items"]) == 1
        assert children["turn_totals"]["cnt"] == 2
        assert children["turn_totals"]["total_tokens"] == 350

        # Exports (CSV, JSONL, JSON)
        csv_text = export_logs(conn, fmt="csv", view="requests", outcome="200")
        rows_csv = list(csv.DictReader(io.StringIO(csv_text)))
        assert len(rows_csv) == 1
        assert rows_csv[0]["request_id"] == "r1"
        assert "client_token" not in rows_csv[0]

        jsonl_turns = export_logs(conn, fmt="jsonl", view="turns")
        parsed_turns = [json.loads(line) for line in jsonl_turns.strip().splitlines()]
        assert len(parsed_turns) == 1
        assert parsed_turns[0]["turn_id"] == "t1"

        json_req = json.loads(export_logs(conn, fmt="json", view="requests"))
        assert len(json_req) == 2

        assert remove_log_tag(conn, "r1", "bugfix", target_type="request") is True
        assert remove_log_tag(conn, "r1", "bugfix", target_type="request") is False


def test_dashboard_metrics_leg_stats_and_batch_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        # Empty DB shape
        empty_dash = query_dashboard_metrics(conn, window_seconds=86400, now=10000.0)
        assert empty_dash["token_summary"] == {"input": 0, "output": 0, "cache_read": 0}
        assert empty_dash["chart_series"] == []
        assert empty_dash["kpis"]["cache_hit"]["total_requests"] == 0
        assert get_leg_stats(conn, "missing-leg") is None

        create_provider(
            conn,
            {
                "id": "prov-m",
                "name": "Metrics Prov",
                "prefix": "M",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
            now=100.0,
        )
        create_leg(conn, {"id": "M-1", "provider_id": "prov-m", "name": "M1", "model_id": "gpt-4o"}, now=100.0)
        create_leg(conn, {"id": "M-2", "provider_id": "prov-m", "name": "M2", "model_id": "gpt-4o-mini"}, now=100.0)

        now_ts = 100_000.0
        record_request_log(
            conn,
            {
                "request_id": "m-req-1",
                "timestamp": now_ts - 600.0,
                "session_id": "ms1",
                "turn_id": "mt1",
                "client_id": "cli-m",
                "client_label": "Cli M",
                "request_type": "TEXT_TOOL",
                "provider_id": "prov-m",
                "leg_id": "M-1",
                "path_summary": "M-1",
                "outcome_category": "success",
                "status_code": 200,
                "input_tokens": 1000,
                "cached_tokens": 500,
                "output_tokens": 200,
                "cost_vnd": 25000.0,
                "official_cost_vnd": 37000.0,
                "saved_vnd": 12000.0,
                "latency_ms": 200.0,
            },
        )
        record_request_log(
            conn,
            {
                "request_id": "m-req-2",
                "timestamp": now_ts - 120.0,
                "session_id": "ms1",
                "turn_id": "mt1",
                "client_id": "cli-m",
                "client_label": "Cli M",
                "request_type": "TEXT_TOOL",
                "provider_id": "prov-m",
                "leg_id": "M-2",
                "path_summary": "M-1 -> M-2",
                "outcome_category": "recovered",
                "status_code": 200,
                "input_tokens": 500,
                "cached_tokens": 0,
                "output_tokens": 100,
                "cost_vnd": 5000.0,
                "official_cost_vnd": 5000.0,
                "saved_vnd": 0.0,
                "latency_ms": 300.0,
            },
            attempts=[
                {"attempt_no": 1, "leg_id": "M-1", "attempt_kind": "upstream_call", "status_code": 502, "error_class": "5xx", "timestamp": now_ts - 121.0},
                {"attempt_no": 2, "leg_id": "M-2", "attempt_kind": "upstream_call", "status_code": 200, "timestamp": now_ts - 120.0},
            ],
        )

        dash = query_dashboard_metrics(conn, window_seconds=86400, now=now_ts)
        assert dash["kpis"]["cache_hit"]["total_requests"] == 2
        assert dash["kpis"]["cost_today"]["actual_cost_vnd"] == 30000.0
        assert dash["kpis"]["cost_today"]["no_cache_cost_vnd"] == 42000.0
        assert dash["token_summary"] == {"input": 1500, "output": 300, "cache_read": 500}
        assert dash["live_activity"]["requests"][0]["input_tokens"] == 500
        assert "errors" in dash["top_legs"][0]
        assert len(dash["chart_series"]) == 24
        assert len(dash["recent_versions"]) >= 1
        assert dash["by_provider"][0]["id"] == "prov-m"

        m2_stats = get_leg_stats(conn, "M-2", window_seconds=86400, now=now_ts)
        assert m2_stats is not None
        assert m2_stats["requests"] == 1
        assert m2_stats["failover_in_count"] == 1
        assert m2_stats["success_rate"] == 100.0

        # Retention test: insert 1005 old request_logs (>60d) + 2 old audit rows (>180d)
        old_log_ts = now_ts - 70 * 86400
        old_audit_ts = now_ts - 200 * 86400
        for i in range(1005):
            conn.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category) VALUES (?, ?, 'old-s', 'old-t', 'TEXT_TOOL', 'success')",
                (f"old-{i}", old_log_ts),
            )
        conn.execute(
            "INSERT INTO key_reveal_logs (cred_id, leg_id, actor, confirmed, revealed_at) VALUES ('c1', 'M-1', 'admin', 1, ?)",
            (old_audit_ts,),
        )
        conn.execute(
            "INSERT INTO wallet_snapshots (provider_id, timestamp, balance_vnd) VALUES ('prov-m', ?, 100.0)",
            (old_audit_ts,),
        )
        conn.execute(
            "INSERT INTO routing_versions (version, snapshot_json, diff_summary, committed_by, committed_at) VALUES (2, '{}', 'old', 'admin', ?)",
            (old_audit_ts,),
        )
        upsert_session(conn, session_id="old-sess", last_active_ts=old_log_ts)
        add_log_tag(conn, "old-0", "stale-tag", target_type="request", now=old_log_ts)

        # Single batch max_batches=1 deletes exactly 1000 request_logs
        purged1 = purge_expired_logs(conn, batch_size=1000, max_batches=1, now=now_ts)
        assert purged1["request_logs"] == 1000
        assert purged1["key_reveal_logs"] == 1
        assert purged1["wallet_snapshots"] == 1
        assert purged1["sessions"] == 1
        # version 1 and 2 protected by latest-1000 / baseline safeguard
        assert conn.execute("SELECT COUNT(*) FROM routing_versions WHERE version = 1").fetchone()[0] == 1

        purged2 = purge_expired_logs(conn, batch_size=1000, max_batches=2, now=now_ts)
        assert purged2["request_logs"] == 5
        assert purged1["log_tags"] + purged2["log_tags"] == 1
        assert conn.execute("SELECT COUNT(*) FROM log_tags").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM request_logs").fetchone()[0] == 2

    # Verify row_factory=None works cleanly
    raw = sqlite3.connect(str(db_file))
    try:
        assert raw.row_factory is None
        assert query_request_logs(raw)["total"] == 2
        assert query_dashboard_metrics(raw, now=now_ts)["kpis"]["cache_hit"]["total_requests"] == 2
    finally:
        raw.close()


def test_m7_r1_turn_totals_include_cache_write_and_reasoning_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        record_request_log(
            conn,
            {
                "request_id": "req-m7-1",
                "timestamp": 500.0,
                "session_id": "sess-m7",
                "turn_id": "turn-m7",
                "request_type": "TEXT_TOOL",
                "outcome_category": "success",
                "input_tokens": 100,
                "cached_tokens": 20,
                "cache_write_tokens": 35,
                "reasoning_tokens": 45,
                "output_tokens": 50,
            },
        )
        record_request_log(
            conn,
            {
                "request_id": "req-m7-2",
                "timestamp": 501.0,
                "session_id": "sess-m7",
                "turn_id": "turn-m7",
                "request_type": "TEXT_TOOL",
                "outcome_category": "success",
                "input_tokens": 200,
                "cached_tokens": 10,
                "cache_write_tokens": 15,
                "reasoning_tokens": 55,
                "output_tokens": 60,
            },
        )
        res = get_turn_requests(conn, "sess-m7", "turn-m7")
        assert res["turn_totals"]["cache_write_tokens"] == 50
        assert res["turn_totals"]["reasoning_tokens"] == 100


def test_client_disconnected_excluded_from_router_error_kpis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    now_ts = 100_000.0
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {"id": "prov-cd", "name": "CD Prov", "prefix": "C", "base_url": "https://api.example.com",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            now=100.0,
        )
        create_leg(conn, {"id": "C-1", "provider_id": "prov-cd", "name": "C1", "model_id": "gpt-4o"}, now=100.0)
        record_request_log(
            conn,
            {"request_id": "req-cd-1", "timestamp": now_ts - 10, "provider_id": "prov-cd", "leg_id": "C-1",
             "src_proto": "openai", "protocol": "gemini_v1beta",
             "outcome_category": "final_error", "status_code": 499, "final_error_class": "client_disconnected"},
        )
        dash = query_dashboard_metrics(conn, window_seconds=86400, now=now_ts)
        assert dash["kpis"]["errors_24h"]["total_router_errors"] == 0
        live_req = dash["live_activity"]["requests"][0]
        assert live_req["src_proto"] == "openai"
        assert live_req["protocol"] == "gemini_v1beta"
        leg_s = get_leg_stats(conn, "C-1", window_seconds=86400, now=now_ts)
        assert leg_s is not None and leg_s["error_rate"] == 0.0


def test_query_dashboard_metrics_filters_by_client_id_csv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    now_ts = 200_000.0
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {"id": "prov-u", "name": "Prov U", "prefix": "U", "base_url": "https://api.example.com",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            now=100.0,
        )
        create_leg(conn, {"id": "U-1", "provider_id": "prov-u", "name": "U1", "model_id": "gpt-4o"}, now=100.0)
        for rid, cid, cost, inp, cached in (
            ("r-a", "cli-a", 100.0, 200, 100),
            ("r-b", "cli-b", 250.0, 400, 0),
            ("r-c", "cli-c", 900.0, 900, 0),
        ):
            record_request_log(
                conn,
                {"request_id": rid, "timestamp": now_ts - 20, "session_id": f"s-{cid}", "turn_id": f"t-{cid}",
                 "client_id": cid, "client_label": cid, "provider_id": "prov-u", "leg_id": "U-1",
                 "request_type": "TEXT_TOOL", "outcome_category": "success", "status_code": 200,
                 "input_tokens": inp, "cached_tokens": cached, "output_tokens": 50, "cost_vnd": cost},
            )

        scoped = query_dashboard_metrics(conn, window_seconds=86400, now=now_ts, client_id="cli-a,cli-b")
        assert scoped["kpis"]["cache_hit"]["total_requests"] == 2
        assert scoped["kpis"]["cost_today"]["actual_cost_vnd"] == pytest.approx(350.0)
        assert {r["client_id"] for r in scoped["live_activity"]["requests"]} == {"cli-a", "cli-b"}
        assert {t["client_id"] for t in scoped["live_activity"]["turns"]} == {"cli-a", "cli-b"}
        assert {s["client_id"] for s in scoped["live_activity"]["sessions"]} == {"cli-a", "cli-b"}
        assert scoped["by_provider"][0]["id"] == "prov-u"
        assert scoped["by_provider"][0]["cost_vnd"] == pytest.approx(350.0)

        empty = query_dashboard_metrics(conn, window_seconds=86400, now=now_ts, client_id="__nh_empty_scope__")
        assert empty["kpis"]["cache_hit"]["total_requests"] == 0
        assert empty["live_activity"]["requests"] == []
        assert empty["by_provider"][0]["id"] == "prov-u"
        assert empty["by_provider"][0]["cost_vnd"] == 0.0
