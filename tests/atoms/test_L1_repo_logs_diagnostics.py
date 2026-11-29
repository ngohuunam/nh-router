"""Unit tests for L1_persistence/repo_logs_diagnostics."""
from __future__ import annotations

import time
from pathlib import Path

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    fetch_attempt_id_map,
    get_db_file_sizes,
    get_logging_doctor_stats,
    get_request_diagnostics_bundle,
    insert_diagnostic_events,
    insert_system_events,
    purge_diagnostic_and_system_logs,
    query_diagnostic_events,
    query_system_events,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction


def test_insert_query_diagnostics_system_and_trace_bundle(tmp_path: Path) -> None:
    db = tmp_path / "diag.db"
    init_database(db)
    now = time.time()
    with transaction(db) as conn:
        log_pk = record_request_log(
            conn,
            {
                "request_id": "req-d1",
                "trace_id": "trc-d1",
                "timestamp": now - 10,
                "session_id": "s1",
                "turn_id": "t1",
                "outcome_category": "recovered",
                "status_code": 200,
                "warning_count": 2,
                "drift_count": 1,
            },
            attempts=[
                {
                    "attempt_no": 1, "attempt_uid": "req-d1:a1", "leg_id": "L1",
                    "dst_proto": "anthropic", "status_code": 429, "error_code": "rate_limit",
                    "error_wire_shape_json": {"http_status": 429}, "warnings_count": 1, "matched_window_id": "w1",
                },
                {"attempt_no": 2, "attempt_uid": "req-d1:a2", "leg_id": "L2", "status_code": 200, "recovered": True},
            ],
        )
        att_map = fetch_attempt_id_map(conn, log_pk)
        assert set(att_map) == {1, 2}
        n_diag = insert_diagnostic_events(
            conn,
            [
                {
                    "ts_utc": utc_iso_ms(now - 9), "severity": "DEBUG", "category": "request_coercion",
                    "event_code": "effort_clamped", "source": "protocol_bridge", "request_id": "req-d1",
                    "trace_id": "trc-d1", "attempt_no": 1, "leg_id": "L1", "message_redacted": "clamped",
                },
                {
                    "ts_utc": utc_iso_ms(now - 8), "severity": "WARNING", "category": "response_drift",
                    "event_code": "response_unknown_block_type", "source": "protocol_bridge.anthropic_messages",
                    "request_id": "req-d1", "trace_id": "trc-d1", "attempt_no": 1, "leg_id": "L1",
                    "message_redacted": "bad sk-secret-1234567890", "wire_shape": {"type": "str(len=5)"},
                },
            ],
            request_log_id=log_pk,
            attempt_id_map=att_map,
        )
        assert n_diag == 2
        assert insert_diagnostic_events(
            conn,
            [
                {
                    "ts_utc": utc_iso_ms(now - 5), "severity": "WARNING", "category": "http_security",
                    "event_code": "NH_HTTP_AUTH_REJECTED", "source": "http_proxy",
                    "request_id": "req-pre", "trace_id": "trc-pre", "message_redacted": "bad token",
                },
            ],
        ) == 1
        assert insert_system_events(
            conn,
            [{"ts_utc": utc_iso_ms(now - 5), "severity": "ERROR", "category": "lifecycle",
              "event_code": "NH_SYS_UNHANDLED_EXCEPTION", "component": "app.main", "details": {"boom": 1}}],
        ) == 1

    with read_connection(db) as rconn:
        q_warn = query_diagnostic_events(rconn, min_severity="WARNING")
        assert q_warn["total"] == 2
        assert "sk-secret-1234567890" not in q_warn["items"][1]["message_redacted"]
        q_sys = query_system_events(rconn, event_code="NH_SYS_UNHANDLED_EXCEPTION")
        assert q_sys["total"] == 1 and q_sys["items"][0]["details"] == {"boom": 1}

        b_req = get_request_diagnostics_bundle(rconn, "req-d1")
        assert b_req is not None and b_req["request"]["request_id"] == "req-d1"
        assert len(b_req["attempts"]) == 2 and b_req["attempts"][0]["error_wire_shape"] == {"http_status": 429}
        assert len(b_req["diagnostics"]) == 2

        b_trc = get_request_diagnostics_bundle(rconn, "trc-d1", min_severity="WARNING")
        assert b_trc is not None and len(b_trc["diagnostics"]) == 1

        # Pre-bridge diagnostic fallback when request_logs row does not exist
        b_pre = get_request_diagnostics_bundle(rconn, "req-pre")
        assert b_pre is not None and b_pre["request"] is None and len(b_pre["diagnostics"]) == 1
        assert get_request_diagnostics_bundle(rconn, "req-does-not-exist") is None


def test_purge_diagnostic_and_system_logs_and_doctor_stats(tmp_path: Path) -> None:
    db = tmp_path / "diag_purge.db"
    init_database(db)
    now = 1_700_000_000.0
    with transaction(db) as conn:
        record_request_log(
            conn,
            {"request_id": "req-dc", "timestamp": now - 10, "outcome_category": "final_error",
             "status_code": 499, "final_error_class": "client_disconnected"},
        )
        record_request_log(
            conn,
            {"request_id": "req-5xx", "timestamp": now - 10, "outcome_category": "final_error",
             "status_code": 502, "final_error_class": "5xx"},
        )
        insert_diagnostic_events(
            conn,
            [
                {"ts_utc": utc_iso_ms(now - 10 * 86400), "severity": "DEBUG", "category": "coercion",
                 "event_code": "effort_clamped", "source": "pb"},
                {"ts_utc": utc_iso_ms(now - 10 * 86400), "severity": "WARNING", "category": "stream_drift",
                 "event_code": "sse_malformed_json", "source": "pb"},
                {"ts_utc": utc_iso_ms(now - 10), "severity": "WARNING", "category": "response_drift",
                 "event_code": "response_unexpected_shape", "source": "pb"},
            ],
        )
        insert_system_events(
            conn,
            [
                {"ts_utc": utc_iso_ms(now - 200 * 86400), "severity": "INFO", "category": "lifecycle",
                 "event_code": "NH_SYS_STARTUP", "component": "main"},
                {"ts_utc": utc_iso_ms(now - 5), "severity": "ERROR", "category": "runtime",
                 "event_code": "NH_SYS_UNHANDLED_EXCEPTION", "component": "main"},
            ],
        )
        stats = get_logging_doctor_stats(conn, db, now=now)
        assert stats["errors_24h"] == 1
        assert stats["warnings_24h"] == 1
        assert stats["drift_24h"] == 1
        assert stats["system_errors_24h"] == 1
        assert stats["schema_migrations_latest"] == "0002_turn_loop_coalesce_v0512"

        purged = purge_diagnostic_and_system_logs(conn, debug_retention_days=7, log_retention_days=60,
                                                  audit_retention_days=180, now=now)
        assert purged == {"diagnostic_debug": 1, "diagnostic_other": 0, "system_events": 1}

    db_b, wal_b = get_db_file_sizes(db)
    assert db_b > 0 and wal_b >= 0


def test_purge_wire_trace_info_7d_vs_wire_anomaly_60d(tmp_path: Path) -> None:
    db = tmp_path / "diag_wire_ttl.db"
    init_database(db)
    now = time.time()
    with transaction(db) as conn:
        insert_diagnostic_events(
            conn,
            [
                {
                    "ts_utc": utc_iso_ms(now - 10 * 86400),
                    "severity": "INFO",
                    "category": "wire_trace",
                    "event_code": "NH_WIRE_TRACE",
                    "source": "wire_trace_recorder",
                    "message_redacted": "ok wire trace",
                },
                {
                    "ts_utc": utc_iso_ms(now - 10 * 86400),
                    "severity": "WARNING",
                    "category": "wire_trace",
                    "event_code": "NH_WIRE_ANOMALY",
                    "source": "wire_trace_recorder",
                    "message_redacted": "anomaly wire trace",
                },
            ],
        )
        purged = purge_diagnostic_and_system_logs(
            conn, debug_retention_days=7, log_retention_days=60, audit_retention_days=180, now=now
        )
        assert purged["diagnostic_debug"] == 1
        assert purged["diagnostic_other"] == 0
        rem = query_diagnostic_events(conn)
    assert rem["total"] == 1
    assert rem["items"][0]["event_code"] == "NH_WIRE_ANOMALY"


def test_diagnostics_and_system_parity_q_entity_until_offset_limit(tmp_path: Path) -> None:
    db = tmp_path / "diag_parity.db"
    init_database(db)
    now = 1_764_000_000.0
    with transaction(db) as conn:
        insert_diagnostic_events(
            conn,
            [
                {
                    "ts_utc": utc_iso_ms(now - 600), "severity": "WARNING", "category": "routing_gate",
                    "event_code": "NH_TURN_LIMIT_BLOCKED", "source": "gate", "request_id": "r-p1", "trace_id": "t-p1",
                    "session_id": "sess-9", "turn_id": "turn-9", "client_id": "cli-9", "leg_id": "L9",
                    "provider_id": "prov-9", "field": "max_requests", "message_redacted": "hit turn cap on prov-9",
                },
                {
                    "ts_utc": utc_iso_ms(now - 60), "severity": "ERROR", "category": "stream_error",
                    "event_code": "NH_STREAM_INCOMPLETE", "source": "stream", "request_id": "r-p1", "trace_id": "t-p1",
                    "session_id": "sess-9", "turn_id": "turn-9", "client_id": "cli-9", "leg_id": "L9",
                    "provider_id": "prov-9", "message_redacted": "eof before done",
                },
            ],
        )
        insert_system_events(
            conn,
            [
                {"ts_utc": utc_iso_ms(now - 300), "severity": "WARNING", "category": "http_security",
                 "event_code": "NH_HTTP_AUTH_REJECTED", "component": "http_proxy", "message_redacted": "bad key hash"},
                {"ts_utc": utc_iso_ms(now - 30), "severity": "INFO", "category": "lifecycle",
                 "event_code": "NH_SYS_STARTUP", "component": "app.main", "message_redacted": "router booted"},
            ],
        )
        d1 = query_diagnostic_events(
            conn, q="turn cap", provider_id="prov-9", client_id="cli-9", session_id="sess-9", turn_id="turn-9",
            severity="WARNING", until=now - 100,
        )
        assert d1["total"] == 1 and d1["items"][0]["event_code"] == "NH_TURN_LIMIT_BLOCKED"

        d_off = query_diagnostic_events(conn, provider_id="prov-9", offset=1, limit=1)
        assert d_off["total"] == 2 and len(d_off["items"]) == 1 and d_off["offset"] == 1 and d_off["limit"] == 1

        s_q = query_system_events(conn, q="bad key", severity="WARNING", until=now - 100)
        assert s_q["total"] == 1 and s_q["items"][0]["event_code"] == "NH_HTTP_AUTH_REJECTED"

        bundle = get_request_diagnostics_bundle(conn, "r-p1", limit=1)
        assert bundle is not None and len(bundle["diagnostics"]) == 1


def test_diagnostics_client_id_csv_filter(tmp_path: Path) -> None:
    db = tmp_path / "diag_csv.db"
    init_database(db)
    now = 1_764_000_000.0
    with transaction(db) as conn:
        insert_diagnostic_events(
            conn,
            [
                {"ts_utc": utc_iso_ms(now - 30), "severity": "WARNING", "category": "stream_drift",
                 "event_code": "E1", "source": "s", "client_id": "cli-a", "message_redacted": "m1"},
                {"ts_utc": utc_iso_ms(now - 20), "severity": "WARNING", "category": "stream_drift",
                 "event_code": "E2", "source": "s", "client_id": "cli-b", "message_redacted": "m2"},
                {"ts_utc": utc_iso_ms(now - 10), "severity": "WARNING", "category": "stream_drift",
                 "event_code": "E3", "source": "s", "client_id": "cli-c", "message_redacted": "m3"},
            ],
        )
        res = query_diagnostic_events(conn, client_id="cli-a,cli-b")
        assert res["total"] == 2
        assert {it["client_id"] for it in res["items"]} == {"cli-a", "cli-b"}
        assert query_diagnostic_events(conn, client_id="__nh_empty_scope__")["total"] == 0
