"""Unit tests for L2_domain/routing_overlay_view."""
from __future__ import annotations

from app.atoms.L2_domain.routing_overlay_view import (
    format_path_summary,
    iter_usable_credentials,
    overlay_draft_state,
    resolve_client,
    resolve_template,
)


def test_overlay_draft_state_and_resolve_by_id_or_name() -> None:
    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    draft_state = {
        "templates": [{"id": "tpl-1", "name": "FastRoute", "sort_order": 0, "leg_ids": ["L-1"]}],
        "leg_overrides": {"L-1": {"fields": {"enabled": False}}},
        "client_assignments": {"c-new": {"TEXT_TOOL": "tpl-1"}},
    }
    view = overlay_draft_state(draft_state, catalog, clients=[])
    assert view["legs_by_id"]["L-1"]["enabled"] is False
    assert resolve_client(view, "c-new") is not None
    assert resolve_template(view, "FastRoute") is not None


def test_iter_usable_credentials_and_format_path_summary() -> None:
    leg = {
        "credentials": [
            {"id": "k-dead", "status": "dead"},
            {"id": "k-short", "status": "cooldown", "cooldown_until": 105.0},
            {"id": "k-active", "status": "active"},
        ]
    }
    usable = iter_usable_credentials(leg, now_ts=100.0, short_cooldown_wait_s=15.0)
    assert [c["id"] for c in usable] == ["k-active", "k-short"]
    ps, pf = format_path_summary(["L-1", "L-2", "L-3", "L-4"])
    assert ps == "L-1 -> ... (+2 leg) -> L-4"
    assert pf == "L-1 -> L-2 -> L-3 -> L-4"


def test_m7_r2_bug10_overlay_strict_bool_and_int() -> None:
    import pytest

    from app.atoms.L2_domain.routing_overlay_view import SelectorValidationError

    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    view = overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": {"enabled": "false"}}}}, catalog)
    assert view["legs_by_id"]["L-1"]["enabled"] is False
    for bad in ({"enabled": "maybe"}, {"allow_context_up_to": "bad"}, {"allow_output_up_to": True}, {"turn_limit_scope": "bad"}):
        with pytest.raises(SelectorValidationError):
            overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": bad}}}, catalog)


def test_overlay_turn_limit_scope_and_candidate_decision_hook_defaults() -> None:
    from app.atoms.L2_domain.capability_and_gate import GateResult
    from app.atoms.L2_domain.routing_overlay_view import CandidateLegDecision

    catalog = {
        "providers": [{"id": "p1", "name": "P1", "status": "active", "billing_mode": "topup"}],
        "legs": [{"id": "L-1", "provider_id": "p1", "enabled": True, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}}],
    }
    view = overlay_draft_state({"templates": [], "leg_overrides": {"L-1": {"fields": {"turn_limit_scope": "session"}}}}, catalog)
    assert view["legs_by_id"]["L-1"]["turn_limit_scope"] == "session"

    dec = CandidateLegDecision(view["legs_by_id"]["L-1"], view["providers_by_id"]["p1"], GateResult(True, ""), None, ())
    assert dec.hook_ua_mode is None and dec.hook_user_agent is None and dict(dec.hook_headers) == {} and dec.hook_ids == ()
