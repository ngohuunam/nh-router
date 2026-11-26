"""Unit tests for L1_persistence/repo_routing_records."""
from __future__ import annotations

import pytest

from app.atoms.L1_persistence.repo_routing_records import (
    LiveRoutingState,
    RoutingRepoError,
    RoutingStateMeta,
    TemplateRecord,
    _to_draft,
    _to_version,
    opt_bool,
    opt_int,
    opt_str,
    req_int,
    req_str,
)


def test_scalar_coercion_and_validation_errors() -> None:
    assert opt_int("7", "v") == 7
    assert opt_int(None, "v") is None
    assert req_int(3, "v") == 3
    assert req_str(" ok ", "s") == "ok"
    assert opt_str("  hi ", "s") == "hi"
    assert opt_bool("true", "b") is True
    assert opt_bool("0", "b") is False

    with pytest.raises(RoutingRepoError):
        opt_int(True, "v")
    with pytest.raises(RoutingRepoError):
        req_str("   ", "s")
    with pytest.raises(RoutingRepoError):
        opt_bool("maybe", "b")


def test_records_and_row_decoders() -> None:
    tpl = TemplateRecord("tpl-1", "Main", 0, ("L-1",), 1.0, 2.0)
    assert tpl.items == ()
    assert tpl.to_dict()["items"] == [{"type": "leg", "leg_id": "L-1"}]
    meta = RoutingStateMeta(1, 2, 3.0, "sys", "init")
    live = LiveRoutingState(meta, (tpl,), ({"id": "c1", "name": "C1"},), {"c1": {"TEXT_TOOL": "tpl-1"}})
    assert live.to_api_dict()["version"] == 1
    assert live.to_draft_state()["templates"][0]["new_leg_ids"] == []
    assert live.to_draft_state()["templates"][0]["items"] == [{"type": "leg", "leg_id": "L-1"}]

    mixed_items = (
        {"type": "hook", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "Bot/1"},
        {"type": "leg", "leg_id": "L-1"},
        {"type": "template", "template_id": "tpl-2"},
    )
    tpl_mix = TemplateRecord("tpl-mix", "Mix", 1, ("L-1",), 1.0, 2.0, items=mixed_items)
    live_mix = LiveRoutingState(meta, (tpl_mix,), (), {})
    assert live_mix.to_draft_state()["templates"][0]["items"] == list(mixed_items)

    draft = _to_draft(("d1", 1, 2, "ui_admin", '{"templates": []}', '[]', "open", "ui", 10.0, 11.0))
    ver = _to_version((2, '{"templates": []}', "summary", '["line1"]', "ui", 12.0))
    assert draft.draft_id == "d1"
    assert ver.to_summary_dict()["version"] == 2
