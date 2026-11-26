"""Unit tests for L2_domain/error_script_custom_rules and custom-rule engine integration."""
from __future__ import annotations

import pytest

from app.atoms.L2_domain.error_script_custom_rules import (
    clear_all_failure_streaks,
    compute_retry_delay_ms,
    match_custom_error_rule,
    parse_retry_after_seconds,
    peek_cred_failures,
    record_cred_failure,
    reset_cred_failures,
)
from app.atoms.L2_domain.error_script_engine import (
    ErrorScriptCursor,
    ErrorScriptValidationError,
    classify_upstream_failure,
    normalize_error_script,
    step_error_script,
    validate_error_script,
)


def test_normalize_and_validate_custom_rules_and_step_extras() -> None:
    norm = normalize_error_script(
        {
            "5xx": [{"action": "retry", "times": 2, "delay_ms": 1000, "backoff": "exponential"}, {"action": "next_leg"}],
            "429": [
                {"action": "cooldown_key", "seconds": 15, "respect_retry_after": True, "after_failures": 3},
                {"action": "next_key"},
                {"action": "next_leg"},
            ],
            "auto_lock_keys": False,
            "custom_rules": [
                {
                    "id": "r-402",
                    "name": "402 billing",
                    "status_codes": "402, 4xx",
                    "body_pattern": "re:insufficient|quota",
                    "steps": [{"action": "mark_key_dead", "after_failures": 2}, {"action": "next_leg"}],
                },
            ],
        },
        preset="standard",
    )
    assert norm["auto_lock_keys"] is False
    assert norm["5xx"][0] == {"action": "retry", "times": 2, "delay_ms": 1000, "backoff": "exponential"}
    assert norm["429"][0] == {"action": "cooldown_key", "seconds": 15, "respect_retry_after": True, "after_failures": 3}
    assert len(norm["custom_rules"]) == 1
    assert norm["custom_rules"][0]["status_codes"] == [402, "4xx"]
    assert validate_error_script(norm) == ([], [])

    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"custom_rules": [{"status_codes": [], "body_pattern": "", "steps": ["next_leg"]}]})
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"custom_rules": [{"status_codes": [400], "body_pattern": "re:[unclosed", "steps": ["next_leg"]}]})

    errs, _ = validate_error_script(
        {"custom_rules": [{"id": "bad", "status_codes": [401], "steps": [{"action": "mark_key_dead"}]}]},
    )
    assert any("mark_key_dead" in e for e in errs)


def test_match_custom_error_rule_priority_codes_regex_and_disabled() -> None:
    script = normalize_error_script(
        {
            "custom_rules": [
                {"id": "disabled-r", "enabled": False, "status_codes": [403], "steps": ["stop"]},
                {"id": "waf-403", "status_codes": [403], "body_pattern": "re:cloudflare|ray id", "steps": ["next_leg"]},
                {"id": "any-4xx", "status_codes": ["4xx"], "body_pattern": "", "steps": ["stop"]},
                {"id": "body-only", "status_codes": [], "body_pattern": "model_overloaded", "steps": ["next_leg"]},
            ],
        },
    )
    m1 = match_custom_error_rule(script, status_code=403, body_text="Blocked by Cloudflare Ray ID 123")
    assert m1 is not None and m1["id"] == "waf-403"

    m2 = match_custom_error_rule(script, status_code=403, body_text="plain forbidden")
    assert m2 is not None and m2["id"] == "any-4xx"

    m3 = match_custom_error_rule(script, status_code=529, body_text="Error: MODEL_OVERLOADED upstream")
    assert m3 is not None and m3["id"] == "body-only"

    assert match_custom_error_rule(script, status_code=403, body_text="Cloudflare", stream_started=True) is None


def test_parse_retry_after_seconds_and_compute_retry_delay_ms() -> None:
    assert parse_retry_after_seconds({"Retry-After": "42"}, now=1000.0) == 42.0
    assert parse_retry_after_seconds({"retry-after": "0.2"}, now=1000.0, min_s=1.0) == 1.0
    assert parse_retry_after_seconds({"Retry-After": "99999"}, now=1000.0, max_s=3600.0) == 3600.0
    assert parse_retry_after_seconds({"Retry-After": "Wed, 21 Oct 2015 07:28:30 GMT"}, now=1445412480.0) == 30.0
    assert parse_retry_after_seconds({"Retry-After": "invalid"}, now=1000.0) is None

    step_exp = {"action": "retry", "times": 3, "delay_ms": 1000, "backoff": "exponential"}
    assert compute_retry_delay_ms(step_exp, 0) == 1000
    assert compute_retry_delay_ms(step_exp, 1) == 2000
    assert compute_retry_delay_ms(step_exp, 2) == 4000
    step_fix = {"action": "retry", "times": 2, "delay_ms": 750, "backoff": "fixed"}
    assert compute_retry_delay_ms(step_fix, 2) == 750


def test_cred_failure_streak_tracker_and_reset() -> None:
    clear_all_failure_streaks()
    assert peek_cred_failures("cred-a", "leg-1") == 0
    assert record_cred_failure("cred-a", "leg-1") == 1
    assert record_cred_failure("cred-a", "leg-1") == 2
    assert peek_cred_failures("cred-a", "leg-1") == 2
    reset_cred_failures("cred-a")
    assert peek_cred_failures("cred-a", "leg-1") == 0


def test_step_error_script_with_custom_rules_retry_after_threshold_and_auto_lock() -> None:
    keys = [{"id": "k1", "status": "active", "key_generation": 1}, {"id": "k2", "status": "active", "key_generation": 1}]
    cur = ErrorScriptCursor("L-1", "k1", 1, ("k1",))

    script = normalize_error_script(
        {
            "429": [
                {"action": "cooldown_key", "seconds": 15, "respect_retry_after": True, "after_failures": 2},
                {"action": "next_key"},
                {"action": "next_leg"},
            ],
            "custom_rules": [
                {
                    "id": "c-402",
                    "name": "402 retry then next leg",
                    "status_codes": [402],
                    "steps": [{"action": "retry", "times": 1, "delay_ms": 500}, {"action": "next_leg"}],
                },
            ],
        },
    )

    # 1) Custom rule overrides default 402 -> key_exhausted dead marking
    cls_402 = classify_upstream_failure(status_code=402, body_text="insufficient balance")
    dec_402 = step_error_script(cur, cls_402, script, keys, now=100.0, body_text="insufficient balance")
    assert dec_402.directive == "retry"
    assert dec_402.retry_delay_ms == 500
    assert dec_402.matched_rule_id == "c-402"
    assert dec_402.mutations == ()

    # 2) 429 with after_failures=2: failure #1 skips cooldown, failure #2 applies Retry-After=45s
    cls_429 = classify_upstream_failure(status_code=429, body_text="rate limit")
    dec_f1 = step_error_script(
        cur, cls_429, script, keys, now=100.0, response_headers={"Retry-After": "45"}, consecutive_failures=1,
    )
    assert dec_f1.directive == "next_key"
    assert dec_f1.mutations == ()

    dec_f2 = step_error_script(
        cur, cls_429, script, keys, now=100.0, response_headers={"Retry-After": "45"}, consecutive_failures=2,
    )
    assert dec_f2.directive == "next_key"
    assert len(dec_f2.mutations) == 1
    assert dec_f2.mutations[0].target_status == "cooldown"
    assert dec_f2.mutations[0].cooldown_until == 145.0

    # 3) auto_lock_keys=False skips all key locking even when consecutive_failures >= after_failures
    script_nolock = normalize_error_script({**script, "auto_lock_keys": False})
    dec_nolock = step_error_script(
        cur, cls_429, script_nolock, keys, now=100.0, response_headers={"Retry-After": "45"}, consecutive_failures=5,
    )
    assert dec_nolock.directive == "next_key"
    assert dec_nolock.mutations == ()


def test_redos_rejected_and_meta_preservation_round_trip(tmp_path) -> None:
    from app.atoms.L0_foundation.principal_auth import InvocationContext
    from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider, get_leg
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
    from app.atoms.L2_domain.draft_ops_legs import set_error_script
    from app.atoms.L2_domain.draft_ops_read import create_draft
    from app.atoms.L2_domain.draft_verify_commit import commit_draft, validate_draft

    with pytest.raises(ErrorScriptValidationError, match="unsafe nested quantifier regex"):
        normalize_error_script(
            {
                "custom_rules": [
                    {"id": "bad", "status_codes": [400], "body_pattern": "re:(a+)+$", "steps": [{"action": "next_leg"}]}
                ]
            },
            preset="standard",
        )

    base = {
        "auto_lock_keys": False,
        "custom_rules": [{"id": "r1", "status_codes": [402], "steps": [{"action": "next_leg"}]}],
    }
    norm_none = normalize_error_script(None, preset="standard", base_script=base)
    assert norm_none["auto_lock_keys"] is False and len(norm_none["custom_rules"]) == 1
    norm_cli_list = normalize_error_script([{"on": "5xx", "steps": [{"action": "stop"}]}], preset="standard", base_script=base)
    assert norm_cli_list["auto_lock_keys"] is False and len(norm_cli_list["custom_rules"]) == 1

    db = tmp_path / "es_roundtrip.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-5"})

    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1_res = create_draft(db, ctx)
    d1 = d1_res["draft_id"]
    full_on = {
        "5xx": [{"action": "next_leg"}], "429": [{"action": "next_leg"}], "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "next_leg"}], "key_exhausted": [{"action": "next_leg"}], "4xx": [{"action": "next_leg"}],
        "auto_lock_keys": False,
        "custom_rules": [{"id": "cr-1", "name": "R1", "status_codes": [402], "steps": [{"action": "next_leg"}]}],
    }
    set_error_script(db, ctx, d1, leg_id="P-1", preset="custom", rules=full_on)
    assert validate_draft(db, d1, ctx=ctx).valid is True
    commit_draft(db, ctx, d1, base_version=d1_res["base_version"])
    with read_connection(db) as rx:
        leg1 = get_leg(rx, "P-1")
    assert leg1["error_script"]["auto_lock_keys"] is False
    assert len(leg1["error_script"]["custom_rules"]) == 1

    d2_res = create_draft(db, ctx)
    d2 = d2_res["draft_id"]
    full_off = {k: full_on[k] for k in ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")}
    set_error_script(db, ctx, d2, leg_id="P-1", preset="standard", rules=full_off)
    commit_draft(db, ctx, d2, base_version=d2_res["base_version"])
    with read_connection(db) as rx:
        leg2 = get_leg(rx, "P-1")
    assert "auto_lock_keys" not in leg2["error_script"]
    assert "custom_rules" not in leg2["error_script"]


def test_step_error_script_skips_custom_rules_on_turn_limit_quota_and_maps_oauth_dead() -> None:
    script = normalize_error_script(
        {
            "429": [{"action": "mark_key_dead"}, {"action": "next_leg"}],
            "turn_limit": [{"action": "next_leg"}],
            "custom_rules": [{"id": "c-429", "name": "Mask429", "status_codes": [429], "steps": [{"action": "stop"}]}],
        },
        preset="standard",
    )
    keys = [{"id": "k1", "key_generation": 1}, {"id": "k2", "key_generation": 1}]
    cur = ErrorScriptCursor("P-1", "k1", 1, ("k1",), 0, 0, 0)

    cls_tl = classify_upstream_failure(status_code=429, body_text="max turns hit", turn_limit_patterns=("max turns hit",))
    dec_tl = step_error_script(cur, cls_tl, script, keys, now=100.0)
    assert dec_tl.matched_rule_id == "" and dec_tl.directive == "next_leg"

    cls_quota = classify_upstream_failure(status_code=429, body_text="insufficient_quota", billing_mode="subscription", reset_day=15, now=1000.0)
    dec_quota = step_error_script(cur, cls_quota, script, keys, now=1000.0)
    assert dec_quota.matched_rule_id == "" and dec_quota.provider_quota_until is not None

    cls_oauth = classify_upstream_failure(status_code=401, body_text="unauthorized", is_oauth=True)
    script_no_cr = {k: v for k, v in script.items() if k != "custom_rules"}
    dec_oauth = step_error_script(cur, cls_oauth, script_no_cr, keys, now=100.0)
    assert dec_oauth.mutations and dec_oauth.mutations[0].target_status == "reauth_required"
