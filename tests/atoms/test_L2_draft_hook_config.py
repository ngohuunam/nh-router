"""Tests for normalized partial draft hook payloads."""
from __future__ import annotations

from copy import deepcopy

import pytest

from app.atoms.L1_persistence.repo_routing_records import RoutingRepoError
from app.atoms.L2_domain.draft_hook_config import normalize_draft_hook, parse_chain_json


def test_parse_json_typed_empty_and_invalid() -> None:
    assert parse_chain_json('[{"start_hour":9}]', "time_windows") == [{"start_hour": 9}]
    assert parse_chain_json({"X-A": "1"}, "headers") == {"X-A": "1"}
    assert parse_chain_json(" ", "headers") is None
    with pytest.raises(RoutingRepoError, match="Invalid time_windows JSON"):
        parse_chain_json("{bad", "time_windows")


def test_partial_updates_and_type_switch_do_not_mutate_input() -> None:
    hook = {"type": "hook", "hook_type": "override_ua", "id": "clock", "label": "Clock",
            "ua_mode": "override", "user_agent": "Old/1", "headers": {"X-Old": "1"}}
    before = deepcopy(hook)
    patched = normalize_draft_hook(hook, {"user_agent": "New/1"})
    assert patched["ua_mode"] == "override" and patched["headers"] == {"X-Old": "1"}
    lock = normalize_draft_hook(hook, {"hook_type": "time_lock", "time_windows_json": '[{"start_hour":9,"end_hour":11}]'})
    assert lock == {"type": "hook", "id": "clock", "label": "Clock", "hook_type": "time_lock", "mode": "allow",
                    "time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 7}]}
    assert normalize_draft_hook(lock, {"mode": "block"})["time_windows"] == lock["time_windows"]
    legacy = normalize_draft_hook(lock, {"hook_type": "set_headers", "headers_json": '{"X-New":"2"}'})
    assert legacy == {"type": "hook", "id": "clock", "label": "Clock", "hook_type": "set_headers", "headers": {"X-New": "2"}}
    assert hook == before


def test_cache_hit_guard_type_switch_keeps_label_without_reusing_policy() -> None:
    common = {"type": "hook", "id": "h1", "label": "Main"}
    guard = {**common, "hook_type": "cache_hit_guard"}
    ua = {"hook_type": "override_ua", "ua_mode": "override", "user_agent": "Bot/1", "headers": {"X-Test": "1"}}
    headers = {"hook_type": "set_headers", "headers": {"X-Test": "2"}}
    clock = {"hook_type": "time_lock", "mode": "block", "time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 7}]}
    for policy in (ua, headers, clock):
        before = {**common, **policy}
        converted = normalize_draft_hook(before, {"hook_type": "cache_hit_guard"})
        assert converted == guard
        assert normalize_draft_hook(converted, policy) == before
    with pytest.raises(RoutingRepoError):
        normalize_draft_hook(guard, {"hook_type": "time_lock"})


@pytest.mark.parametrize("changes", [{"mode": None}, {"time_windows": None}, {"time_windows_json": ""}])
def test_explicit_invalid_time_lock_fields_are_not_silently_removed(changes: dict) -> None:
    lock = {"type": "hook", "hook_type": "time_lock", "time_windows": [{"start_hour": 9, "end_hour": 11}]}
    with pytest.raises(RoutingRepoError):
        normalize_draft_hook(lock, changes)
