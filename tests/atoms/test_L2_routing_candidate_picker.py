"""Unit tests for L2_domain/routing_candidate_picker."""
from __future__ import annotations

from app.atoms.L0_foundation.log_correlation import (
    LogCorrelationContext,
    RequestEventCollector,
    bind_log_context,
    get_event_collector,
)
from app.atoms.L2_domain.request_classifier import profile_for_request_type
from app.atoms.L2_domain.routing_candidate_picker import select_candidate_legs, select_client_route


def _view() -> dict:
    return {
        "providers_by_id": {"p1": {"id": "p1", "status": "active", "billing_mode": "topup"}},
        "legs_by_id": {
            "L-1": {
                "id": "L-1", "provider_id": "p1", "model_id": "gpt-4o", "enabled": True,
                "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                "credentials": [{"id": "k1", "status": "active"}],
            },
            "L-2": {
                "id": "L-2", "provider_id": "p1", "model_id": "claude-3-5", "enabled": True,
                "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                "credentials": [{"id": "k2", "status": "active"}],
            },
        },
        "templates": [{"id": "tpl-1", "name": "Main", "leg_ids": ["L-1", "L-2"]}],
        "templates_by_id": {"tpl-1": {"id": "tpl-1", "name": "Main", "leg_ids": ["L-1", "L-2"]}},
        "clients_by_id": {
            "cli-1": {"id": "cli-1", "name": "Claude", "enabled": True, "assignments": {"TEXT_TOOL": "tpl-1"}},
            "cli-off": {"id": "cli-off", "name": "Off", "enabled": False, "assignments": {"TEXT_TOOL": "tpl-1"}},
        },
        "assignments": {("cli-1", "TEXT_TOOL"): "tpl-1"},
    }


def test_select_candidate_legs_requested_model_priority() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    sel = select_client_route(_view(), "Claude", prof, requested_model="claude-3-5")
    assert sel.status_code == 200
    assert [c.leg["id"] for c in sel.usable_legs] == ["L-2", "L-1"]


def test_select_candidate_legs_disabled_and_unassigned() -> None:
    view = _view()
    assert select_candidate_legs(view, profile_for_request_type("TEXT_TOOL"), client="cli-off").blocked_status == 403
    assert select_candidate_legs(view, profile_for_request_type("IMAGE"), client="cli-1").blocked_status == 422


def test_select_candidate_legs_records_gate_diagnostics() -> None:
    view = _view()
    view["legs_by_id"]["L-1"]["enabled"] = False
    view["legs_by_id"]["L-2"]["enabled"] = False
    with bind_log_context(LogCorrelationContext(request_id="req-gate-1"), collector=RequestEventCollector()):
        sel = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"))
        assert sel.blocked_status == 503
        collector = get_event_collector()
        assert collector is not None
        events = collector.snapshot()
        codes = [e["event_code"] for e in events]
        assert "NH_GATE_BLOCKED_LEG" in codes
        assert "NH_GATE_BLOCKED_ALL" in codes
