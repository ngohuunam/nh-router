"""Scoped hook context and common leg gate contract."""
from datetime import datetime, timezone
from types import MappingProxyType

from app.atoms.L2_domain.chain_hook_policy import ChainHookContext, apply_hook_to_context, consume_time_locks, evaluate_chain_leg_gate
from app.atoms.L2_domain.request_classifier import profile_for_request_type


def test_consume_retains_cumulative_context_even_when_hook_ids_collide():
    ctx = apply_hook_to_context(ChainHookContext(), {"id": "same", "hook_type": "set_headers", "headers": {"X": "1"}})
    ctx = apply_hook_to_context(ctx, {"id": "same", "hook_type": "time_lock", "time_windows": []})
    clean = consume_time_locks(ctx)
    assert clean.hook_ids == ("same",) and dict(clean.headers) == {"X": "1"}
    assert clean.time_locks == () and ctx.time_locks


def test_frozen_snapshot_time_lock_hook_expands_without_deepcopy_and_invalid_stays_invalid():
    windows = (MappingProxyType({"start_hour": 9, "end_hour": 11, "tz_offset": 7}),)
    hook = MappingProxyType({"id": "frozen", "hook_type": "time_lock", "mode": "allow", "time_windows": windows})
    ctx = apply_hook_to_context(ChainHookContext(), hook)
    assert ctx.time_locks[0]["time_windows"][0]["start_hour"] == 9
    assert ctx.time_locks[0]["time_windows"][0] is not windows[0]
    invalid = MappingProxyType({"hook_type": "time_lock", "mode": "invalid", "time_windows": (MappingProxyType({}),)})
    invalid_ctx = apply_hook_to_context(ctx, invalid)
    gate = evaluate_chain_leg_gate({"enabled": True}, {"status": "active"}, {},
                                   datetime(2026, 1, 1, 3, tzinfo=timezone.utc), time_locks=invalid_ctx.time_locks)
    assert not gate.allowed and "time_lock" in gate.reason


def test_hook_block_precedes_turn_limit_stop_without_mutation():
    leg = {"id": "L", "enabled": True, "allow_requests_per_turn": 0, "credentials": [{"status": "active"}]}
    hook = {"id": "closed", "mode": "allow", "time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 7}]}
    gate = evaluate_chain_leg_gate(leg, {"status": "active"}, profile_for_request_type("TEXT_TOOL"),
                                   datetime(2026, 1, 1, 4, tzinfo=timezone.utc), time_locks=(hook,))
    assert not gate.allowed and "time_lock" in gate.reason and "closed" in gate.reason
    assert leg["credentials"] == [{"status": "active"}]


def test_invalid_lock_fails_closed_and_disabled_leg_keeps_pause_reason():
    leg, prov = {"id": "L", "enabled": True}, {"status": "active"}
    prof = profile_for_request_type("TEXT_TOOL")
    assert "time_lock" in evaluate_chain_leg_gate(leg, prov, prof, time_locks=({"mode": "no"},)).reason
    gate = evaluate_chain_leg_gate(leg, prov, prof, time_locks=({"mode": "no"},), chain_enabled=False)
    assert gate.reason == "Leg đang tắt trên dây này"
