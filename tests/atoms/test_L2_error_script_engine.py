"""Tests for L2_domain/error_script_engine."""
from __future__ import annotations

from datetime import datetime, timezone
from dataclasses import replace
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import DEFAULT_ERROR_SCRIPT
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotCredential
from app.atoms.L2_domain.error_script_engine import (
    ERROR_CLASSES,
    PRESET_SCRIPTS,
    STEP_ACTIONS,
    VALID_PRESETS,
    ErrorScriptCursor,
    ErrorScriptValidationError,
    classify_upstream_failure,
    is_insufficient_funds,
    next_reset_ts,
    normalize_error_script,
    sanitize_error_message,
    step_error_script,
    validate_error_script,
)


@pytest.mark.parametrize('status,body,billing,action,mutation', [
    (401, '{"code":"USER_INACTIVE"}', 'topup', 'next_key', 'dead'),
    (401, '{"error":{"code":"USER_INACTIVE"}}', 'topup', 'next_key', 'dead'),
    (401, '{"message":"USER_INACTIVE"}', 'topup', 'stop', None),
    (401, '', 'topup', 'stop', None),
    (403, 'permission denied', 'topup', 'stop', None),
    (403, 'client_not_allowed', 'topup', 'stop', None),
    (429, 'rate limit', 'topup', 'next_key', 'cooldown'),
    (429, '{"error":{"code":"insufficient_quota"}}', 'subscription', 'next_leg', None),
    (402, 'insufficient_balance', 'subscription', 'next_leg', None),
    (400, '{"error":{"code":"invalid_request_error"}}', 'topup', 'stop', None),
    (422, 'bad payload', 'topup', 'stop', None),
    (503, '{"error":{"code":"content_policy_violation"}}', 'topup', 'stop', None),
    (400, '{"error":{"code":"request_loop_detected"}}', 'topup', 'next_leg', None),
    (400, '{"error":{"type":"upstream_error"}}', 'topup', 'retry', None),
    (500, 'service unavailable', 'topup', 'retry', None),
    (429, 'max turns exceeded', 'topup', 'next_leg', None),
])
def test_stream_script_guards(status, body, billing, action, mutation):
    from app.atoms.L2_domain.error_script_engine import guard_stream_failure

    cls = classify_upstream_failure(status_code=status, body_text=body, billing_mode=billing)
    guarded = guard_stream_failure(cls, status=status, body=body, exc=None)
    cur = ErrorScriptCursor('leg', 'k1', 1, ('k1',))
    dec = step_error_script(cur, guarded, PRESET_SCRIPTS['standard'], ('k1', 'k2'), unified=True)
    assert dec.directive == action
    assert [m.target_status for m in dec.mutations] == ([mutation] if mutation else [])
    assert (dec.provider_quota_until is not None) == (billing == 'subscription')


@pytest.mark.parametrize('status', [404, 405])
@pytest.mark.parametrize('custom', [False, True])
def test_stream_guard_preserves_4xx_script_control(status, custom):
    from app.atoms.L2_domain.error_script_engine import FailureClassification, guard_stream_failure

    cls = FailureClassification('4xx', '4xx', status, is_client_4xx=True)
    guarded = guard_stream_failure(cls, status=status, body='model_not_found', exc=None)
    assert not guarded.force_next_leg and not guarded.force_stop
    steps = [{'action': 'next_key'}, {'action': 'stop'}]
    script = {'4xx': steps}
    if custom:
        script = {'4xx': [{'action': 'stop'}], 'custom_rules': [
            {'id': 'missing-model', 'enabled': True, 'status_codes': [status], 'steps': steps}]}
    dec = step_error_script(ErrorScriptCursor('leg', 'k1', 1, ('k1',)), guarded, script, ('k1', 'k2'), unified=True)
    assert dec.directive == 'next_key' and dec.next_cred_id == 'k2' and not dec.mutations
    assert dec.matched_rule_id == ('missing-model' if custom else '')


@pytest.mark.parametrize('custom', [False, True])
def test_http_client_policy_guard_preserves_script_and_limits(custom):
    from types import SimpleNamespace
    from app.atoms.L2_domain.error_script_engine import guard_stream_failure

    cls = classify_upstream_failure(status_code=403, body_text='client_not_allowed')
    guarded = guard_stream_failure(cls, status=403, body='client_not_allowed', exc=None)
    assert guarded == cls and not guarded.force_stop and not guarded.force_next_leg
    steps = [{'action': 'next_key'}, {'action': 'stop'}]
    script = {'4xx': steps}
    if custom:
        script = {'4xx': [{'action': 'stop'}], 'custom_rules': [
            {'id': 'client-policy', 'status_codes': [403], 'body_pattern': 'client_not_allowed', 'steps': steps}]}
    dec = step_error_script(ErrorScriptCursor('leg', 'k1', 1, ('k1',)), guarded, script, ('k1', 'k2'),
                            body_text='client_not_allowed', unified=True)
    assert dec.directive == 'next_key' and not dec.mutations
    assert dec.matched_rule_id == ('client-policy' if custom else '')
    assert guard_stream_failure(cls, status=403, body='', exc=None, limited=True).force_stop
    assert guard_stream_failure(replace(cls, force_stop=True), status=403, body='', exc=None).force_stop
    for terminal in (None, {'code': 'client_not_allowed', 'status_code': 403}):
        exc = SimpleNamespace(sse_terminal=True, terminal_error=terminal)
        assert guard_stream_failure(cls, status=403, body='client_not_allowed', exc=exc).force_stop


def test_loop_skips_custom_rule_and_key_mutations():
    from app.atoms.L2_domain.error_script_engine import FailureClassification
    script = {'custom_rules': [{'id': 'any', 'enabled': True, 'status_codes': [400],
        'steps': [{'action': 'mark_key_dead'}, {'action': 'next_key'}]}]}
    cls = FailureClassification('5xx', 'upstream_route_loop', 400, force_next_leg=True)
    dec = step_error_script(ErrorScriptCursor('leg', 'key', 1, ('key',)), cls, script, ['key', 'other'])
    assert dec.directive == 'next_leg' and not dec.mutations and not dec.matched_rule_id


@pytest.mark.parametrize('status,body,billing,allowed', [
    (403, '{"error":{"code":"insufficient_quota","type":"permission_error"}}', 'subscription', True),
    (403, '{"error":{"code":"insufficient_balance"}}', 'subscription', True),
    (403, '{"error":{"message":"quoted insufficient_quota"}}', 'subscription', False),
    (403, '{"error":{"code":"insufficient_quota","type":"content_policy_violation"}}', 'subscription', False),
    (403, '{"error":{"code":"insufficient_quota","status_code":401}}', 'subscription', False),
    (403, '{"error":{"code":"insufficient_quota"}}', 'topup', False),
    (401, '{"error":{"code":"insufficient_quota"}}', 'subscription', False),
    (403, 'permission denied', 'subscription', False),
])
def test_guard_preserves_only_confirmed_403_subscription_quota(status, body, billing, allowed):
    from app.atoms.L2_domain.error_script_engine import guard_stream_failure

    cls = classify_upstream_failure(status_code=status, body_text=body, billing_mode=billing, now=100)
    guarded = guard_stream_failure(cls, status=status, body=body, exc=None)
    if allowed:
        assert guarded is cls
        assert guarded.failure_kind == 'provider_quota_exhausted' and guarded.force_next_leg
    else:
        assert guarded.force_stop
    script = {'custom_rules': [{'id': 'deny', 'enabled': True, 'status_codes': [status],
                               'steps': [{'action': 'mark_key_dead'}, {'action': 'next_key'}]}]}
    decision = step_error_script(ErrorScriptCursor('leg', 'k1', 1, ('k1',)), guarded, script, ('k1', 'k2'), unified=True)
    assert decision.directive == ('next_leg' if allowed else 'stop')
    assert decision.provider_quota_until == (cls.quota_exhausted_until if allowed else None)
    assert not decision.mutations and not decision.matched_rule_id
    if allowed:
        assert guard_stream_failure(replace(cls, force_stop=True), status=status, body=body, exc=None).force_stop
        assert guard_stream_failure(cls, status=status, body=body, exc=None, limited=True).force_stop


def test_presets_and_constants_match_ui_and_repo() -> None:
    assert ERROR_CLASSES == ("5xx", "429", "4xx", "timeout", "stream_error", "key_exhausted", "turn_limit")
    assert STEP_ACTIONS == ("retry", "cooldown_key", "mark_key_dead", "next_key", "next_leg", "stop")
    assert VALID_PRESETS == ("standard", "persistent", "fail_fast", "custom")
    assert PRESET_SCRIPTS["standard"] == DEFAULT_ERROR_SCRIPT

    for preset_name in ("standard", "persistent", "fail_fast"):
        norm = normalize_error_script(None, preset=preset_name)
        errs, warns = validate_error_script(norm)
        assert errs == []
        assert warns == []


def test_normalization_dict_string_cli_list_and_empty_preservation() -> None:
    # String step shorthand in dict
    norm_str = normalize_error_script(
        {
            "5xx": ["retry(2)", "next_leg"],
            "429": ["cooldown_key(20s)", "next_key", "next_leg"],
        },
        preset="standard",
    )
    assert norm_str["5xx"] == [{"action": "retry", "times": 2}, {"action": "next_leg"}]
    assert norm_str["429"] == [{"action": "cooldown_key", "seconds": 20}, {"action": "next_key"}, {"action": "next_leg"}]
    assert norm_str["4xx"] == [{"action": "stop"}]

    # CLI list shorthand & JSON string
    cli_json = '[{"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"}, {"on": "429", "action": "cooldown_key", "seconds": 10, "then": ["next_key", "next_leg"]}]'
    norm_cli = normalize_error_script(cli_json, preset="fail_fast")
    assert norm_cli["5xx"] == [{"action": "retry", "times": 1}, {"action": "next_leg"}]
    assert norm_cli["429"] == [{"action": "cooldown_key", "seconds": 10}, {"action": "next_key"}, {"action": "next_leg"}]
    assert norm_cli["timeout"] == [{"action": "stop"}]

    # Explicit empty class preserved so validate_error_script catches it
    norm_empty = normalize_error_script({"5xx": []}, preset="standard")
    assert norm_empty["5xx"] == []
    errs, _ = validate_error_script(norm_empty)
    assert errs != []

    # Invalid inputs raise ErrorScriptValidationError
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script("{bad json")
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"unknown_class": [{"action": "stop"}]})
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"5xx": [{"action": "bogus_action"}]})
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script(None, preset="custom")


def test_validate_error_script_rules_and_warnings() -> None:
    base = normalize_error_script(None, preset="standard")

    # Non-terminal last step
    bad_tail = {**base, "5xx": [{"action": "retry", "times": 1}]}
    errs, _ = validate_error_script(bad_tail)
    assert any("5xx" in e for e in errs)

    # mark_key_dead at end or followed by retry -> error
    bad_dead_end = {**base, "key_exhausted": [{"action": "mark_key_dead"}]}
    errs_end, _ = validate_error_script(bad_dead_end)
    assert errs_end != []

    bad_dead_follow = {**base, "key_exhausted": [{"action": "mark_key_dead"}, {"action": "retry", "times": 1}, {"action": "next_leg"}]}
    errs_follow, _ = validate_error_script(bad_dead_follow)
    assert errs_follow != []

    # stream_error with retry -> valid with warning
    warn_stream = {**base, "stream_error": [{"action": "retry", "times": 1}, {"action": "stop"}]}
    errs_w, warns_w = validate_error_script(warn_stream)
    assert errs_w == []
    assert len(warns_w) == 1


def test_classification_priority_and_next_reset_ts() -> None:
    # stream_started overrides everything
    c_stream = classify_upstream_failure(status_code=500, is_timeout=True, stream_started=True)
    assert c_stream.error_class == "stream_error"
    assert c_stream.force_stop is True

    # Timeout
    c_to = classify_upstream_failure(exc=TimeoutError("read timeout"))
    assert c_to.error_class == "timeout"
    assert c_to.failure_kind == "timeout"

    # Subscription 402 & 403 insufficient funds -> provider_quota_exhausted
    now_dt = datetime(2026, 2, 15, 12, 0, tzinfo=timezone.utc).timestamp()
    c_sub = classify_upstream_failure(status_code=402, billing_mode="subscription", reset_day=31, now=now_dt)
    assert c_sub.error_class == "key_exhausted"
    assert c_sub.failure_kind == "provider_quota_exhausted"
    assert c_sub.force_next_leg is True
    assert c_sub.quota_exhausted_until is not None and c_sub.quota_exhausted_until > now_dt
    # Feb 2026 has 28 days -> clamped to Feb 28 00:00Z
    assert c_sub.quota_exhausted_until == datetime(2026, 2, 28, 0, 0, tzinfo=timezone.utc).timestamp()

    assert is_insufficient_funds('{"error":{"code":"insufficient_quota"}}') is True
    assert is_insufficient_funds("Số dư đã hết") is True
    assert is_insufficient_funds("余额不足") is True

    c_sub_vi = classify_upstream_failure(status_code=403, body_text="số dư đã hết", billing_mode="subscription", reset_day=1, now=now_dt)
    assert c_sub_vi.failure_kind == "provider_quota_exhausted"
    # Dec -> Jan rollover check
    dec_ts = datetime(2026, 12, 20, 5, 0, tzinfo=timezone.utc).timestamp()
    assert next_reset_ts(10, now=dec_ts) == datetime(2027, 1, 10, 0, 0, tzinfo=timezone.utc).timestamp()

    # Topup 402 -> key_exhausted; 401/403 -> credential_failure
    c_topup_402 = classify_upstream_failure(status_code=402, billing_mode="topup")
    assert c_topup_402.failure_kind == "key_exhausted"
    assert c_topup_402.force_next_leg is False

    c_oauth = classify_upstream_failure(status_code=401, is_oauth=True)
    assert c_oauth.failure_kind == "credential_failure"
    assert c_oauth.is_oauth is True

    assert classify_upstream_failure(status_code=429).error_class == "429"
    c_4xx = classify_upstream_failure(status_code=422)
    assert c_4xx.error_class == "4xx" and c_4xx.is_client_4xx is True
    assert classify_upstream_failure(status_code=502).error_class == "5xx"
    assert classify_upstream_failure(status_code=None, exc=OSError("conn reset")).error_class == "5xx"


def _cred(cid: str, *, gen: int = 1, status: str = "active", cd: float = 0.0) -> SnapshotCredential:
    return SnapshotCredential(cid, "leg-1", "api_key", cid, "enc", "sk-••••••••1234", "fp", gen, "", "", 0.0, status, cd, 0)


def test_step_error_script_cursor_has_no_implicit_attempt_caps_and_checks_key_generation() -> None:
    std = PRESET_SCRIPTS["standard"]
    keys = [_cred("k1", gen=1), _cred("k2", gen=1), _cred("k3", gen=1)]

    # 5xx on standard: retry once, then next_leg
    cur = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=0, leg_attempts=0, total_attempts=0)
    c500 = classify_upstream_failure(status_code=500)
    d1 = step_error_script(cur, c500, std, keys, current_key_generation=1, now=100.0)
    assert d1.directive == "retry"
    assert d1.cursor.key_retry_count == 1
    d2 = step_error_script(d1.cursor, c500, std, keys, current_key_generation=1, now=101.0)
    assert d2.directive == "next_leg"

    # 429 on standard: cooldown_key(15s) + next_key -> k2, resets key_retry_count
    cur_429 = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=2, leg_attempts=1, total_attempts=1)
    d_429 = step_error_script(cur_429, classify_upstream_failure(status_code=429), std, keys, current_key_generation=1, now=100.0)
    assert d_429.directive == "next_key"
    assert d_429.next_cred_id == "k2"
    assert d_429.cursor.key_retry_count == 0
    assert d_429.mutations[0].target_status == "cooldown"
    assert d_429.mutations[0].cooldown_until == 115.0
    assert d_429.mutations[0].applied is True

    # Stale key_generation skips mutation
    d_stale = step_error_script(cur_429, classify_upstream_failure(status_code=402), std, keys, current_key_generation=2, now=100.0)
    assert d_stale.mutations[0].target_status == "dead"
    assert d_stale.mutations[0].applied is False
    assert d_stale.mutations[0].skipped_stale_generation is True

    # Subscription provider_quota_exhausted protects key (no mutations) and jumps next_leg
    c_sub = classify_upstream_failure(status_code=402, billing_mode="subscription", reset_day=15, now=100.0)
    d_sub = step_error_script(cur, c_sub, std, keys, current_key_generation=1, now=100.0)
    assert d_sub.directive == "next_leg"
    assert d_sub.mutations == ()
    assert d_sub.provider_quota_until == c_sub.quota_exhausted_until

    # OAuth 401 -> reauth_required instead of dead
    c_oa = classify_upstream_failure(status_code=401, is_oauth=True)
    d_oa = step_error_script(cur, c_oa, std, keys, current_key_generation=1, now=100.0)
    assert d_oa.mutations[0].target_status == "reauth_required"
    assert d_oa.directive == "next_key"

    # Both counters may exceed the historical thresholds; the script remains authoritative.
    cur_retry = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=6, leg_attempts=6, total_attempts=24)
    many_retries = {"5xx": [{"action": "retry", "times": 10}, {"action": "next_leg"}]}
    d_retry = step_error_script(cur_retry, c500, many_retries, keys, current_key_generation=1, now=100.0)
    assert d_retry.directive == "retry"
    assert d_retry.cursor.total_attempts == 25

    cur_key = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=0, leg_attempts=6, total_attempts=24)
    d_key = step_error_script(cur_key, classify_upstream_failure(status_code=429), std, keys,
                              current_key_generation=1, now=100.0)
    assert d_key.directive == "next_key" and d_key.next_cred_id == "k2"

    cur_next = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=1, leg_attempts=5, total_attempts=23)
    d_next = step_error_script(cur_next, c500, std, keys, current_key_generation=1, now=100.0)
    assert d_next.directive == "next_leg" and d_next.cap_reached is None


def test_sanitize_error_message_redacts_secrets() -> None:
    assert sanitize_error_message(None) == ""
    err = RuntimeError("Upstream failed with Bearer sk-secret-12345678 and custom-key-xyz999")
    cleaned = sanitize_error_message(err, known_secrets=["custom-key-xyz999"], max_length=200)
    assert "sk-secret-12345678" not in cleaned
    assert "custom-key-xyz999" not in cleaned
    assert "[REDACTED]" in cleaned
    assert cleaned.startswith("RuntimeError:")
    assert len(sanitize_error_message("x" * 100, max_length=20)) == 20


def test_step_error_script_preserves_next_leg_after_many_attempts() -> None:
    keys = [_cred("k1", gen=1)]
    cur = ErrorScriptCursor("leg-1", "k1", 1, ("k1",), key_retry_count=1, leg_attempts=5, total_attempts=5)
    dec = step_error_script(cur, classify_upstream_failure(status_code=500), PRESET_SCRIPTS["standard"], keys)
    assert dec.directive == "next_leg"
    assert dec.cap_reached is None


def test_step_error_script_turn_limit_force_next_leg_respects_stop_and_safe_fallback() -> None:
    from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure as classify_tl

    keys = [_cred("k1", gen=1), _cred("k2", gen=1)]
    cur = ErrorScriptCursor("leg-1", "k1", 1, ("k1",))
    cls = classify_tl(status_code=429, body_text="max turns exceeded", turn_limit_force_next_leg=True)
    assert cls.error_class == "turn_limit" and cls.force_next_leg is True

    dec_stop = step_error_script(cur, cls, {"turn_limit": [{"action": "stop"}]}, keys, current_key_generation=1, now=100.0)
    assert dec_stop.directive == "stop"
    assert dec_stop.script_action == "stop"
    assert dec_stop.mutations == ()

    dec_next = step_error_script(cur, cls, {"turn_limit": [{"action": "next_leg"}]}, keys, current_key_generation=1, now=100.0)
    assert dec_next.directive == "next_leg"
    assert dec_next.script_action == "next_leg"
    assert dec_next.mutations == ()

    dec_safe = step_error_script(
        cur, cls, {"turn_limit": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}]},
        keys, current_key_generation=1, now=100.0,
    )
    assert dec_safe.directive == "next_leg"
    assert dec_safe.script_action == "next_leg"
    assert dec_safe.mutations == ()
