"""Unit tests for L2_domain/turn_limit_policy (Atom #102)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
from app.atoms.L2_domain.turn_limit_policy import (
    DEFAULT_TURN_LIMIT_MARKERS,
    build_turn_limit_400_payload,
    classify_turn_limit_gate_reason,
    evaluate_turn_limit_gate,
    is_credential_turn_usable,
    is_template_stop_on_turn_limit,
    is_turn_limit_error,
    resolve_reactive_exhaust_scope,
)


def test_is_turn_limit_error_default_markers_and_status_filter() -> None:
    assert "max turns" in DEFAULT_TURN_LIMIT_MARKERS
    assert is_turn_limit_error(400, "Exceeded the maximum number of turns (20)")
    assert is_turn_limit_error(429, "turn_limit exceeded for this prompt")
    assert is_turn_limit_error(403, "Too Many Turns in conversation")
    assert is_turn_limit_error(0, "max_turns reached")
    assert not is_turn_limit_error(500, "max turns exceeded")
    assert not is_turn_limit_error(404, "turn limit exceeded")
    assert not is_turn_limit_error(429, "Rate limit per minute exceeded")
    assert not is_turn_limit_error(400, "")


def test_is_turn_limit_error_custom_patterns_and_invalid_regex_safe() -> None:
    assert is_turn_limit_error(400, "custom prompt cap hit", ["Prompt Cap Hit"])
    assert is_turn_limit_error(429, "turn=21/20 exceeded", ["re:turn=\\d+/\\d+\\s+exceeded"])
    # Invalid regex is skipped safely without crashing
    assert not is_turn_limit_error(400, "normal validation error", ["re:[unclosed", "missing"])


@pytest.mark.parametrize('status,body,accepted', [
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'message': 'Cap'}}, True),
    (400, {'code': 'session_turn_limit_exceeded'}, True),
    (403, {'error': {'http_status': 403, 'code': 'session_turn_limit_exceeded'}}, True),
    (429, {'response': {'error': {'status_code': '429', 'code': 'session_turn_limit_exceeded'}}}, True),
    (502, {'error': {'code': 'session_turn_limit_exceeded'}}, True),
    (400, {'error': {'type': 'session_turn_limit_exceeded'}}, False),
    (400, {'error': {'upstream_code': 'session_turn_limit_exceeded'}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'type': 'invalid_request_error'}}, True),
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'type': 'permission_error'}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'status_code': 429}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded'}, 'response': {'error': {'code': 'insufficient_quota'}}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded'}, 'response': {'error': {'code': 'invalid_request_error'}}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded'}, 'response': {'error': {'code': 'session_turn_limit_exceeded'}}}, True),
    (401, {'error': {'code': 'session_turn_limit_exceeded'}}, False),
    (404, {'error': {'code': 'session_turn_limit_exceeded'}}, False),
    (500, {'error': {'code': 'session_turn_limit_exceeded'}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'upstream_code': 'content_policy_violation'}}, False),
    (400, {'error': {'code': 'session_turn_limit_exceeded', 'message': 'Other'}, 'message': 'Cap'}, True),
    (400, {'message': 'ordinary invalid input'}, False),
    (400, '{"code":"session_turn_limit_exceeded","code":"invalid_request_error"}', False),
    (400, {"code":"session_turn_limit_exceeded", "code":"invalid_request_error"}, False),
    (400, True, False),
    (400, {'response': {'error': {'code': 'session_turn_limit_exceeded'}}}, True),
])
def test_structured_terminal_turn_limit_requires_consistent_status_and_code(status, body, accepted) -> None:
    from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure

    terminal = body if isinstance(body, dict) else None
    assert is_turn_limit_error(status, body, sse_terminal=True, terminal_error=terminal) is accepted


def test_structured_terminal_turn_limit_rejects_surrounding_conflict() -> None:
    from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure

    terminal = {'status_code':400,'error':{'code':'session_turn_limit_exceeded', 'type':'permission_error'}}
    assert not is_turn_limit_error(400, 'Reached 105 turns', sse_terminal=True, terminal_error=terminal)
    assert classify_upstream_failure(status_code=400, body_text='Reached 105 turns', sse_terminal=True,
                                     exc=SimpleNamespace(sse_terminal=True, terminal_error=terminal)).is_client_4xx
    quoted = {'response':{'error':{'code':'session_turn_limit_exceeded', 'status_code':400}}}
    assert not is_turn_limit_error(400, json.dumps(quoted), sse_terminal=True, terminal_error=quoted)
    assert is_turn_limit_error(400, 'Reached 105 turns', sse_terminal=True,
                               terminal_error={'error':{'code':'session_turn_limit_exceeded', 'status_code':400}})
    assert not is_turn_limit_error(401, 'Reached 105 turns', sse_terminal=True,
                                  terminal_error={'error':{'code':'session_turn_limit_exceeded', 'status_code':401}})


def test_evaluate_turn_limit_gate_provider_and_leg_levels() -> None:
    prov = {"id": "p1", "max_requests_per_turn": 20, "allow_requests_per_turn": 18}
    leg = {"id": "L1", "provider_id": "p1", "max_requests_per_turn": 10, "allow_requests_per_turn": 8}

    assert evaluate_turn_limit_gate(leg, prov, None) == (True, "")
    snap_ok = TurnUsageSnapshot(provider_counts={"p1": 17}, leg_counts={"L1": 7})
    assert evaluate_turn_limit_gate(leg, prov, snap_ok) == (True, "")

    snap_leg_hit = TurnUsageSnapshot(provider_counts={"p1": 7}, leg_counts={"L1": 8})
    ok_leg, reason_leg = evaluate_turn_limit_gate(leg, prov, snap_leg_hit)
    assert not ok_leg and "Leg" in reason_leg and "8/10" in reason_leg

    snap_prov_hit = TurnUsageSnapshot(provider_counts={"p1": 18}, leg_counts={"L1": 2})
    ok_prov, reason_prov = evaluate_turn_limit_gate(leg, prov, snap_prov_hit)
    assert not ok_prov and "Provider" in reason_prov and "18/20" in reason_prov


def test_evaluate_turn_limit_gate_reactive_exhausted_flags() -> None:
    prov = {"id": "p1"}
    leg = {"id": "L1", "provider_id": "p1"}
    assert evaluate_turn_limit_gate(leg, prov, TurnUsageSnapshot(exhausted_providers=frozenset({"p1"})))[0] is False
    assert evaluate_turn_limit_gate(leg, prov, TurnUsageSnapshot(exhausted_legs=frozenset({"L1"})))[0] is False


def test_is_credential_turn_usable_checks_allow_fp_and_reactive() -> None:
    cred = {"id": "c1", "key_fingerprint": "fp-abc", "allow_requests_per_turn": 4}
    assert is_credential_turn_usable(cred, "L1", None) is True
    assert is_credential_turn_usable(cred, "L1", TurnUsageSnapshot(cred_counts={"c1": 3})) is True
    assert is_credential_turn_usable(cred, "L1", TurnUsageSnapshot(cred_counts={"c1": 4})) is False
    assert is_credential_turn_usable(cred, "L1", TurnUsageSnapshot(fp_counts={("L1", "fp-abc"): 4})) is False
    assert is_credential_turn_usable(cred, "L1", TurnUsageSnapshot(exhausted_creds=frozenset({"c1"}))) is False


def test_resolve_reactive_exhaust_scope_hierarchy() -> None:
    p_lim = {"id": "p1", "allow_requests_per_turn": 18}
    p_none = {"id": "p1", "allow_requests_per_turn": None}
    l_lim = {"id": "L1", "provider_id": "p1", "allow_requests_per_turn": 10}
    l_none = {"id": "L1", "provider_id": "p1", "allow_requests_per_turn": None}
    c_lim = {"cred_id": "c1", "allow_requests_per_turn": 5}
    c_none = {"cred_id": "c1", "allow_requests_per_turn": None}

    assert resolve_reactive_exhaust_scope(p_lim, l_lim, c_lim) == ("provider", "p1")
    assert resolve_reactive_exhaust_scope(p_none, l_lim, c_none) == ("leg", "L1")
    assert resolve_reactive_exhaust_scope(p_none, l_lim, c_lim) == ("credential", "c1")
    assert resolve_reactive_exhaust_scope(p_none, l_none, c_none) == ("credential", "c1")


def test_classify_turn_limit_gate_reason_all_levels() -> None:
    assert classify_turn_limit_gate_reason("Hết lượt prompt Provider (18/20, xoay ở 18)") == "provider"
    assert classify_turn_limit_gate_reason("Provider hết lượt prompt (upstream chặn)") == "provider"
    assert classify_turn_limit_gate_reason("Hết lượt prompt Leg (8/10, xoay ở 8)") == "leg"
    assert classify_turn_limit_gate_reason("Leg hết lượt prompt (upstream chặn)") == "leg"
    assert classify_turn_limit_gate_reason("Hết lượt prompt trên mọi key khả dụng") == "credential"
    assert classify_turn_limit_gate_reason("VISION Block") == ""
    assert classify_turn_limit_gate_reason("") == ""


def test_is_template_stop_on_turn_limit_and_400_payload() -> None:
    from types import SimpleNamespace

    assert is_template_stop_on_turn_limit(None) is False
    assert is_template_stop_on_turn_limit({}) is False
    assert is_template_stop_on_turn_limit({"stop_on_turn_limit": True}) is True
    assert is_template_stop_on_turn_limit(SimpleNamespace(stop_on_turn_limit=True)) is True
    assert is_template_stop_on_turn_limit(SimpleNamespace(stop_on_turn_limit=False)) is False

    msg, body = build_turn_limit_400_payload("Hết lượt prompt Leg (18/20)", leg_id="XING-1", template_name="AntiFlash")
    assert "400" in msg and "XING-1" == body["error"]["leg_id"] and body["error"]["template"] == "AntiFlash"
    assert body["error"]["code"] == "session_turn_limit_exceeded"
    assert "/compress" in msg and "/new" in msg


def test_session_scope_and_per_leg_error_script_turn_limit_policy() -> None:
    from app.atoms.L2_domain.turn_limit_policy import (
        is_leg_stop_on_turn_limit,
        resolve_reactive_exhaust_target,
        with_reactive_exhaust,
    )

    assert is_leg_stop_on_turn_limit({"error_script": {"turn_limit": [{"action": "stop"}]}}) is True
    assert is_leg_stop_on_turn_limit({"error_script": {"turn_limit": [{"action": "return_400"}]}}) is True
    assert is_leg_stop_on_turn_limit({"error_script": {"turn_limit": [{"action": "next_leg"}]}}) is False
    assert is_leg_stop_on_turn_limit({}) is False

    prov = {"id": "p1", "max_requests_per_turn": 5, "allow_requests_per_turn": 3, "turn_limit_scope": "session"}
    leg = {"id": "L1", "provider_id": "p1", "max_requests_per_turn": 4, "allow_requests_per_turn": 2, "turn_limit_scope": "session"}
    cred = {"id": "c1", "allow_requests_per_turn": 2, "turn_limit_scope": "session"}
    assert resolve_reactive_exhaust_target(prov, leg, cred) == ("provider", "p1", "session")
    assert resolve_reactive_exhaust_target({"id": "p1"}, leg, {"id": "c1"}) == ("leg", "L1", "session")

    snap_s = TurnUsageSnapshot(session_leg_counts={"L1": 2}, provider_counts={"p1": 0})
    ok, reason = evaluate_turn_limit_gate(leg, {"id": "p1"}, snap_s)
    assert ok is False and "phiên" in reason
    assert classify_turn_limit_gate_reason(reason) == "leg"
    assert is_credential_turn_usable(cred, "L1", TurnUsageSnapshot(session_cred_counts={"c1": 2})) is False

    ex_snap = with_reactive_exhaust(None, "provider", "p1", limit_scope="session")
    assert ex_snap.is_provider_exhausted("p1", scope="session") is True
    assert ex_snap.is_provider_exhausted("p1", scope="turn") is False
