"""Unit tests for L2_domain/routing_selector (5-step Atom Workflow)."""
from __future__ import annotations

import copy
import datetime as dt
import sqlite3
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.repo_routing_drafts import (
    apply_routing_snapshot,
    build_initial_draft_state,
    create_draft,
    get_draft,
    get_routing_state_meta,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.request_classifier import profile_for_request_type
from app.atoms.L2_domain.routing_selector import (
    CandidateLegDecision,
    RouteSelection,
    RoutingSelectorError,
    SelectorNotFoundError,
    SelectorValidationError,
    SimResult,
    SimulationTargetNotFoundError,
    build_live_routing_view,
    format_path_summary,
    iter_usable_credentials,
    overlay_draft_state,
    resolve_client,
    resolve_template,
    select_candidate_legs,
    select_client_route,
    simulate,
    simulate_routing,
)


def _base_catalog() -> dict[str, list[dict]]:
    return {
        "providers": [
            {
                "id": "prov-a",
                "name": "Provider A",
                "prefix": "A",
                "base_url": "https://api.a.test",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
                "status": "active",
                "reset_day": 1,
                "quota_exhausted_until": 0.0,
            },
            {
                "id": "prov-sub",
                "name": "Sub Provider",
                "prefix": "S",
                "base_url": "https://api.sub.test",
                "protocol": "anthropic",
                "auth_mode": "api_key",
                "billing_mode": "subscription",
                "status": "active",
                "reset_day": 15,
                "quota_exhausted_until": 0.0,
            },
        ],
        "legs": [
            {
                "id": "A-1",
                "provider_id": "prov-a",
                "name": "A Primary",
                "model_id": "gpt-5",
                "enabled": True,
                "entity_revision": 1,
                "key_generation": 1,
                "capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": False, "mode": "block"},
                },
                "allow_context_up_to": 128000,
                "allow_output_up_to": 8192,
                "time_windows": [],
                "error_script_preset": "standard",
                "error_script": {
                    "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
                    "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
                "credentials": [
                    {"id": "k-a1", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1},
                    {"id": "k-a2", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1},
                ],
            },
            {
                "id": "A-2",
                "provider_id": "prov-a",
                "name": "A Backup",
                "model_id": "gpt-5-mini",
                "enabled": True,
                "entity_revision": 1,
                "key_generation": 1,
                "capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": True, "mode": "allow"},
                },
                "allow_context_up_to": 128000,
                "allow_output_up_to": 8192,
                "time_windows": [],
                "error_script_preset": "standard",
                "error_script": {
                    "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
                    "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
                "credentials": [
                    {"id": "k-b1", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1},
                ],
            },
            {
                "id": "S-1",
                "provider_id": "prov-sub",
                "name": "Sub Leg 1",
                "model_id": "claude-4",
                "enabled": True,
                "entity_revision": 1,
                "key_generation": 1,
                "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                "allow_context_up_to": 200000,
                "allow_output_up_to": 8192,
                "time_windows": [],
                "error_script_preset": "standard",
                "error_script": {},
                "credentials": [
                    {"id": "k-s1", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1},
                ],
            },
            {
                "id": "S-2",
                "provider_id": "prov-sub",
                "name": "Sub Leg 2",
                "model_id": "claude-4-haiku",
                "enabled": True,
                "entity_revision": 1,
                "key_generation": 1,
                "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                "allow_context_up_to": 200000,
                "allow_output_up_to": 8192,
                "time_windows": [],
                "error_script_preset": "standard",
                "error_script": {},
                "credentials": [
                    {"id": "k-s2", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1},
                ],
            },
        ],
    }


def _time_lock_view(mode="allow", windows=None, extra_items=()):
    hook = {"type": "hook", "hook_type": "time_lock", "id": "clock", "mode": mode,
            "time_windows": windows if windows is not None else [
                {"start_hour": 9, "end_hour": 11, "tz_offset": 7},
                {"start_hour": 13, "end_hour": 17, "tz_offset": 7}]}
    tpl = {"id": "clock-tpl", "name": "Clock", "items": [hook, *extra_items,
           {"type": "leg", "leg_id": "A-1"}, {"type": "leg", "leg_id": "A-2"}]}
    return overlay_draft_state({"templates": [tpl]}, _base_catalog())


@pytest.mark.parametrize("mode", ["allow", "block"])
@pytest.mark.parametrize("hour,minute,in_window", [(1, 59, False), (2, 0, True), (3, 59, True),
    (4, 0, False), (5, 59, False), (6, 0, True), (9, 59, True), (10, 0, False)])
def test_time_lock_multiple_windows_boundaries_share_live_and_simulation(mode, hour, minute, in_window):
    view = _time_lock_view(mode)
    original = copy.deepcopy(view)
    now = dt.datetime(2026, 1, 1, hour, minute, tzinfo=dt.timezone.utc)
    allowed = in_window if mode == "allow" else not in_window
    selected = select_candidate_legs(view, profile_for_request_type("TEXT_TOOL"), template="clock-tpl", at_utc=now.timestamp())
    assert [c.gate.allowed for c in selected.candidates] == [allowed, True]
    result = simulate(view, template="clock-tpl", at_utc=now)
    assert result.leg_id == ("A-1" if allowed else "A-2") and result.outcome_category == "success"
    if not allowed:
        assert any(s["result"] == "gate_blocked" and "time_lock" in s["reason"] for s in result.steps)
    assert view == original


@pytest.mark.parametrize("start,end,hour,allowed", [(22, 2, 15, True), (22, 2, 19, False),
    (22, 24, 16, True), (22, 24, 17, False)])
def test_time_lock_overnight_and_end24(start, end, hour, allowed):
    view = _time_lock_view(windows=[{"start_hour": start, "end_hour": end, "tz_offset": 7}])
    result = simulate(view, template="clock-tpl", at_utc=dt.datetime(2026, 1, 1, hour, tzinfo=dt.timezone.utc))
    assert result.leg_id == ("A-1" if allowed else "A-2")


def test_time_lock_consecutive_and_disabled_consumption_and_requested_model_promotion():
    extra = [{"type": "hook", "hook_type": "set_headers", "id": "hdr", "headers": {"X-Keep": "1"}},
             {"type": "hook", "hook_type": "time_lock", "id": "second", "mode": "block",
              "time_windows": [{"start_hour": 9, "end_hour": 10, "tz_offset": 7}]}]
    view = _time_lock_view(extra_items=extra)
    now = dt.datetime(2026, 1, 1, 2, tzinfo=dt.timezone.utc)
    assert simulate(view, template="clock-tpl", at_utc=now).leg_id == "A-2"
    promoted = select_candidate_legs(view, profile_for_request_type("TEXT_TOOL"), template="clock-tpl",
                                     requested_model="gpt-5-mini", at_utc=now)
    assert [(c.leg["id"], c.gate.allowed) for c in promoted.candidates] == [("A-2", True), ("A-1", False)]
    assert promoted.candidates[0].hook_ids == ("hdr",)
    view["templates_by_id"]["clock-tpl"]["items"][-2]["enabled"] = False
    result = simulate(view, template="clock-tpl", at_utc=now)
    assert result.leg_id == "A-2" and result.steps[0]["result"] == "skipped"


def test_invalid_time_lock_runtime_fails_closed_and_fallback_is_ungated():
    view = _time_lock_view(windows="invalid")
    result = simulate(view, template="clock-tpl")
    assert result.leg_id == "A-2" and result.steps[1]["result"] == "gate_blocked"


@pytest.mark.parametrize("hour,parent_allowed", [(3, True), (4, False)])
def test_nested_time_lock_binding_survives_model_promotion_and_repeated_leg(hour, parent_allowed):
    view = _time_lock_view()
    root = view["templates_by_id"]["clock-tpl"]
    head = {"type": "hook", "hook_type": "time_lock", "id": "head", "mode": "block",
            "time_windows": [{"start_hour": 0, "end_hour": 24, "tz_offset": 0}]}
    tail = root["items"][0]
    child = {"id": "child", "name": "Child", "items": [{"type": "leg", "leg_id": "A-1"}, tail]}
    root["items"] = [head, {"type": "template", "template_id": "child"},
                     {"type": "leg", "leg_id": "A-2"}, {"type": "leg", "leg_id": "A-1"}]
    view["templates_by_id"]["child"] = child
    now = dt.datetime(2026, 1, 1, hour, tzinfo=dt.timezone.utc)
    sel = select_candidate_legs(view, profile_for_request_type("TEXT_TOOL"), template="clock-tpl",
                                requested_model="gpt-5-mini", at_utc=now)
    assert [(c.leg["id"], c.gate.allowed) for c in sel.candidates] == [
        ("A-2", parent_allowed), ("A-1", False), ("A-1", True)]
    result = simulate(view, template="clock-tpl", requested_model="gpt-5-mini", at_utc=now)
    assert result.leg_id == ("A-2" if parent_allowed else "A-1")
    if not parent_allowed:
        assert [s["leg_id"] for s in result.steps if s["result"] == "gate_blocked"] == ["A-2", "A-1"]


def _base_clients() -> list[dict]:
    return [
        {
            "id": "cli-main",
            "name": "MainClient",
            "enabled": True,
            "is_internal": False,
            "assignments": {"TEXT_TOOL": "tpl-chuan", "VISION": None, "IMAGE": None, "VIDEO": None},
        },
        {
            "id": "cli-off",
            "name": "DisabledClient",
            "enabled": False,
            "is_internal": False,
            "assignments": {"TEXT_TOOL": "tpl-chuan", "VISION": None, "IMAGE": None, "VIDEO": None},
        },
        {
            "id": "cli-ambig",
            "name": "cli-main",
            "enabled": True,
            "is_internal": False,
            "assignments": {"TEXT_TOOL": "tpl-eco", "VISION": None, "IMAGE": None, "VIDEO": None},
        },
    ]


def _base_draft_state() -> dict:
    return {
        "templates": [
            {"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": ["A-1", "A-2"], "new_leg_ids": []},
            {"id": "tpl-eco", "name": "Tiết Kiệm", "sort_order": 1, "leg_ids": ["A-2"], "new_leg_ids": []},
        ],
        "leg_overrides": {},
        "client_assignments": {
            "cli-main": {"TEXT_TOOL": "tpl-chuan", "VISION": None, "IMAGE": None, "VIDEO": None},
        },
        "client_renames": {},
        "deleted_client_ids": [],
    }


def test_resolve_id_priority_and_draft_overlay_preserves_new_clients() -> None:
    cat = _base_catalog()
    clients = _base_clients()
    draft = _base_draft_state()
    draft["client_renames"] = {"cli-off": "RenamedOff"}
    draft["deleted_client_ids"] = ["cli-ambig"]
    cat_snap = copy.deepcopy(cat)
    draft_snap = copy.deepcopy(draft)

    view = overlay_draft_state(draft, cat, clients)
    assert cat == cat_snap
    assert draft == draft_snap

    # cli-off is preserved even though missing from draft.client_assignments, with renamed name
    assert resolve_client(view, "cli-off")["name"] == "RenamedOff"
    assert resolve_client(view, "RenamedOff")["id"] == "cli-off"
    assert resolve_client(view, "cli-ambig") is None
    # Exact ID match beats exact name match
    assert resolve_client(view, "cli-main")["id"] == "cli-main"
    assert resolve_template(view, "tpl-chuan")["id"] == "tpl-chuan"
    assert resolve_template(view, "Chuẩn")["id"] == "tpl-chuan"
    assert resolve_template(view, "missing") is None


def test_select_candidate_legs_disabled_unassigned_and_gate_order() -> None:
    view = overlay_draft_state(_base_draft_state(), _base_catalog(), _base_clients())
    profile_tt = profile_for_request_type("TEXT_TOOL")
    profile_vis = profile_for_request_type("VISION")

    sel_dis = select_client_route(view, "cli-off", profile_tt)
    assert isinstance(sel_dis, RouteSelection)
    assert sel_dis.blocked_status == 403
    assert sel_dis.outcome_category == "client_disabled"
    assert sel_dis.usable_legs == ()

    sel_unassigned = select_client_route(view, "MainClient", profile_vis)
    assert sel_unassigned.blocked_status == 422
    assert sel_unassigned.outcome_category == "unassigned_type"

    sel_ok = select_candidate_legs(view, profile_tt, client="MainClient")
    assert sel_ok.status_code == 200
    assert len(sel_ok.candidates) == 2
    assert all(isinstance(c, CandidateLegDecision) for c in sel_ok.candidates)
    assert [c.leg["id"] for c in sel_ok.usable_legs] == ["A-1", "A-2"]
    assert sel_ok.usable_legs[0].initial_cred["id"] == "k-a1"

    with pytest.raises(SelectorNotFoundError) as exc_nf:
        select_candidate_legs(view, profile_tt, client="NoSuchClient")
    assert exc_nf.value.http_status == 404 and exc_nf.value.cli_exit_code == 3
    assert isinstance(exc_nf.value, SimulationTargetNotFoundError)

    with pytest.raises(SelectorValidationError) as exc_val:
        select_candidate_legs(view, profile_tt)
    assert exc_val.value.http_status == 400 and exc_val.value.cli_exit_code == 2
    assert isinstance(exc_val.value, RoutingSelectorError)


def test_iter_usable_credentials_priority_and_cooldown() -> None:
    leg = {
        "id": "L-cred",
        "credentials": [
            {"id": "k-dead", "status": "dead", "cooldown_until": 0.0},
            {"id": "k-reauth", "status": "reauth_required", "cooldown_until": 0.0},
            {"id": "k-long", "status": "cooldown", "cooldown_until": 1200.0},
            {"id": "k-short2", "status": "cooldown", "cooldown_until": 1010.0},
            {"id": "k-short1", "status": "cooldown", "cooldown_until": 1004.0},
            {"id": "k-exp", "status": "cooldown", "cooldown_until": 990.0},
            {"id": "k-act", "status": "active", "cooldown_until": 0.0},
        ],
    }
    ordered = iter_usable_credentials(leg, now_ts=1000.0, short_cooldown_wait_s=15.0)
    assert [c["id"] for c in ordered] == ["k-act", "k-exp", "k-short1", "k-short2"]


def test_simulate_all_four_target_forms_and_fe_contract() -> None:
    view = overlay_draft_state(_base_draft_state(), _base_catalog(), _base_clients())
    failures = [{"leg_id": "A-1", "error_class": "5xx"}]

    for kwargs in (
        {"client": "MainClient"},
        {"client_id": "cli-main"},
        {"template": "Chuẩn"},
        {"template_id": "tpl-chuan"},
    ):
        res = simulate(view, request_type="TEXT_TOOL", simulated_failures=failures, **kwargs)
        assert isinstance(res, SimResult)
        d = res.to_dict()
        assert d["final_status"] == 200
        assert d["outcome_category"] == "recovered"
        assert d["leg_id"] == "A-1"
        assert d["gate_blocked"] is False
        assert " -> " in d["path_summary"]
        assert "→" not in d["path_summary"]
        assert any(s["result"] == "200" and s["leg_id"] == "A-1" for s in d["steps"])
        assert set(["final_status", "outcome_category", "path_summary", "path_full", "steps", "leg_id", "route_reason", "gate_blocked", "error_reason"]).issubset(d.keys())


@pytest.mark.parametrize(
    ("failures", "status", "outcome", "leg_id", "results"),
    [
        ([], 200, "success", "A-1", ["200"]),
        ([{"leg_id": "A-1", "cred_id": "noauth:A-1", "error_class": "5xx"}],
         200, "recovered", "A-1", ["5xx", "200"]),
        ([{"leg_id": "A-1", "cred_id": "noauth:A-1", "error_class": "5xx", "repeat": 2}],
         200, "recovered", "A-2", ["5xx", "5xx", "200"]),
        ([{"leg_id": lid, "error_class": "timeout"} for lid in ("A-1", "A-2")],
         504, "final_error", None, ["timeout", "timeout"]),
        ([{"leg_id": "A-1", "status_code": 400}], 400, "client_4xx", "A-1", ["4xx"]),
        ([{"leg_id": "A-1", "error_class": "429"}], 200, "recovered", "A-2", ["429", "200"]),
    ],
    ids=["success", "sticky-retry", "retry-failover", "timeout-failure", "client-failure", "no-key-failover"],
)
def test_simulate_local_noauth_public_paths(failures, status, outcome, leg_id, results) -> None:
    cat = _base_catalog()
    cat["providers"][0]["extra"] = {"auth_optional": True}
    for leg in cat["legs"][:2]:
        leg["credentials"] = []
    view = overlay_draft_state(_base_draft_state(), cat, _base_clients())
    original = copy.deepcopy(view)

    res = simulate(view, client="MainClient", at_utc=1000.0, simulated_failures=failures)

    assert (res.final_status, res.outcome_category, res.leg_id) == (status, outcome, leg_id)
    assert [step["result"] for step in res.steps] == results
    assert res.gate_blocked is False
    assert view == original
    assert all(view["legs_by_id"][lid]["credentials"] == [] for lid in ("A-1", "A-2"))
    if results == ["5xx", "200"]:
        assert [step["leg_id"] for step in res.steps] == ["A-1", "A-1"]
        assert res.steps[0]["reason"].endswith(" -> retry")


@pytest.mark.parametrize("extra", [{}, {"auth_optional": False}])
def test_simulate_auth_required_without_credentials_stays_gate_blocked(extra) -> None:
    cat = _base_catalog()
    cat["providers"][0]["extra"] = extra
    for leg in cat["legs"][:2]:
        leg["credentials"] = []
    view = overlay_draft_state(_base_draft_state(), cat, _base_clients())
    res = simulate(view, client="MainClient", at_utc=1000.0)
    assert res.final_status == 503 and res.outcome_category == "gate_blocked_all"
    assert res.gate_blocked is True and res.leg_id is None
    assert [step["result"] for step in res.steps] == ["gate_blocked", "gate_blocked"]


def test_simulate_gate_skip_vs_gate_blocked_all() -> None:
    draft = _base_draft_state()
    draft["leg_overrides"] = {
        "A-1": {
            "base_entity_revision": 1,
            "fields": {"capabilities": {"TEXT": {"mode": "block"}}},
        }
    }
    view = overlay_draft_state(draft, _base_catalog(), _base_clients())

    # Gate block on A-1 -> succeeds on A-2 -> outcome_category MUST be "success" (not "recovered")
    res = simulate(view, client="MainClient", request_type="TEXT_TOOL")
    assert res.final_status == 200
    assert res.outcome_category == "success"
    assert res.leg_id == "A-2"
    assert res.steps[0]["result"] == "gate_blocked"
    assert res.steps[1]["result"] == "200"
    assert " -> " in res.path_summary

    # Vision blocks A-1 (unsupported), and if A-2 also disabled -> 503 gate_blocked_all
    draft["leg_overrides"]["A-2"] = {"base_entity_revision": 1, "fields": {"enabled": False}}
    view_all_blk = overlay_draft_state(draft, _base_catalog(), _base_clients())
    res_blk = simulate(view_all_blk, template_id="Chuẩn", request_type="TEXT_TOOL")
    assert res_blk.final_status == 503
    assert res_blk.outcome_category == "gate_blocked_all"
    assert res_blk.gate_blocked is True
    assert res_blk.leg_id is None


def test_simulate_429_key_rotation_seeded_cursor_and_no_revisit() -> None:
    view = overlay_draft_state(_base_draft_state(), _base_catalog(), _base_clients())
    # First 429 hits k-a1 -> cooldown + next_key -> k-a2 succeeds
    res_k2 = simulate(
        view,
        template_id="tpl-chuan",
        simulated_failures=[{"leg_id": "A-1", "error_class": "429"}],
    )
    assert res_k2.final_status == 200
    assert res_k2.outcome_category == "recovered"
    assert res_k2.leg_id == "A-1"
    assert "cooldown_key" in res_k2.steps[0]["reason"] or "next_key" in res_k2.steps[0]["reason"]

    # Two 429s hit k-a1 then k-a2; standard script must NOT revisit k-a1, must move to A-2
    res_leg2 = simulate(
        view,
        template_id="tpl-chuan",
        simulated_failures=[
            {"leg_id": "A-1", "error_class": "429"},
            {"leg_id": "A-1", "error_class": "429"},
        ],
    )
    assert res_leg2.final_status == 200
    assert res_leg2.leg_id == "A-2"
    a1_steps = [s for s in res_leg2.steps if s["leg_id"] == "A-1"]
    assert len(a1_steps) == 2


def test_simulate_obeys_error_script_without_implicit_attempt_caps() -> None:
    cat = _base_catalog()
    # Custom script retries beyond the historical per-leg threshold.
    cat["legs"][0]["error_script"] = {
        "5xx": [{"action": "retry", "times": 10}, {"action": "next_leg"}],
        "429": [{"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    }
    draft = _base_draft_state()
    view = overlay_draft_state(draft, cat, _base_clients())
    res_cap6 = simulate(
        view,
        template_id="tpl-chuan",
        simulated_failures=[{"leg_id": "A-1", "error_class": "5xx", "repeat": 11}],
    )
    assert res_cap6.final_status == 200
    assert res_cap6.leg_id == "A-2"
    assert len([s for s in res_cap6.steps if s["leg_id"] == "A-1"]) == 11

    # Five legs each exhaust their script; the old global threshold no longer truncates simulation.
    cat_many = {"providers": cat["providers"], "legs": []}
    leg_ids = []
    for i in range(1, 6):
        lid = f"L-{i}"
        leg_ids.append(lid)
        lg = copy.deepcopy(cat["legs"][0])
        lg["id"] = lid
        lg["credentials"] = [{"id": f"k-{i}", "cred_type": "api_key", "status": "active", "cooldown_until": 0.0, "key_generation": 1}]
        cat_many["legs"].append(lg)
    draft_many = {
        "templates": [{"id": "tpl-many", "name": "Many", "sort_order": 0, "leg_ids": leg_ids, "new_leg_ids": []}],
        "leg_overrides": {},
        "client_assignments": {},
        "client_renames": {},
        "deleted_client_ids": [],
    }
    res_cap24 = simulate_routing(
        draft_state=draft_many,
        catalog=cat_many,
        template_id="tpl-many",
        simulated_failures=[{"leg_id": lid, "error_class": "5xx", "repeat": 11} for lid in leg_ids],
    )
    assert res_cap24.final_status == 502
    assert res_cap24.outcome_category == "final_error"
    assert len(res_cap24.steps) == 55


def test_simulate_subscription_quota_blocks_sibling_leg_and_error_outcomes() -> None:
    cat = _base_catalog()
    draft = {
        "templates": [
            {"id": "tpl-sub", "name": "SubChain", "sort_order": 0, "leg_ids": ["S-1", "S-2", "A-2"], "new_leg_ids": []},
        ],
        "leg_overrides": {},
        "client_assignments": {},
        "client_renames": {},
        "deleted_client_ids": [],
    }
    view = overlay_draft_state(draft, cat, _base_clients())
    # S-1 gets 402 subscription quota -> sets ephemeral provider quota_exhausted_until -> S-2 blocked at gate -> A-2 200!
    res = simulate(
        view,
        template_id="tpl-sub",
        simulated_failures=[{"leg_id": "S-1", "status_code": 402, "body_text": "quota exceeded"}],
        at_utc=dt.datetime(2026, 11, 22, 10, 0, tzinfo=dt.timezone.utc),
    )
    assert res.final_status == 200
    assert res.outcome_category == "recovered"
    assert res.leg_id == "A-2"
    assert res.steps[0]["leg_id"] == "S-1" and res.steps[0]["result"] == "key_exhausted"
    assert res.steps[1]["leg_id"] == "S-2" and res.steps[1]["result"] == "gate_blocked"
    assert res.steps[2]["leg_id"] == "A-2" and res.steps[2]["result"] == "200"
    assert cat["providers"][1]["quota_exhausted_until"] == 0.0

    # Timeout all fail -> 504; 4xx -> client_4xx
    res_to = simulate(view, template_id="tpl-sub", simulated_failures=[
        {"leg_id": "S-1", "error_class": "timeout"},
        {"leg_id": "S-2", "error_class": "timeout"},
        {"leg_id": "A-2", "error_class": "timeout"},
    ])
    assert res_to.final_status == 504
    assert res_to.outcome_category == "final_error"

    res_4xx = simulate(view, template_id="tpl-sub", simulated_failures=[{"leg_id": "S-1", "status_code": 400}])
    assert res_4xx.final_status == 400
    assert res_4xx.outcome_category == "client_4xx"


def test_format_path_summary_ascii_and_truncation() -> None:
    s1, f1 = format_path_summary(["A-1"])
    assert s1 == "A-1" and f1 == "A-1"

    s3, f3 = format_path_summary(["A-1 (5xx)", "A-1 (5xx)", "A-2"], ["A-1 ✕ 5xx", "A-1 ✕ 5xx", "A-2 ✓"])
    assert s3 == "A-1 (5xx) -> A-1 (5xx) -> A-2"
    assert f3 == "A-1 ✕ 5xx -> A-1 ✕ 5xx -> A-2 ✓"

    s5, f5 = format_path_summary(["L1", "L2", "L3", "L4", "L5"])
    assert s5 == "L1 -> ... (+3 leg) -> L5"
    assert f5 == "L1 -> L2 -> L3 -> L4 -> L5"


def test_sqlite_snapshot_and_draft_simulation_zero_db_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-routing-selector")
    db_file = tmp_path / "selector.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(conn, {"id": "p1", "name": "Prov1", "prefix": "P", "base_url": "https://api.p1.test", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "P1", "model_id": "gpt-5"})
        add_leg_credential(conn, "P-1", {"id": "cred-1", "cred_type": "api_key", "label": "k1", "secret": "sk-test-1111"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "P2", "model_id": "gpt-5-mini"})
        add_leg_credential(conn, "P-2", {"id": "cred-2", "cred_type": "api_key", "label": "k2", "secret": "sk-test-2222"})
        apply_routing_snapshot(
            conn,
            snapshot={"templates": [{"id": "tpl-live", "name": "LiveTpl", "sort_order": 0, "leg_ids": ["P-1", "P-2"]}], "leg_overrides": {}, "client_assignments": {}},
            new_version=2,
            diff_summary="init",
            committed_by="test",
        )
        cli = create_client(conn, {"id": "c-live", "name": "LiveCli", "text_tool_template": "tpl-live"})
        base_ver, init_state = build_initial_draft_state(conn)
        init_state["leg_overrides"]["P-1"] = {
            "base_entity_revision": 2,
            "fields": {"error_script": [{"on": "5xx", "action": "next_leg"}]},
        }
        draft = create_draft(conn, base_version=base_ver, owner_principal="ui_admin", state=init_state, draft_id="d-sim")

    # Test RoutingSnapshot selection + simulation
    with sqlite3.connect(db_file) as rconn:
        snap = rebuild_snapshot_from_db(rconn)
        sel = select_client_route(snap, "LiveCli", profile_for_request_type("TEXT_TOOL"))
        assert sel.status_code == 200
        assert [c.leg.id for c in sel.usable_legs] == ["P-1", "P-2"]
        assert sel.usable_legs[0].initial_cred.cred_id == "cred-1"

        meta_before = get_routing_state_meta(rconn)
        draft_before = get_draft(rconn, draft.draft_id)
        view = build_live_routing_view(rconn, draft_id=draft.draft_id)
        assert resolve_client(view, cli["id"]) is not None

        res = simulate(rconn, draft_id=draft.draft_id, client="LiveCli", simulated_failures=[{"leg_id": "P-1", "error_class": "5xx"}])
        assert res.final_status == 200
        assert res.leg_id == "P-2"
        assert res.path_summary == "P-1 (5xx) -> P-2"

        # Zero DB writes verified
        assert get_routing_state_meta(rconn) == meta_before
        assert get_draft(rconn, draft.draft_id) == draft_before
        cred_row = rconn.execute("SELECT status FROM leg_credentials WHERE id = 'cred-1'").fetchone()
        assert cred_row is not None and cred_row[0] == "active"


def test_r2_regression_stream_error_shorthand_and_preset_switch_and_edge_fallbacks() -> None:
    cat = _base_catalog()
    # Major #1: stream_error shorthand (list & dict) must classify as stream_error and stop (502 final_error)
    view = overlay_draft_state(_base_draft_state(), cat, _base_clients())
    for sim_fail in ([{"leg_id": "A-1", "error_class": "stream_error"}], {"A-1": "stream_error"}):
        res_se = simulate(view, template_id="tpl-chuan", simulated_failures=sim_fail)
        assert res_se.final_status == 502
        assert res_se.outcome_category == "final_error"
        assert res_se.leg_id == "A-1"
        assert len(res_se.steps) == 1
        assert res_se.steps[0]["result"] == "stream_error"

    # Major #2: overlay_draft_state switching preset with error_script=None or partial CLI list must drop stale standard script
    draft_none = _base_draft_state()
    draft_none["leg_overrides"] = {"A-1": {"fields": {"error_script_preset": "fail_fast", "error_script": None}}}
    view_none = overlay_draft_state(draft_none, cat, _base_clients())
    assert view_none["legs_by_id"]["A-1"]["error_script"]["429"] == [{"action": "stop"}]
    res_none = simulate(view_none, template_id="tpl-chuan", simulated_failures={"A-1": "5xx"})
    assert res_none.final_status == 502 and res_none.outcome_category == "final_error" and len(res_none.steps) == 1

    draft_part = _base_draft_state()
    draft_part["leg_overrides"] = {"A-1": {"fields": {"error_script_preset": "fail_fast", "error_script": [{"on": "5xx", "action": "next_leg"}]}}}
    view_part = overlay_draft_state(draft_part, cat, _base_clients())
    assert view_part["legs_by_id"]["A-1"]["error_script"]["429"] == [{"action": "stop"}]
    assert simulate(view_part, template_id="tpl-chuan", simulated_failures={"A-1": "5xx"}).leg_id == "A-2"
    res_429_stop = simulate(view_part, template_id="tpl-chuan", simulated_failures={"A-1": "429"})
    assert res_429_stop.final_status == 429 and len(res_429_stop.steps) == 1
    assert res_429_stop.outcome_category == 'final_error'
    assert res_429_stop.steps[0]['result'] == '429' and res_429_stop.steps[0]['reason'].endswith('-> stop')

    # Minor #3: empty error_script={} falls back to leg's error_script_preset (e.g., fail_fast)
    cat_ff = copy.deepcopy(cat)
    cat_ff["legs"][2]["error_script_preset"] = "fail_fast"
    cat_ff["legs"][2]["error_script"] = {}
    draft_sub = {"templates": [{"id": "tpl-s", "name": "Sub", "sort_order": 0, "leg_ids": ["S-1", "A-2"], "new_leg_ids": []}], "leg_overrides": {}, "client_assignments": {}, "client_renames": {}, "deleted_client_ids": []}
    res_ff = simulate(overlay_draft_state(draft_sub, cat_ff, _base_clients()), template_id="tpl-s", simulated_failures={"S-1": "5xx"})
    assert res_ff.final_status == 502 and res_ff.leg_id == "S-1" and len(res_ff.steps) == 1

    # Minor #4: key_generation=None on leg & credential does not raise TypeError
    cat_kg = copy.deepcopy(cat)
    cat_kg["legs"][0]["key_generation"] = None
    cat_kg["legs"][0]["credentials"][0]["key_generation"] = None
    res_kg = simulate(overlay_draft_state(_base_draft_state(), cat_kg, _base_clients()), template_id="tpl-chuan", simulated_failures={"A-1": "5xx"})
    assert res_kg.final_status == 200 and res_kg.outcome_category == "recovered"

    # Minor #5: empty-string client_id="" / template_id="" falls back to client / template
    prof = profile_for_request_type("TEXT_TOOL")
    assert select_candidate_legs(view, prof, client="MainClient", client_id="").status_code == 200
    assert select_candidate_legs(view, prof, template="Chuẩn", template_id="").status_code == 200

    # Simulate input validation: negative context, negative/bool max_output, invalid simulated_failures
    for bad_kw in (
        {"estimated_context_tokens": -1},
        {"requested_max_output": True},
        {"requested_max_output": -5},
        {"simulated_failures": "bad"},
        {"simulated_failures": [123]},
        {"simulated_failures": [{"leg_id": "A-1", "repeat": True}]},
        {"simulated_failures": [{"leg_id": "A-1", "repeat": 0}]},
    ):
        with pytest.raises(SelectorValidationError):
            simulate(view, template_id="tpl-chuan", **bad_kw)  # type: ignore[arg-type]


def test_select_candidate_legs_requested_model_stable_partition() -> None:
    view = overlay_draft_state(_base_draft_state(), _base_catalog(), _base_clients())
    prof = profile_for_request_type("TEXT_TOOL")

    # Default / unmatched model preserves template order [A-1 (gpt-5), A-2 (gpt-5-mini)]
    sel_default = select_candidate_legs(view, prof, client="MainClient")
    assert [c.leg["id"] for c in sel_default.candidates] == ["A-1", "A-2"]
    sel_unmatched = select_candidate_legs(view, prof, client="MainClient", requested_model="unknown-model")
    assert [c.leg["id"] for c in sel_unmatched.candidates] == ["A-1", "A-2"]

    # Requesting gpt-5-mini moves A-2 before A-1 while keeping A-1 as fallback
    sel_mini = select_candidate_legs(view, prof, client="MainClient", requested_model="gpt-5-mini")
    assert [c.leg["id"] for c in sel_mini.candidates] == ["A-2", "A-1"]

    # select_client_route forwards requested_model consistently
    sel_client_mini = select_client_route(view, "MainClient", prof, requested_model="gpt-5-mini")
    assert [c.leg["id"] for c in sel_client_mini.candidates] == ["A-2", "A-1"]
    sel_client_unmatched = select_client_route(view, "MainClient", prof, requested_model="unknown-model")
    assert [c.leg["id"] for c in sel_client_unmatched.candidates] == ["A-1", "A-2"]


def test_simulate_requested_model_promotion_and_max_output_zero() -> None:
    view = overlay_draft_state(_base_draft_state(), _base_catalog(), _base_clients())
    res_mini = simulate(view, client="MainClient", requested_model="gpt-5-mini", requested_max_output=0)
    assert res_mini.final_status == 200
    assert res_mini.leg_id == "A-2"
    assert res_mini.path_summary == "A-2"


def test_simulate_turn_request_count_rotates_legs_and_draft_overlay() -> None:
    cat = _base_catalog()
    cat["legs"][0]["max_requests_per_turn"] = 5
    cat["legs"][0]["allow_requests_per_turn"] = 3
    view = overlay_draft_state(_base_draft_state(), cat, _base_clients())

    res_under = simulate(view, client="MainClient", turn_request_count=2)
    assert res_under.final_status == 200 and res_under.leg_id == "A-1"

    res_over = simulate(view, client="MainClient", turn_request_count=3)
    assert res_over.final_status == 200 and res_over.leg_id == "A-2"

    # Draft override adjusts leg limit cleanly (allow -> 5)
    draft_ov = _base_draft_state()
    draft_ov["leg_overrides"] = {"A-1": {"fields": {"max_requests_per_turn": 7}}}
    view_ov = overlay_draft_state(draft_ov, cat, _base_clients())
    assert view_ov["legs_by_id"]["A-1"]["allow_requests_per_turn"] == 5
    res_ov = simulate(view_ov, client="MainClient", turn_request_count=3)
    assert res_ov.final_status == 200 and res_ov.leg_id == "A-1"


def test_simulate_template_stop_on_turn_limit_returns_400_for_proactive_and_reactive() -> None:
    cat = _base_catalog()
    cat["legs"][0]["max_requests_per_turn"] = 5
    cat["legs"][0]["allow_requests_per_turn"] = 3
    cat["legs"][0]["error_script"] = {**cat["legs"][0]["error_script"], "turn_limit": [{"action": "stop"}]}
    draft = _base_draft_state()
    view = overlay_draft_state(draft, cat, _base_clients())

    res_pro = simulate(view, client="MainClient", turn_request_count=3)
    assert res_pro.final_status == 400
    assert res_pro.outcome_category == "client_4xx"
    assert res_pro.gate_blocked is True
    assert "400" in res_pro.error_reason

    res_react = simulate(
        view,
        client="MainClient",
        simulated_failures=[{"leg_id": "A-1", "status_code": 400, "body_text": "session_turn_limit_exceeded"}],
    )
    assert res_react.final_status == 400
    assert res_react.outcome_category == "client_4xx"
    assert res_react.leg_id == "A-1"
    assert "400" in res_react.error_reason


def test_simulate_hooks_subchains_diamond_and_turn_limit_scope() -> None:
    cat = _base_catalog()
    cat["legs"][0]["max_requests_per_turn"] = 3
    cat["legs"][0]["allow_requests_per_turn"] = 1
    cat["legs"][0]["turn_limit_scope"] = "turn"
    cat["legs"][1]["max_requests_per_turn"] = 5
    cat["legs"][1]["allow_requests_per_turn"] = 3
    cat["legs"][1]["turn_limit_scope"] = "session"
    draft = {
        "templates": [
            {"id": "tpl-leaf", "name": "Leaf", "sort_order": 0, "items": [{"type": "leg", "leg_id": "A-1"}]},
            {
                "id": "tpl-root", "name": "Root", "sort_order": 1,
                "items": [
                    {"type": "hook", "id": "hk-sim", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "SimHookUA/3.0"},
                    {"type": "template", "template_id": "tpl-leaf"},
                    {"type": "leg", "leg_id": "A-2"},
                    {"type": "leg", "leg_id": "S-1"},
                ],
            },
        ],
        "leg_overrides": {}, "client_assignments": {}, "client_renames": {}, "deleted_client_ids": [],
    }
    view = overlay_draft_state(draft, cat, _base_clients())

    res_h = simulate(view, template_id="tpl-root", turn_request_count=0)
    assert res_h.final_status == 200 and res_h.leg_id == "A-1"
    assert any(s["result"] == "hook" and "SimHookUA/3.0" in s["reason"] for s in res_h.steps)

    res_mid = simulate(view, template_id="tpl-root", turn_request_count=1, turn_limit_scope="session")
    assert res_mid.final_status == 200 and res_mid.leg_id == "A-2"

    res_fin = simulate(view, template_id="tpl-root", turn_request_count=3, turn_limit_scope="session")
    assert res_fin.final_status == 200 and res_fin.leg_id == "S-1"

    with pytest.raises(SelectorValidationError):
        simulate(view, template_id="tpl-root", turn_limit_scope="invalid_scope")


def test_simulate_reactive_turn_limit_stop_on_leg_or_provider_ceiling_records_stop() -> None:
    for owner in ("leg", "provider"):
        cat = _base_catalog()
        if owner == "provider":
            cat["providers"][0]["max_requests_per_turn"] = 5
            cat["providers"][0]["allow_requests_per_turn"] = 3
        else:
            cat["legs"][0]["max_requests_per_turn"] = 5
            cat["legs"][0]["allow_requests_per_turn"] = 3
        cat["legs"][0]["error_script"] = {**cat["legs"][0]["error_script"], "turn_limit": [{"action": "stop"}]}
        view = overlay_draft_state(_base_draft_state(), cat, _base_clients())

        res = simulate(
            view,
            client="MainClient",
            simulated_failures=[{"leg_id": "A-1", "status_code": 429, "body_text": "max turns exceeded"}],
        )
        assert res.final_status == 400
        assert res.outcome_category == "client_4xx"
        assert res.steps[-1]["result"] == "turn_limit"
        assert res.steps[-1]["reason"].endswith("-> stop")
        assert "(stop)" in res.path_full


def test_simulate_turn_limit_scope_turn_vs_session_diverges_on_session_leg() -> None:
    cat = _base_catalog()
    cat["legs"][2]["max_requests_per_turn"] = 4
    cat["legs"][2]["allow_requests_per_turn"] = 2
    cat["legs"][2]["turn_limit_scope"] = "session"
    draft = {
        "templates": [{"id": "tpl-s", "name": "SessScope", "sort_order": 0, "leg_ids": ["S-1", "S-2"], "new_leg_ids": []}],
        "leg_overrides": {}, "client_assignments": {}, "client_renames": {}, "deleted_client_ids": [],
    }
    view = overlay_draft_state(draft, cat, _base_clients())

    res_turn = simulate(view, template_id="tpl-s", turn_request_count=2, turn_limit_scope="turn")
    assert res_turn.final_status == 200 and res_turn.leg_id == "S-1"

    res_sess = simulate(view, template_id="tpl-s", turn_request_count=2, turn_limit_scope="session")
    assert res_sess.final_status == 200 and res_sess.leg_id == "S-2"


def test_simulate_tracks_after_failures_and_respects_retry_after_header() -> None:
    cat = _base_catalog()
    cat["legs"][0]["credentials"] = [
        {"id": "k-1", "label": "K1", "status": "active", "key_generation": 1},
        {"id": "k-2", "label": "K2", "status": "active", "key_generation": 1},
    ]
    cat["legs"][0]["error_script"] = {
        **cat["legs"][0]["error_script"],
        "429": [
            {"action": "retry", "times": 1},
            {"action": "cooldown_key", "seconds": 15, "respect_retry_after": True, "after_failures": 2},
            {"action": "next_key"},
            {"action": "next_leg"},
        ],
    }
    view = overlay_draft_state(_base_draft_state(), cat, _base_clients())

    # Retry on failure #1 stays on k-1; failure #2 reaches cooldown_key (streak=2 >= 2) and rotates to k-2
    res = simulate(
        view,
        client="MainClient",
        at_utc=1000.0,
        simulated_failures=[
            {"leg_id": "A-1", "status_code": 429, "repeat": 2, "response_headers": {"Retry-After": "45"}},
        ],
    )
    assert res.final_status == 200
    assert res.outcome_category == "recovered"
    assert [s["reason"] for s in res.steps[:3]] == [
        "rate limited -> retry",
        "rate limited -> next_key",
        "OK",
    ]
    # Note Retry-After=45 would block short_cooldown_wait; verify cooldown step applied before next_key by testing after_failures=3 skip
    cat["legs"][0]["error_script"]["429"][1]["after_failures"] = 3
    view3 = overlay_draft_state(_base_draft_state(), cat, _base_clients())
    res3 = simulate(
        view3,
        client="MainClient",
        at_utc=1000.0,
        simulated_failures=[
            {"leg_id": "A-1", "status_code": 429, "repeat": 2, "response_headers": {"Retry-After": "45"}},
        ],
    )
    assert res3.final_status == 200
    # When after_failures=3, failure #2 still skipped cooldown, next_key rotated to k-2, and failure #2 did NOT leave streak locking k-2
    assert res3.steps[1]["reason"] == "rate limited -> next_key"


def test_simulate_and_undo_per_chain_leg_disabled_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L0_foundation.principal_auth import InvocationContext
    from app.atoms.L2_domain.draft_ops_engine import add_leg, create_draft as ops_create_draft, create_template, set_attribute
    from app.atoms.L2_domain.draft_verify_commit import commit_draft, undo_version

    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-chain-toggle")
    db_file = tmp_path / "sim_chain_toggle.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        create_provider(conn, {"id": "p1", "name": "Prov1", "prefix": "P", "base_url": "https://api.p1.test", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "P1", "model_id": "gpt-5"})
        add_leg_credential(conn, "P-1", {"id": "cred-1", "cred_type": "api_key", "label": "k1", "secret": "sk-test-1111"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "P2", "model_id": "gpt-5-mini"})
        add_leg_credential(conn, "P-2", {"id": "cred-2", "cred_type": "api_key", "label": "k2", "secret": "sk-test-2222"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1 = ops_create_draft(db_file, ctx)["draft_id"]
    t_a = create_template(db_file, ctx, d1, id="tpl-a", name="ChainA")["template_id"]
    add_leg(db_file, ctx, d1, template_id=t_a, leg_id="P-1")
    add_leg(db_file, ctx, d1, template_id=t_a, leg_id="P-2")
    t_b = create_template(db_file, ctx, d1, id="tpl-b", name="ChainB")["template_id"]
    add_leg(db_file, ctx, d1, template_id=t_b, leg_id="P-1")
    c1 = commit_draft(db_file, ctx, d1, base_version=1)

    d2 = ops_create_draft(db_file, ctx)["draft_id"]
    set_attribute(db_file, ctx, d2, template_id=t_a, leg_id="P-1", attr="enabled", value=False)
    c2 = commit_draft(db_file, ctx, d2, base_version=c1.version)

    with sqlite3.connect(db_file) as rconn:
        snap = rebuild_snapshot_from_db(rconn)
        res_a = simulate(snap, template_id="tpl-a")
        assert res_a.final_status == 200 and res_a.leg_id == "P-2"
        assert res_a.steps[0] == {"leg_id": "P-1", "result": "skipped", "reason": "Leg đang tắt trên dây này"}
        assert res_a.path_summary == "P-2"
        res_b = simulate(snap, template_id="tpl-b")
        assert res_b.final_status == 200 and res_b.leg_id == "P-1"

    undo_version(db_file, ctx, target_version=c1.version)
    with sqlite3.connect(db_file) as rconn:
        snap_undo = rebuild_snapshot_from_db(rconn)
        assert simulate(snap_undo, template_id="tpl-a").leg_id == "P-1"
    assert c2.version > c1.version


def test_simulate_marks_paused_provider_and_disabled_leg_as_skipped() -> None:
    cat = {
        "providers": [
            {"id": "p-paused", "name": "PausedProv", "prefix": "PP", "status": "paused", "billing_mode": "topup", "protocol": "openai"},
            {"id": "p-ok", "name": "OkProv", "prefix": "OK", "status": "active", "billing_mode": "topup", "protocol": "openai"},
        ],
        "legs": [
            {"id": "L-paused-prov", "provider_id": "p-paused", "name": "LP", "model_id": "m1", "enabled": True,
             "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}, "credentials": [{"id": "k1", "status": "active"}]},
            {"id": "L-disabled", "provider_id": "p-ok", "name": "LD", "model_id": "m2", "enabled": False,
             "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}, "credentials": [{"id": "k2", "status": "active"}]},
            {"id": "L-gate-blk", "provider_id": "p-ok", "name": "LG", "model_id": "m3", "enabled": True,
             "capabilities": {"TEXT": {"supported": True, "mode": "block"}}, "credentials": [{"id": "k3", "status": "active"}]},
            {"id": "L-ok", "provider_id": "p-ok", "name": "LO", "model_id": "m4", "enabled": True,
             "capabilities": {"TEXT": {"supported": True, "mode": "allow"}}, "credentials": [{"id": "k4", "status": "active"}]},
        ],
    }
    draft = {
        "templates": [{
            "id": "tpl-skip", "name": "SkipChain", "sort_order": 0,
            "items": [
                {"type": "leg", "leg_id": "L-paused-prov"},
                {"type": "leg", "leg_id": "L-disabled"},
                {"type": "leg", "leg_id": "L-gate-blk"},
                {"type": "leg", "leg_id": "L-ok"},
            ],
        }],
        "leg_overrides": {}, "client_assignments": {}, "client_renames": {}, "deleted_client_ids": [],
    }
    view = overlay_draft_state(draft, cat, _base_clients())
    res = simulate(view, template_id="tpl-skip", request_type="TEXT_TOOL")
    assert res.final_status == 200
    assert res.outcome_category == "success"
    assert res.leg_id == "L-ok"
    assert [s["result"] for s in res.steps] == ["skipped", "skipped", "gate_blocked", "200"]
    assert res.steps[0] == {"leg_id": "L-paused-prov", "result": "skipped", "reason": "Leg/Provider đang tạm dừng"}
    assert res.steps[1] == {"leg_id": "L-disabled", "result": "skipped", "reason": "Leg/Provider đang tạm dừng"}
    assert res.path_summary == "L-gate-blk (gate) -> L-ok"
