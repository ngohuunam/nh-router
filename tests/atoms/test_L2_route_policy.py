"""Unit tests for L2_domain/route_policy."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from app.atoms.L2_domain.request_classifier import profile_for_request_type
from app.atoms.L2_domain.route_policy import iter_route_model_aliases, resolve_policy_template, validate_route_policies
from app.atoms.L2_domain.routing_candidate_picker import select_client_route
from app.atoms.L2_domain.routing_overlay_view import SelectorNotFoundError
from app.atoms.L1_persistence.snapshot_records import _empty_snapshot


def _rule(tid, *, aliases=(), windows=(), priority=0, enabled=True):
    return dict(template_id=tid, model_aliases=list(aliases), time_windows=list(windows), priority=priority, enabled=enabled)


def _window(start=22, end=6, *, mode="allow"):
    return dict(start_hour=start, end_hour=end, tz_offset=7, mode=mode)


def _view(*rules):
    def leg(lid, model):
        return dict(id=lid, model_id=model, provider_id="p", enabled=True, credentials=[dict(id="k", status="active")],
                    capabilities=dict(TEXT=dict(supported=True, mode="allow")))

    return {
        "client_route_policies": {"c": {"TEXT_TOOL": rules}},
        "assignments": {("c", "TEXT_TOOL"): "base"},
        "clients_by_id": {"c": dict(id="c", name="Client", enabled=True)},
        "templates_by_id": {tid: dict(id=tid, name=tid.title(), leg_ids=legs) for tid, legs in (
            ("base", ["l2"]), ("alias", ["l1", "l2"]), ("night", ["l1", "l2"]), ("other", ["l1"]),
        )},
        "legs_by_id": {"l1": leg("l1", "fallback"), "l2": leg("l2", "chosen")},
        "providers_by_id": {"p": dict(id="p", status="active", billing_mode="topup")},
    }


# 17:00 UTC -> 00:00 local; overnight window includes midnight, excludes end.
_NIGHT = datetime(2026, 12, 17, 17, tzinfo=timezone.utc)
_END = datetime(2026, 12, 17, 23, tzinfo=timezone.utc)


def test_alias_priority_precedes_schedule_and_ignores_disabled_and_unknown_targets():
    source = _view(
        _rule("night", windows=[_window()], priority=100),
        _rule("alias", aliases=["CHOSEN"], priority=3),
        _rule("other", aliases=["chosen"], priority=2),
        _rule("other", aliases=["chosen"], priority=5, enabled=False),
        _rule("missing", aliases=["chosen"], priority=10),
    )
    assert resolve_policy_template(source, "c", "TEXT_TOOL", "chosen", _NIGHT) == "alias"
    assert resolve_policy_template(source, "c", "TEXT_TOOL", "chosen-extra", _NIGHT) == "night"
    assert resolve_policy_template(source, "c", "TEXT_TOOL", " chosen ", _NIGHT) == "alias"
    assert resolve_policy_template(source, "c", "VISION", "chosen", _NIGHT) is None
    assert resolve_policy_template(source, "other", "TEXT_TOOL", "chosen", _NIGHT) is None


def test_schedule_skips_blocks_and_uses_priority_then_stable_order():
    source = _view(
        _rule("other", windows=[_window(mode="block")], priority=8),
        _rule("other", windows=[_window()], priority=0),
        _rule("night", windows=[_window()], priority=2),
        _rule("other", windows=[_window()], priority=2),
    )
    assert resolve_policy_template(source, "c", "TEXT_TOOL", None, _NIGHT.timestamp()) == "night"
    assert resolve_policy_template(source, "c", "TEXT_TOOL", None, _END) is None


@pytest.mark.parametrize(("patch", "fragment"), [
    ({"template_id": "missing"}, "template_id"),
    ({"model_aliases": {"legacy": "x"}}, "model_aliases"),
    ({"model_aliases": 12}, "model_aliases"),
    ({"model_aliases": ["  "]}, "nonempty"),
    ({"model_aliases": ["x "]}, "whitespace"),
    ({"model_aliases": ["a", "A"]}, "duplicate"),
    ({"model_aliases": []}, "at least one"),
    ({"priority": True}, "priority"),
    ({"priority": -1}, "priority"),
    ({"priority": 1.25}, "priority"),
    ({"enabled": 1}, "enabled"),
    ({"other": True}, "unknown"),
    ({"time_windows": [_window(25, 26)]}, "invalid hour range"),
    ({"time_windows": [_window(25, 26, mode="invalid")]}, "time_windows"),
    ({"time_windows": [dict(_window(), modifier=2)]}, "unknown"),
    ({"time_windows": [_window(), _window(1, 2)]}, "overlaps"),
])
def test_validation_rejects_invalid_rules(patch, fragment):
    rule = dict(_rule("alias", aliases=["chosen"]), **patch)
    errs = validate_route_policies({"c": {"TEXT_TOOL": [rule]}}, {"c": {"TEXT_TOOL": "base"}}, {"base", "alias"})
    assert any(fragment in msg for msg in errs), errs


def test_validation_checks_scope_fallback_and_duplicate_aliases_without_mutation():
    rule = _rule("alias", aliases=["chosen"])
    policies = {"c": {"TEXT_TOOL": [rule]}, "outside": {"BAD": [rule]}}
    errors = validate_route_policies(policies, {"c": {}}, {"alias"})
    assert any("default assignment" in err for err in errors)
    assert any("client" in err and "outside" in err for err in errors)
    assert any("request type" in err and "BAD" in err for err in errors)
    policies = {"c": {"TEXT_TOOL": [rule, _rule("alias", aliases=["CHOSEN"])]}}
    assert any("duplicate" in err for err in validate_route_policies(policies, {"c": {"TEXT_TOOL": "alias"}}, {"alias"}))
    assert rule == _rule("alias", aliases=["chosen"])
    assert validate_route_policies({"c": {"TEXT_TOOL": [{"template_id": "alias", "time_windows": [_window()]}]}},
                                   {"c": {"TEXT_TOOL": "alias"}}, {"alias"}) == []
    assert validate_route_policies([], {}, {"alias"})


@pytest.mark.parametrize("requested_model", ["chosen", " ChOsEn ", "\tCHOSEN\n"])
def test_selector_keeps_legacy_fallback_and_model_order_except_for_alias_winner(requested_model):
    view = _view(_rule("alias", aliases=["chosen"]), _rule("night", windows=[_window()]))
    profile = profile_for_request_type("TEXT_TOOL")
    alias = select_client_route(view, "Client", profile, at_utc=_NIGHT, requested_model=requested_model)
    assert alias.template["id"] == "alias" and [c.leg["id"] for c in alias.usable_legs] == ["l1", "l2"]
    fallback = select_client_route(view, "c", profile, at_utc=_END)
    assert fallback.template["id"] == "base"
    view["client_route_policies"]["c"]["TEXT_TOOL"] = [_rule("night", windows=[_window()])]
    schedule = select_client_route(view, "c", profile, at_utc=_NIGHT, requested_model="chosen")
    assert schedule.template["id"] == "night" and [c.leg["id"] for c in schedule.usable_legs] == ["l2", "l1"]
    legacy = select_client_route({k: v for k, v in view.items() if k != "client_route_policies"}, "c", profile)
    assert legacy.template["id"] == "base"
    view["assignments"] = {}
    assert select_client_route(view, "c", profile, at_utc=_NIGHT).blocked_status == 422
    view["clients_by_id"]["c"]["enabled"] = False
    assert select_client_route(view, "c", profile, at_utc=_NIGHT).blocked_status == 403


def test_discovery_only_yields_enabled_valid_aliases_for_one_client():
    policies = {"c": {
        "TEXT_TOOL": [_rule("alias", aliases=["Chosen"]), _rule("missing", aliases=["Missing"])],
        "VISION": [_rule("alias", aliases=["chosen", "Visual"]), _rule("alias", aliases=["Disabled"], enabled=False)],
    }, "outside": {"TEXT_TOOL": [_rule("alias", aliases=["Outside"])]}}
    assert list(iter_route_model_aliases(policies, "c", {"alias"})) == ["Chosen", "Visual"]


@pytest.mark.parametrize("unlock", [True, False])
def test_policy_alias_keeps_reserved_orchestrator_priority_only_when_unlocked(unlock):
    view = _view(_rule("alias", aliases=["gemini-pro-orchestrator"]))
    view["antigravity_settings"] = {"unlock_orchestrator": unlock}
    view["legs_by_id"]["l2"]["antigravity_config"] = {"enabled": True, "roles": ["orchestrator"]}
    selection = select_client_route(view, "c", profile_for_request_type("TEXT_TOOL"),
                                    requested_model="gemini-pro-orchestrator", at_utc=_NIGHT)
    assert selection.template["id"] == "alias"
    assert [candidate.leg["id"] for candidate in selection.usable_legs] == (["l2", "l1"] if unlock else ["l1", "l2"])


def test_policy_resolves_frozen_snapshot_rules_and_requires_valid_default():
    view = _view(_rule("alias", aliases=["chosen"]))
    snapshot = replace(_empty_snapshot(), route_policies=view["client_route_policies"],
                       templates_by_id=view["templates_by_id"], legs_by_id=view["legs_by_id"],
                       providers_by_id=view["providers_by_id"], clients_by_id=view["clients_by_id"],
                       assignments=view["assignments"])
    assert resolve_policy_template(snapshot, "c", "TEXT_TOOL", "CHOSEN", _NIGHT) == "alias"
    selection = select_client_route(snapshot, "c", profile_for_request_type("TEXT_TOOL"), requested_model="CHOSEN")
    assert selection.template["id"] == "alias"
    assert [candidate.leg["id"] for candidate in selection.usable_legs] == ["l1", "l2"]
    view["assignments"][("c", "TEXT_TOOL")] = "missing"
    with pytest.raises(SelectorNotFoundError, match="Assigned template not found"):
        select_client_route(view, "c", profile_for_request_type("TEXT_TOOL"), requested_model="chosen")


@pytest.mark.parametrize("policies", [12, [], {"c": 12}, {"c": {"TEXT_TOOL": 12}},
                                     {"c": {"TEXT_TOOL": [None, _rule("alias", aliases=["chosen", "CHOSEN"])]}}])
def test_malformed_runtime_policies_fall_back(policies):
    view = _view()
    view["client_route_policies"] = policies
    selection = select_client_route(view, "c", profile_for_request_type("TEXT_TOOL"), requested_model="chosen")
    assert selection.template["id"] == "base"
