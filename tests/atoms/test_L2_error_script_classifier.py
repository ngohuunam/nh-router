"""Unit tests for L2_domain/error_script_classifier."""
from __future__ import annotations

from pathlib import Path
import json

from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.error_script_classifier import (
    classify_upstream_failure,
    persist_credential_success,
    persist_script_mutations,
    read_live_key_generation,
    sanitize_error_message,
)
from app.atoms.L2_domain.error_script_rules import ErrorScriptCursor, ErrorScriptDecision, KeyMutation


def test_exact_route_loop_and_rc11_guard():
    from app.atoms.L2_domain.error_script_classifier import allow_rc11
    body = json.dumps({'error': {'type': 'upstream_error', 'code': 'request_loop_detected'}})
    failure = classify_upstream_failure(status_code=400, body_text=body)
    assert failure.failure_kind == 'upstream_route_loop' and failure.force_next_leg
    assert failure.status_code == 400 and not failure.is_client_4xx
    assert not allow_rc11(400, body)


def test_do_not_classify_client_input_from_quoted_relay_hints():
    for error in [{'message': 'upstream_error'}, {'message': 'Upstream request failed'},
                  {'code': 'upstream_error', 'type': 'invalid_request_error'},
                  {'type': 'upstream_error', 'message': 'rate limited'}]:
        result = classify_upstream_failure(status_code=400, body_text=json.dumps({'error': error}))
        assert result.is_client_4xx and not result.force_next_leg


def test_pool_mismatch_must_not_override_denial_or_quoted_loop():
    for code in ('content_policy_violation', 'invalid_argument', 'rate_limit_exceeded'):
        body = json.dumps({'error': {'code': code, 'message': 'requires Responses for tool calls'}})
        assert classify_upstream_failure(status_code=400, body_text=body).is_client_4xx
    body = json.dumps({'error': {'code': 'request_loop_detected'}})
    result = classify_upstream_failure(status_code=502, body_text=body, sse_terminal=True)
    assert result.failure_kind != 'upstream_route_loop'


def test_classify_upstream_failure_and_sanitize() -> None:
    sub = classify_upstream_failure(status_code=402, billing_mode="subscription", reset_day=15, now=1_700_000_000.0)
    assert sub.error_class == "key_exhausted"
    assert sub.force_next_leg is True
    assert sub.quota_exhausted_until is not None

    oauth = classify_upstream_failure(status_code=401, is_oauth=True)
    assert oauth.failure_kind == "credential_failure" and oauth.is_oauth is True
    assert "sk-secret12345678" not in sanitize_error_message("Bearer sk-secret12345678", known_secrets=("sk-secret12345678",))


def test_persist_script_mutations_and_success(tmp_path: Path) -> None:
    db = tmp_path / "es_cls.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cred = add_leg_credential(conn, "P-1", {"label": "k1", "secret": "sk-test-abcdef12345"})
    assert read_live_key_generation(db, cred["id"], 1) == 2

    dec = ErrorScriptDecision(
        "next_leg",
        ErrorScriptCursor("P-1", cred["id"], 2, (cred["id"],)),
        mutations=(KeyMutation(cred["id"], "cooldown", 999999.0, 2, True, False),),
    )
    persist_script_mutations(db, dec, "p1", "rate limit", 100.0, False)
    persist_credential_success(db, cred["id"], 101.0)
    with transaction(db) as conn:
        st, reqs = conn.execute(
            "SELECT status, total_requests FROM leg_credentials WHERE id = ?",
            (cred["id"],),
        ).fetchone()
        assert st == "cooldown"
        assert reqs == 1


def test_classify_and_step_turn_limit_reactive_no_key_mutation() -> None:
    from app.atoms.L2_domain.error_script_engine import step_error_script

    cls_key = classify_upstream_failure(status_code=400, body_text="max turns limit reached", turn_limit_force_next_leg=False)
    assert cls_key.error_class == "turn_limit" and cls_key.failure_kind == "turn_limit_reached" and not cls_key.force_next_leg

    cur = ErrorScriptCursor("P-1", "k1", 1, ("k1",))
    keys = [{"id": "k1", "status": "active", "key_generation": 1}, {"id": "k2", "status": "active", "key_generation": 1}]
    dec_def = step_error_script(cur, cls_key, None, available_keys=keys, now=100.0)
    assert dec_def.directive == "next_leg"
    assert dec_def.mutations == ()

    dec_stop = step_error_script(cur, cls_key, {"turn_limit": [{"action": "stop"}]}, available_keys=keys, now=100.0)
    assert dec_stop.directive == "stop"
    assert dec_stop.mutations == ()

    cls_prov = classify_upstream_failure(
        status_code=429, body_text="custom provider cap", turn_limit_patterns=["provider cap"], turn_limit_force_next_leg=True,
    )
    dec_prov = step_error_script(cur, cls_prov, None, available_keys=keys, now=100.0)
    assert cls_prov.error_class == "turn_limit" and cls_prov.failure_kind == "turn_limit_reached"
    assert dec_prov.directive == "next_leg" and dec_prov.mutations == ()


def test_classify_403_client_not_allowed_follows_4xx_script_without_automatic_key_mutation() -> None:
    from app.atoms.L2_domain.error_script_engine import step_error_script

    for body in ('{"error":{"code":"client_not_allowed"}}', "Client_Not_Allowed by upstream"):
        cls = classify_upstream_failure(status_code=403, body_text=body)
        assert cls.error_class == "4xx"
        assert cls.failure_kind == "client_not_allowed"
        assert cls.status_code == 403
        assert cls.is_client_4xx is True
        assert not cls.force_next_leg and not cls.force_stop

        cur = ErrorScriptCursor("P-1", "k1", 1, ("k1",))
        keys = [{"id": "k1", "status": "active", "key_generation": 1}, {"id": "k2", "status": "active", "key_generation": 1}]
        dec = step_error_script(cur, cls, None, available_keys=keys, now=100.0)
        assert dec.directive == "stop"
        assert dec.mutations == ()

        script = {"4xx": [{"action": "retry", "times": 1, "delay_ms": 2000},
                          {"action": "next_key"}, {"action": "next_leg"}]}
        for expected, cred in (("retry", "k1"), ("next_key", "k2"), ("retry", "k2"), ("next_leg", "k2")):
            dec = step_error_script(cur, cls, script, available_keys=keys, now=100.0)
            assert dec.directive == expected and dec.cursor.current_cred_id == cred
            assert dec.retry_delay_ms == (2000 if expected == "retry" else 0)
            assert dec.mutations == ()
            cur = dec.cursor

    cls_401 = classify_upstream_failure(status_code=401, body_text="client_not_allowed")
    assert cls_401.error_class == "key_exhausted" and cls_401.failure_kind == "credential_failure"
    cls_500 = classify_upstream_failure(status_code=500, body_text="client_not_allowed")
    assert cls_500.error_class == "5xx"


def test_classify_404_and_405_follow_configured_4xx_script() -> None:
    from app.atoms.L2_domain.error_script_engine import step_error_script

    keys = [{"id": "k1", "status": "active", "key_generation": 1}, {"id": "k2", "status": "active", "key_generation": 1}]
    for code in (404, 405):
        cls = classify_upstream_failure(status_code=code, body_text='{"error":"Not Found","success":false}')
        assert cls.error_class == "4xx"
        assert cls.failure_kind == "4xx"
        assert cls.status_code == code
        assert cls.is_client_4xx is True
        assert cls.force_next_leg is False

        cur = ErrorScriptCursor("CLI-1", "k1", 1, ("k1",))
        dec = step_error_script(cur, cls, None, available_keys=keys, now=100.0)
        assert dec.directive == "stop"
        assert dec.mutations == ()

        script = {"4xx": [{"action": "retry", "times": 1, "delay_ms": 2000},
                          {"action": "next_key"}, {"action": "next_leg"}]}
        for expected, cred in (("retry", "k1"), ("next_key", "k2"), ("retry", "k2"), ("next_leg", "k2")):
            dec = step_error_script(cur, cls, script, available_keys=keys, now=100.0)
            assert dec.directive == expected and dec.cursor.current_cred_id == cred
            assert dec.retry_delay_ms == (2000 if expected == "retry" else 0)
            assert dec.mutations == ()
            cur = dec.cursor

    for payload_4xx in (400, 422):
        cls_bad = classify_upstream_failure(status_code=payload_4xx, body_text="invalid payload")
        assert cls_bad.is_client_4xx is True
        assert cls_bad.force_next_leg is False
        dec_stop = step_error_script(ErrorScriptCursor("CLI-1", "k1", 1, ("k1",)), cls_bad, None, available_keys=keys, now=100.0)
        assert dec_stop.directive == "stop"


def test_persist_credential_success_clears_stale_error_and_expired_cooldown(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_creds import update_credential_status

    db = tmp_path / "es_cls_clear.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        c_act = add_leg_credential(conn, "P-1", {"label": "ActiveStale", "secret": "sk-act-111111"})
        c_exp = add_leg_credential(conn, "P-1", {"label": "ExpiredCD", "secret": "sk-exp-222222"})
        update_credential_status(conn, c_act["id"], status="active", last_error="stale 429")
        update_credential_status(conn, c_exp["id"], status="cooldown", cooldown_until=90.0, last_error="429 cooldown")

    persist_credential_success(db, c_act["id"], 100.0)
    persist_credential_success(db, c_exp["id"], 100.0)
    with transaction(db) as conn:
        r_act = conn.execute("SELECT status, cooldown_until, last_error, total_requests FROM leg_credentials WHERE id = ?", (c_act["id"],)).fetchone()
        r_exp = conn.execute("SELECT status, cooldown_until, last_error, total_requests FROM leg_credentials WHERE id = ?", (c_exp["id"],)).fetchone()
        assert tuple(r_act) == ("active", 0.0, "", 1)
        assert tuple(r_exp) == ("active", 0.0, "", 1)


def test_classify_upstream_relay_pool_errors_as_5xx_and_keep_genuine_4xx() -> None:
    from app.atoms.L2_domain.error_script_engine import step_error_script

    xingchi_msg = (
        '{"error":{"message":"gpt-6.1-sol requires Responses for tool calls; '
        'this account only supports Chat Completions","type":"invalid_request_error"}}'
    )
    c400_sse = classify_upstream_failure(status_code=400, body_text=xingchi_msg, sse_terminal=True)
    assert c400_sse.error_class == "5xx"
    assert c400_sse.failure_kind == "upstream_relay_error"
    assert c400_sse.status_code == 400
    assert c400_sse.is_client_4xx is False

    c502 = classify_upstream_failure(status_code=502, body_text=xingchi_msg)
    assert c502.error_class == "5xx"
    assert c502.failure_kind == "upstream_relay_error"
    assert c502.status_code == 502
    assert c502.is_client_4xx is False

    c_fwd = classify_upstream_failure(status_code=None, body_text="Unable to forward upstream stream", sse_terminal=True)
    assert c_fwd.error_class == "5xx"
    assert c_fwd.failure_kind == "upstream_relay_error"
    assert c_fwd.status_code == 502
    assert c_fwd.is_client_4xx is False

    c_enc = classify_upstream_failure(
        status_code=400,
        body_text="The encrypted content could not be verified by the upstream backend.",
    )
    assert c_enc.error_class == "5xx"
    assert c_enc.failure_kind == "upstream_relay_error"
    assert c_enc.is_client_4xx is False

    # Standard script retries once then moves to next_leg (never stops like 4xx)
    cur = ErrorScriptCursor("XING-1", "k1", 1, ("k1",))
    keys = [{"id": "k1", "status": "active", "key_generation": 1}]
    dec1 = step_error_script(cur, c400_sse, None, available_keys=keys, now=100.0)
    assert dec1.directive == "retry"
    dec2 = step_error_script(dec1.cursor, c400_sse, None, available_keys=keys, now=101.0)
    assert dec2.directive == "next_leg"

    # Auth / 429 / turn_limit take precedence over relay-pool markers
    assert classify_upstream_failure(status_code=401, body_text="upstream_error").error_class == "key_exhausted"
    assert classify_upstream_failure(status_code=429, body_text="upstream_error").error_class == "429"
    assert classify_upstream_failure(status_code=400, body_text="max turns limit reached; upstream_error").error_class == "turn_limit"

    # Genuine client 400 error still classifies as 4xx
    c_real_400 = classify_upstream_failure(
        status_code=400,
        body_text='{"error":{"message":"Invalid temperature: must be between 0 and 2"}}',
    )
    assert c_real_400.error_class == "4xx"
    assert c_real_400.failure_kind == "4xx"
    assert c_real_400.is_client_4xx is True
