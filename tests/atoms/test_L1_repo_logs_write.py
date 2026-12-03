"""Unit tests for L1_persistence/repo_logs_write."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_logs_write import record_request_log, upsert_session
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_upsert_session_and_record_request_log_redacts_secrets(tmp_path: Path) -> None:
    db = tmp_path / "logs_w.db"
    init_database(db)
    with transaction(db) as conn:
        pk = record_request_log(
            conn,
            {
                "request_id": "req-1",
                "timestamp": 1000.0,
                "input_tokens": 100,
                "output_tokens": 25,
                "path_summary": "A → B",
                "outcome_category": "final_error",
                "final_error_message": "Bearer sk-secret-token-123456 failed",
            },
            attempts=[{"leg_id": "A", "error_message": "x-api-key=secret_abc_999"}],
            known_secrets=("secret_abc_999",),
        )
        assert pk > 0
        row = conn.execute(
            "SELECT session_id, turn_id, path_summary, total_tokens, final_error_message FROM request_logs WHERE id = ?",
            (pk,),
        ).fetchone()
        assert row[0] == "sess_req-1"
        assert row[1] == "single_req-1"
        assert row[2] == "A -> B"
        assert row[3] == 125
        assert "sk-secret-token-123456" not in row[4]

        upsert_session(conn, session_id="sess_req-1", turn_counter=3, last_active_ts=1010.0)
        srow = conn.execute(
            "SELECT total_requests, consecutive_errors, turn_counter FROM sessions WHERE session_id = 'sess_req-1'"
        ).fetchone()
        assert srow[0] == 2
        assert srow[1] == 0
        assert srow[2] == 3


def test_record_request_log_requires_request_id(tmp_path: Path) -> None:
    db = tmp_path / "logs_w2.db"
    init_database(db)
    with transaction(db) as conn:
        with pytest.raises(ValueError):
            record_request_log(conn, {"request_id": "  "})


def test_m7_r2_imp8_none_coercion_and_user_prompt_redaction(tmp_path: Path) -> None:
    db = tmp_path / "logs_w_r2.db"
    init_database(db)
    with transaction(db) as conn:
        pk = record_request_log(
            conn,
            {
                "request_id": "req-none",
                "timestamp": 1000.0,
                "client_id": None,
                "cached_tokens": None,
                "input_tokens": None,
                "output_tokens": None,
                "user_prompt": "Use Bearer sk-ant-api03-secretprompt9999 and myopaque-99",
            },
            known_secrets=("myopaque-99",),
        )
        row = conn.execute("SELECT client_id, cached_tokens, user_prompt FROM request_logs WHERE id = ?", (pk,)).fetchone()
        assert row[0] == "" and row[1] == 0
        assert "sk-ant-api03-secretprompt9999" not in row[2]
        assert "myopaque-99" not in row[2]


def test_record_request_log_persists_v040_metadata_columns(tmp_path: Path) -> None:
    db = tmp_path / "logs_v040.db"
    init_database(db)
    with transaction(db) as conn:
        pk = record_request_log(
            conn,
            {
                "request_id": "req-v040",
                "trace_id": "trc-v040",
                "src_proto": "openai",
                "protocol": "gemini_v1beta",
                "timestamp": 1000.0,
                "session_source": "header:x-session-id",
                "turn_source": "fallback",
                "billing_certainty": "estimated",
                "warning_count": 3,
                "drift_count": 1,
            },
            attempts=[
                {
                    "attempt_no": 1,
                    "leg_id": "L1",
                    "attempt_uid": "req-v040:a1",
                    "dst_proto": "anthropic",
                    "error_code": "rate_limit",
                    "error_wire_shape_json": {"http_status": 429},
                    "warnings_count": 2,
                    "cap_reached": True,
                    "matched_window_id": "win_peak",
                    "recovered": True,
                }
            ],
        )
        r = conn.execute(
            "SELECT trace_id, src_proto, protocol, session_source, turn_source, billing_certainty, "
            "warning_count, drift_count FROM request_logs WHERE id = ?",
            (pk,),
        ).fetchone()
        assert tuple(r) == ("trc-v040", "openai", "gemini_v1beta", "header:x-session-id", "fallback", "estimated", 3, 1)
        a = conn.execute(
            "SELECT attempt_uid, dst_proto, error_code, error_wire_shape_json, warnings_count, cap_reached, "
            "matched_window_id, recovered FROM request_attempts WHERE request_log_id = ?",
            (pk,),
        ).fetchone()
        assert tuple(a) == ("req-v040:a1", "anthropic", "rate_limit", '{"http_status": 429}', 2, 1, "win_peak", 1)


def test_rem01_attempt_none_values_coerce_safely(tmp_path: Path) -> None:
    db = tmp_path / "logs_rem01.db"
    init_database(db)
    with transaction(db) as conn:
        pk = record_request_log(
            conn,
            {"request_id": "req-rem01", "timestamp": 1234.5},
            attempts=[
                {
                    "attempt_no": None,
                    "leg_id": None,
                    "provider_id": None,
                    "model_id": None,
                    "key_fingerprint": None,
                    "key_masked": None,
                    "attempt_kind": None,
                    "gate_reason": None,
                    "status_code": None,
                    "error_class": None,
                    "error_message": None,
                    "script_action": None,
                    "input_tokens": None,
                    "cached_tokens": None,
                    "cache_write_tokens": None,
                    "reasoning_tokens": None,
                    "output_tokens": None,
                    "cost_vnd": None,
                    "official_cost_vnd": None,
                    "saved_vnd": None,
                    "applied_pricing_json": None,
                    "provider_request_id": None,
                    "billing_certainty": None,
                    "latency_ms": None,
                    "timestamp": None,
                    "attempt_uid": None,
                    "dst_proto": None,
                    "error_code": None,
                    "error_wire_shape_json": None,
                    "warnings_count": None,
                    "cap_reached": None,
                    "matched_window_id": None,
                    "recovered": None,
                }
            ],
        )
        row = conn.execute(
            "SELECT attempt_no, leg_id, attempt_kind, status_code, error_class, input_tokens, output_tokens, "
            "cost_vnd, billing_certainty, latency_ms, timestamp, warnings_count FROM request_attempts WHERE request_log_id = ?",
            (pk,),
        ).fetchone()
        assert tuple(row) == (1, "", "upstream_call", 0, "", 0, 0, 0.0, "exact", 0.0, 1234.5, 0)


@pytest.mark.parametrize('sid,tid', [('sk-session-11111111', 'normal-turn'), ('normal-session', 'sk-turn-11111111')])
def test_identity_redaction_preserves_distinct_linkage_and_fresh_hydration(tmp_path, sid, tid):
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageStore
    from app.atoms.L3_protocol_bridge.inbound_session_freeze import resolve_session_id, resolve_turn_id
    db = tmp_path / 'identity.db'
    init_database(db)
    pairs = [(sid, tid), (sid.replace('11111111', '22222222'), tid.replace('11111111', '22222222'))]
    with transaction(db) as conn:
        for i, (raw_sid, raw_tid) in enumerate(pairs):
            headers = {'x-session-id': raw_sid, 'x-turn-id': raw_tid}
            actual_sid, ss, _ = resolve_session_id(headers, {}, client_id='client')
            actual_tid, ts = resolve_turn_id(headers, {}, request_id=f'identity-{i}')
            record_request_log(conn, {'request_id': f'identity-{i}', 'session_id': actual_sid, 'turn_id': actual_tid,
                                     'session_source': ss, 'turn_source': ts, 'provider_id': 'P', 'leg_id': 'L',
                                     'client_label': 'sk-real-metadata-11111111'})
        rows = conn.execute('SELECT session_id,turn_id FROM request_logs ORDER BY id').fetchall()
        assert [tuple(row) for row in rows] == pairs
        assert conn.execute('SELECT COUNT(*) FROM request_logs r JOIN sessions s ON r.session_id=s.session_id').fetchone()[0] == 2
        assert 'sk-real-metadata-11111111' not in conn.execute('SELECT client_label FROM request_logs').fetchone()[0]
    for actual_sid, actual_tid in pairs:
        usage = TurnUsageStore().get_turn_usage(db, actual_sid, actual_tid, 'header', 'header')
        assert usage.leg_used('L') == 1
        assert usage.leg_used('L', scope='session') == (2 if sid == 'normal-session' else 1)
