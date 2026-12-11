"""Unit tests for L2_domain/chain_expander."""
from __future__ import annotations

from types import SimpleNamespace

from app.atoms.L2_domain.chain_expander import (
    ChainHookContext,
    apply_hook_to_context,
    expand_template_chain,
    extract_direct_leg_ids,
    extract_sub_template_ids,
    find_template_cycles,
    format_cand_hook_steps,
    reorder_steps_for_requested_model,
    template_items_of,
    validate_templates_chains,
)


def test_apply_hook_to_context_precedence_and_header_stripping() -> None:
    c1 = apply_hook_to_context(
        ChainHookContext(),
        {
            "id": "hk-1",
            "hook_type": "set_headers",
            "headers": {"X-Tier": "root", "Authorization": "Bearer rogue", "Host": "evil.com", "X-Keep": "1"},
        },
    )
    assert dict(c1.headers) == {"X-Tier": "root", "X-Keep": "1"}
    assert c1.hook_ids == ("hk-1",)

    c2 = apply_hook_to_context(
        c1,
        {"id": "hk-2", "hook_type": "override_ua", "user_agent": "LeafUA/2.0", "headers": {"x-tier": "leaf"}},
    )
    assert c2.ua_mode == "override"
    assert c2.user_agent == "LeafUA/2.0"
    assert dict(c2.headers) == {"X-Keep": "1", "x-tier": "leaf"}
    assert c2.hook_ids == ("hk-1", "hk-2")


def test_expand_template_chain_diamond_dag_and_hook_propagation() -> None:
    tpls = {
        "leaf": {"id": "leaf", "name": "Leaf", "items": [{"type": "leg", "leg_id": "L1"}]},
        "sub_a": {"id": "sub_a", "name": "SubA", "items": [{"type": "template", "template_id": "leaf"}]},
        "sub_b": {
            "id": "sub_b", "name": "SubB",
            "items": [
                {"type": "hook", "id": "hk-b", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "SubB/1.0"},
                {"type": "template", "template_id": "leaf"},
            ],
        },
        "top": {
            "id": "top", "name": "Top",
            "items": [
                {"type": "hook", "id": "hk-top", "hook_type": "set_headers", "headers": {"X-Root": "yes"}},
                {"type": "template", "template_id": "sub_a"},
                {"type": "template", "template_id": "sub_b"},
                {"type": "leg", "leg_id": "L2"},
            ],
        },
    }
    exp = expand_template_chain(tpls["top"], tpls)
    assert exp.cycles == () and exp.missing_templates == ()
    assert [s.leg_id for s in exp.steps] == ["L1", "L1", "L2"]
    assert exp.steps[0].hook_context.user_agent is None
    assert dict(exp.steps[0].hook_context.headers) == {"X-Root": "yes"}
    assert exp.steps[1].hook_context.user_agent == "SubB/1.0"
    assert exp.steps[2].hook_context.user_agent == "SubB/1.0"
    assert exp.steps[2].hook_context.hook_ids == ("hk-top", "hk-b")


def test_terminal_subchain_hook_affects_parent_leg_but_not_previous_child_leg() -> None:
    tpls = {
        "child": {
            "id": "child",
            "items": [
                {"type": "leg", "leg_id": "L1"},
                {"type": "hook", "id": "tail", "hook_type": "set_headers", "headers": {"X-Child": "1"}},
            ],
        },
        "parent": {
            "id": "parent",
            "items": [{"type": "template", "template_id": "child"}, {"type": "leg", "leg_id": "L2"}],
        },
    }
    child = expand_template_chain("child", tpls)
    assert child.steps[0].hook_context.hook_ids == ()
    assert dict(child.steps[0].hook_context.headers) == {}
    parent = expand_template_chain("parent", tpls)
    assert [step.leg_id for step in parent.steps] == ["L1", "L2"]
    assert parent.steps[0].hook_context.hook_ids == ()
    assert parent.steps[1].hook_context.hook_ids == ("tail",)
    assert dict(parent.steps[1].hook_context.headers) == {"X-Child": "1"}


def test_expand_template_chain_detects_cycles_and_missing_templates() -> None:
    cyc_tpls = {
        "a": {"id": "a", "name": "A", "items": [{"type": "template", "template_id": "b"}]},
        "b": {"id": "b", "name": "B", "items": [{"type": "template", "template_id": "a"}]},
        "s": {"id": "s", "name": "S", "items": [{"type": "template", "template_id": "s"}]},
        "m": {"id": "m", "name": "M", "items": [{"type": "template", "template_id": "missing-tpl"}]},
    }
    assert len(find_template_cycles(cyc_tpls)) >= 2
    exp_cyc = expand_template_chain("a", cyc_tpls)
    assert exp_cyc.cycles != ()
    exp_miss = expand_template_chain("m", cyc_tpls)
    assert exp_miss.missing_templates == ("missing-tpl",)


def test_reorder_steps_and_format_cand_hook_steps_and_extractors() -> None:
    tpl = {"id": "t1", "leg_ids": ["L1", "L2"]}
    items = template_items_of(tpl)
    assert extract_direct_leg_ids(items) == ["L1", "L2"]
    assert extract_sub_template_ids([{"type": "template", "template_id": "sub-1"}]) == ["sub-1"]

    tpls = {
        "t1": {
            "id": "t1",
            "items": [
                {"type": "hook", "id": "hk-sim", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "SimHookUA/3.0"},
                {"type": "leg", "leg_id": "L1"},
                {"type": "leg", "leg_id": "L2"},
            ],
        }
    }
    exp = expand_template_chain("t1", tpls)
    legs = {"L1": {"id": "L1", "model_id": "gpt-4o"}, "L2": {"id": "L2", "model_id": "gpt-5-mini"}}
    reordered = reorder_steps_for_requested_model(exp.steps, legs, "gpt-5-mini")
    assert [s.leg_id for s in reordered] == ["L2", "L1"]

    cand_no_hk = SimpleNamespace(leg={"id": "L1"}, hook_ids=(), hook_ua_mode=None, hook_user_agent=None, hook_headers={})
    assert format_cand_hook_steps(cand_no_hk) == []
    cand_hk = SimpleNamespace(
        leg={"id": "L1"}, hook_ids=("hk-sim",), hook_ua_mode="override", hook_user_agent="SimHookUA/3.0", hook_headers={"X-Sim": "1"},
    )
    hk_steps = format_cand_hook_steps(cand_hk)
    assert len(hk_steps) == 1 and "SimHookUA/3.0" in hk_steps[0]["reason"] and "hk-sim" in hk_steps[0]["reason"]


def test_validate_templates_chains_validates_hooks_cycles_and_subchains() -> None:
    live_legs = {"L1": {"id": "L1"}}
    bad_tpls = [
        {"id": "t1", "name": "T1", "items": [{"type": "hook", "hook_type": "override_ua", "ua_mode": "bogus"}]},
        {"id": "t2", "name": "T2", "items": [{"type": "template", "template_id": "t3"}]},
        {"id": "t3", "name": "T3", "items": [{"type": "template", "template_id": "t2"}]},
        {"id": "t4", "name": "T4", "items": [{"type": "template", "template_id": "no-such"}]},
    ]
    errs, _, _ = validate_templates_chains(bad_tpls, live_legs)
    assert any("ua_mode" in e for e in errs)
    assert any("vòng lặp" in e for e in errs)
    assert any("no-such" in e for e in errs)

    ok_tpls = [
        {"id": "sub", "name": "Sub", "items": [{"type": "leg", "leg_id": "L1"}]},
        {"id": "parent", "name": "Parent", "items": [{"type": "template", "template_id": "sub"}]},
    ]
    ok_errs, used, exp_map = validate_templates_chains(ok_tpls, live_legs)
    assert ok_errs == [] and used == {"L1"} and exp_map["parent"] == ("L1",)


def test_override_ua_after_set_headers_ua_clears_prior_ua_header_while_later_set_headers_wins() -> None:
    tpls = {
        "tpl_override_wins": {
            "id": "tpl_override_wins",
            "items": [
                {"type": "hook", "id": "hk-hdr", "hook_type": "set_headers", "headers": {"User-Agent": "RogueSet/1.0", "X-Keep": "1"}},
                {"type": "hook", "id": "hk-ovr", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "OverrideHookUA/2.0"},
                {"type": "leg", "leg_id": "L1"},
            ],
        },
        "tpl_later_hdr_wins": {
            "id": "tpl_later_hdr_wins",
            "items": [
                {"type": "hook", "id": "hk-ovr", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "OverrideHookUA/2.0"},
                {"type": "hook", "id": "hk-hdr", "hook_type": "set_headers", "headers": {"user-agent": "LaterSet/3.0"}},
                {"type": "leg", "leg_id": "L1"},
            ],
        },
    }
    exp1 = expand_template_chain("tpl_override_wins", tpls)
    ctx1 = exp1.steps[0].hook_context
    assert ctx1.ua_mode == "override" and ctx1.user_agent == "OverrideHookUA/2.0"
    assert dict(ctx1.headers) == {"X-Keep": "1"}

    exp2 = expand_template_chain("tpl_later_hdr_wins", tpls)
    ctx2 = exp2.steps[0].hook_context
    assert dict(ctx2.headers) == {"user-agent": "LaterSet/3.0"}


def test_expand_template_chain_and_validate_preserves_per_chain_leg_enabled() -> None:
    tpls = {
        "sub": {"id": "sub", "name": "Sub", "items": [{"type": "leg", "leg_id": "L1", "enabled": False}]},
        "top": {
            "id": "top",
            "name": "Top",
            "items": [
                {"type": "template", "template_id": "sub"},
                {"type": "leg", "leg_id": "L2", "enabled": False},
                {"type": "leg", "leg_id": "L3"},
            ],
        },
    }
    exp = expand_template_chain("top", tpls)
    assert [(s.leg_id, s.enabled) for s in exp.steps] == [("L1", False), ("L2", False), ("L3", True)]

    ok_errs, _, _ = validate_templates_chains(list(tpls.values()), {"L1": {}, "L2": {}, "L3": {}})
    assert ok_errs == []

    bad_errs, _, _ = validate_templates_chains(
        [{"id": "bad", "name": "Bad", "items": [{"type": "leg", "leg_id": "L1", "enabled": "nope"}]}],
        {"L1": {}},
    )
    assert any("enabled phải là boolean" in e for e in bad_errs)


def _lock(hid="clock"):
    return {"type": "hook", "hook_type": "time_lock", "id": hid, "mode": "allow",
            "time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 7}]}


def test_time_locks_consume_next_disabled_leg_and_keep_header_hooks_cumulative():
    items = [_lock(), {"type": "hook", "hook_type": "set_headers", "id": "hdr", "headers": {"X-Keep": "1"}},
             _lock("clock2"), {"type": "leg", "leg_id": "L1", "enabled": False}, {"type": "leg", "leg_id": "L2"}]
    exp = expand_template_chain({"id": "root", "items": items}, {})
    first, second = exp.steps
    assert [h["id"] for h in first.hook_context.time_locks] == ["clock", "clock2"]
    assert second.hook_context.time_locks == () and exp.final_context.time_locks == ()
    assert second.hook_context.hook_ids == ("hdr",)
    assert dict(first.hook_context.headers) == dict(second.hook_context.headers) == {"X-Keep": "1"}


def test_time_lock_crosses_subchain_both_directions_and_model_reorder_keeps_binding():
    tpls = {"child": {"id": "child", "items": [{"type": "leg", "leg_id": "L1"}, _lock("tail")]},
            "root": {"id": "root", "items": [_lock("head"), {"type": "template", "template_id": "child"},
                                              {"type": "leg", "leg_id": "L2"}, {"type": "leg", "leg_id": "L3"}]}}
    exp = expand_template_chain("root", tpls)
    assert [[h["id"] for h in s.hook_context.time_locks] for s in exp.steps] == [["head"], ["tail"], []]
    promoted = reorder_steps_for_requested_model(exp.steps, {"L2": {"model_id": "wanted"}}, "wanted")
    assert promoted[0].leg_id == "L2" and promoted[0].hook_context.time_locks[0]["id"] == "tail"


def test_invalid_time_lock_draft_collects_validation_errors_without_expansion_throwing():
    invalid = {**_lock(), "mode": "invalid", "time_windows": "broken", "headers": {"X-Bad": "ignored"}}
    tpl = {"id": "bad", "name": "Bad", "items": [invalid, {"type": "leg", "leg_id": "L1"}]}
    exp = expand_template_chain(tpl, {})
    assert exp.steps[0].hook_context.time_locks
    assert dict(exp.steps[0].hook_context.headers) == {}
    errors, used, expanded = validate_templates_chains([tpl], {"L1": {}})
    assert errors and used == {"L1"} and expanded == {"bad": ("L1",)}
