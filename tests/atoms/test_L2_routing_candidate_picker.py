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


def test_select_candidate_legs_records_turn_limit_blocks_and_cred_skip(caplog) -> None:
    import logging
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot

    view = _view()
    view["providers_by_id"]["p1"].update({"max_requests_per_turn": 10, "allow_requests_per_turn": 8})
    view["legs_by_id"]["L-1"]["credentials"] = [
        {"id": "k1", "status": "active", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
        {"id": "k2", "status": "active", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
    ]
    tu_skip = TurnUsageSnapshot(provider_counts={"p1": 2}, cred_counts={"k1": 2})
    with caplog.at_level(logging.INFO, logger="app"):
        with bind_log_context(LogCorrelationContext(request_id="req-tl-skip"), collector=RequestEventCollector()):
            sel_ok = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=tu_skip)
            assert sel_ok.status_code == 200
            evs_skip = [e for e in get_event_collector().snapshot() if e["event_code"] == "NH_TURN_LIMIT_CRED_SKIPPED"]
            assert len(evs_skip) >= 1 and evs_skip[0]["context"]["skipped_cred_ids"] == ["k1"]
            assert any("NH_TURN_LIMIT_CRED_SKIPPED" == getattr(r, "code", "") for r in caplog.records)

    caplog.clear()
    tu_block = TurnUsageSnapshot(provider_counts={"p1": 8})
    with caplog.at_level(logging.WARNING, logger="app"):
        with bind_log_context(LogCorrelationContext(request_id="req-tl-blk"), collector=RequestEventCollector()):
            sel_blk = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=tu_block)
            assert sel_blk.blocked_status == 503
            assert sel_blk.reason == "Mọi leg trong chuỗi đều hết lượt prompt"
            evs_blk = get_event_collector().snapshot()
            blk_evs = [e for e in evs_blk if e["event_code"] == "NH_TURN_LIMIT_BLOCKED"]
            assert len(blk_evs) == 2 and all(e["severity"] == "WARNING" and e["context"]["scope"] == "provider" for e in blk_evs)
            all_ev = next(e for e in evs_blk if e["event_code"] == "NH_GATE_BLOCKED_ALL")
            assert all_ev["context"]["all_turn_limit"] is True
            assert any(getattr(r, "code", "") == "NH_TURN_LIMIT_BLOCKED" for r in caplog.records)


def test_select_candidate_legs_stop_on_turn_limit_returns_400_without_failover() -> None:
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot

    view = _view()
    view["providers_by_id"]["p2"] = {"id": "p2", "status": "active", "billing_mode": "topup"}
    view["legs_by_id"]["L-1"]["max_requests_per_turn"] = 5
    view["legs_by_id"]["L-1"]["allow_requests_per_turn"] = 3
    view["legs_by_id"]["L-2"]["provider_id"] = "p2"

    # Legacy template-level stop_on_turn_limit alone fails over when leg error_script["turn_limit"] is next_leg
    view["templates"][0]["stop_on_turn_limit"] = True
    view["templates_by_id"]["tpl-1"]["stop_on_turn_limit"] = True
    tu_hit = TurnUsageSnapshot(leg_counts={"L-1": 3})
    sel_fo = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=tu_hit)
    assert sel_fo.status_code == 200 and [c.leg["id"] for c in sel_fo.usable_legs] == ["L-2"]

    # Per-leg error_script["turn_limit"] = [{"action": "stop"}] stops with 400 without failover
    view["legs_by_id"]["L-1"]["error_script"] = {"turn_limit": [{"action": "stop"}]}
    sel_400 = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=tu_hit)
    assert sel_400.blocked_status == 400
    assert sel_400.outcome_category == "client_4xx"
    assert len(sel_400.candidates) == 1
    assert sel_400.usable_legs == ()

    # Non-turn-limit gate block (L-1 disabled) must still advance to L-2 even with turn_limit -> stop
    view["legs_by_id"]["L-1"]["enabled"] = False
    sel_ok = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=TurnUsageSnapshot())
    assert sel_ok.status_code == 200 and [c.leg["id"] for c in sel_ok.usable_legs] == ["L-2"]


def test_select_candidate_legs_expands_hooks_and_diamond_subchains() -> None:
    view = _view()
    view["templates_by_id"]["tpl-leaf"] = {"id": "tpl-leaf", "name": "Leaf", "items": [{"type": "leg", "leg_id": "L-1"}]}
    view["templates_by_id"]["tpl-top"] = {
        "id": "tpl-top", "name": "Top",
        "items": [
            {"type": "hook", "id": "hk-1", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "TopUA/1.0", "headers": {"X-Top": "1"}},
            {"type": "template", "template_id": "tpl-leaf"},
            {"type": "hook", "id": "hk-2", "hook_type": "set_headers", "headers": {"X-Top": "2"}},
            {"type": "template", "template_id": "tpl-leaf"},
            {"type": "leg", "leg_id": "L-2"},
        ],
    }
    sel = select_candidate_legs(view, profile_for_request_type("TEXT_TOOL"), template_id="tpl-top")
    assert [c.leg["id"] for c in sel.candidates] == ["L-1", "L-1", "L-2"]
    assert sel.candidates[0].hook_user_agent == "TopUA/1.0" and dict(sel.candidates[0].hook_headers) == {"X-Top": "1"}
    assert sel.candidates[1].hook_ids == ("hk-1", "hk-2") and dict(sel.candidates[1].hook_headers) == {"X-Top": "2"}
    assert sel.candidates[2].hook_user_agent == "TopUA/1.0"


def test_select_candidate_legs_skips_chain_disabled_leg_only_on_that_chain() -> None:
    view = _view()
    view["templates_by_id"]["tpl-a"] = {
        "id": "tpl-a",
        "name": "Chain A",
        "items": [{"type": "leg", "leg_id": "L-1", "enabled": False}, {"type": "leg", "leg_id": "L-2"}],
    }
    view["templates_by_id"]["tpl-b"] = {
        "id": "tpl-b",
        "name": "Chain B",
        "items": [{"type": "leg", "leg_id": "L-1"}, {"type": "leg", "leg_id": "L-2"}],
    }
    prof = profile_for_request_type("TEXT_TOOL")
    sel_a = select_candidate_legs(view, prof, template_id="tpl-a")
    assert sel_a.candidates[0].chain_enabled is False
    assert sel_a.candidates[0].gate.allowed is False
    assert sel_a.candidates[0].gate.reason == "Leg đang tắt trên dây này"
    assert [c.leg["id"] for c in sel_a.usable_legs] == ["L-2"]

    sel_b = select_candidate_legs(view, prof, template_id="tpl-b")
    assert [c.leg["id"] for c in sel_b.usable_legs] == ["L-1", "L-2"]


def test_select_candidate_legs_eligible_ignore_turn_aligns_with_mid_stream_cooldown() -> None:
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
    from app.atoms.L2_domain.stream_health_guard import clear_stream_health_state, record_mid_stream_failure

    clear_stream_health_state()
    try:
        view = _view()
        view["legs_by_id"]["L-1"]["credentials"] = [
            {"id": "k1", "status": "active", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
            {"id": "k-alt", "status": "active", "max_requests_per_turn": 4, "allow_requests_per_turn": 2},
        ]
        # Trip RAM mid-stream burst cooldown (45s > wait_s=15s) on (L-1, k1)
        for t in (100.0, 200.0, 300.0):
            record_mid_stream_failure("L-1", "k1", now=t)
        # Turn limit exhausted on k1 while k1 is ALSO in mid-stream burst cooldown:
        # _eligible_ignore_turn must skip k1 so NH_TURN_LIMIT_CRED_SKIPPED is NOT falsely emitted for an already cooled key
        tu = TurnUsageSnapshot(cred_counts={"k1": 2})
        with bind_log_context(LogCorrelationContext(request_id="req-cd-align"), collector=RequestEventCollector()):
            sel = select_candidate_legs(
                view, profile_for_request_type("TEXT_TOOL"), client="cli-1", at_utc=310.0, turn_usage=tu,
            )
            assert sel.status_code == 200
            assert sel.candidates[0].initial_cred["id"] == "k-alt"
            evs = get_event_collector().snapshot()
            assert not [e for e in evs if e["event_code"] == "NH_TURN_LIMIT_CRED_SKIPPED"]
    finally:
        clear_stream_health_state()


def test_select_candidate_legs_all_paused_vs_mixed_turn_limit_and_paused() -> None:
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot

    view = _view()
    view["legs_by_id"]["L-1"]["enabled"] = False
    view["providers_by_id"]["p1"]["status"] = "paused"
    sel_paused = select_client_route(view, "Claude", profile_for_request_type("TEXT_TOOL"))
    assert sel_paused.blocked_status == 503
    assert sel_paused.outcome_category == "gate_blocked_all"
    assert sel_paused.reason == "Mọi leg trong chuỗi đều đang tạm dừng"

    view2 = _view()
    view2["providers_by_id"]["p1"].update({"max_requests_per_turn": 5, "allow_requests_per_turn": 3})
    view2["legs_by_id"]["L-2"]["enabled"] = False
    tu = TurnUsageSnapshot(provider_counts={"p1": 3})
    sel_mixed = select_client_route(view2, "Claude", profile_for_request_type("TEXT_TOOL"), turn_usage=tu)
    assert sel_mixed.blocked_status == 503
    assert sel_mixed.reason == "Mọi leg trong chuỗi đều hết lượt prompt"


def test_select_candidate_legs_antigravity_alias_and_orchestrator() -> None:
    view = _view()
    view["antigravity_settings"] = {"unlock_orchestrator": True}
    view["legs_by_id"]["L-2"]["antigravity_config"] = {
        "enabled": True,
        "alias": "codex-orch",
        "roles": ["orchestrator", "executor"],
    }
    prof = profile_for_request_type("TEXT_TOOL")
    sel_alias = select_client_route(view, "Claude", prof, requested_model="codex-orch")
    assert sel_alias.status_code == 200
    assert [c.leg["id"] for c in sel_alias.usable_legs] == ["L-2", "L-1"]

    sel_orch = select_client_route(view, "Claude", prof, requested_model="gemini-pro-orchestrator")
    assert sel_orch.status_code == 200
    assert [c.leg["id"] for c in sel_orch.usable_legs] == ["L-2", "L-1"]


def _alias_model_view(*, alias_enabled: bool = True) -> dict:
    view = _view()
    view["providers_by_id"]["p2"] = {"id": "p2", "status": "active", "billing_mode": "topup"}
    view["legs_by_id"] = {
        "A": {
            "id": "A", "provider_id": "p1", "model_id": "generic-1", "enabled": True,
            "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
            "credentials": [{"id": "ka", "status": "active"}],
        },
        "B": {
            "id": "B", "provider_id": "p1", "model_id": "generic-2", "enabled": True,
            "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
            "credentials": [{"id": "kb", "status": "active"}],
            "antigravity_config": {
                "enabled": alias_enabled, "alias": "planner", "roles": ["orchestrator"],
            },
        },
        "C": {
            "id": "C", "provider_id": "p2", "model_id": "planner", "enabled": True,
            "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
            "credentials": [{"id": "kc", "status": "active"}],
        },
    }
    tpl = {"id": "tpl-abc", "name": "ABC", "leg_ids": ["A", "B", "C"]}
    view["templates"] = [tpl]
    view["templates_by_id"] = {"tpl-abc": tpl}
    view["clients_by_id"]["cli-1"]["assignments"] = {"TEXT_TOOL": "tpl-abc"}
    view["assignments"][("cli-1", "TEXT_TOOL")] = "tpl-abc"
    return view


def test_alias_group_then_exact_model_then_fallback() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    # Alias on: B (alias) first, then C (exact model_id), then A (fallback).
    sel_on = select_client_route(_alias_model_view(), "Claude", prof, requested_model="planner")
    assert sel_on.status_code == 200
    assert [c.leg["id"] for c in sel_on.usable_legs] == ["B", "C", "A"]
    assert [c.leg["id"] for c in sel_on.candidates] == ["B", "C", "A"]

    # Alias disabled on leg B: exact-model C must still precede fallback A.
    sel_off = select_client_route(
        _alias_model_view(alias_enabled=False), "Claude", prof, requested_model="planner",
    )
    assert sel_off.status_code == 200
    assert [c.leg["id"] for c in sel_off.usable_legs] == ["C", "A", "B"]

    # No requested model: original chain order untouched.
    sel_none = select_client_route(_alias_model_view(), "Claude", prof)
    assert [c.leg["id"] for c in sel_none.usable_legs] == ["A", "B", "C"]

    # Unknown model: no alias/exact match, original order untouched.
    sel_unknown = select_client_route(_alias_model_view(), "Claude", prof, requested_model="unknown-model")
    assert [c.leg["id"] for c in sel_unknown.usable_legs] == ["A", "B", "C"]

    # Simulate shares the same selection path: first simulated leg is the alias winner.
    from app.atoms.L2_domain.routing_selector import simulate

    sim = simulate(_alias_model_view(), client_id="cli-1", requested_model="planner")
    assert sim.final_status == 200 and sim.leg_id == "B"
    sim_off = simulate(_alias_model_view(alias_enabled=False), client_id="cli-1", requested_model="planner")
    assert sim_off.final_status == 200 and sim_off.leg_id == "C"


def test_alias_reorder_keeps_duplicate_occurrences_and_single_grouping() -> None:
    prof = profile_for_request_type("TEXT_TOOL")
    view = _alias_model_view()
    # B is both alias-matched and exact-model matched (model_id == alias): stays
    # in the alias group only, appearing exactly once per chain occurrence.
    view["legs_by_id"]["B"]["model_id"] = "planner"
    view["templates_by_id"]["tpl-dup"] = {
        "id": "tpl-dup", "name": "Dup",
        "items": [
            {"type": "leg", "leg_id": "A"},
            {"type": "template", "template_id": "tpl-leaf"},
            {"type": "leg", "leg_id": "C"},
        ],
    }
    view["templates_by_id"]["tpl-leaf"] = {
        "id": "tpl-leaf", "name": "Leaf",
        "items": [{"type": "leg", "leg_id": "B"}, {"type": "leg", "leg_id": "A"}],
    }
    # Expanded: A, B, A, C -> alias group [B], remainder model-reordered [C, A, A].
    sel = select_candidate_legs(view, prof, template_id="tpl-dup", requested_model="planner")
    assert sel.status_code == 200
    assert [c.leg["id"] for c in sel.candidates] == ["B", "C", "A", "A"]
    assert [c.leg["id"] for c in sel.usable_legs] == ["B", "C", "A", "A"]
