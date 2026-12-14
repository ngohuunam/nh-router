"""Unit tests for L2_domain/draft_ops_chains."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, InvocationContext
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError, RoutingRepoError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_chains import (
    add_hook,
    add_subchain,
    move_hook,
    move_subchain,
    remove_hook,
    remove_subchain,
    set_template_items,
    update_hook,
)
from app.atoms.L2_domain.draft_ops_legs import add_leg
from app.atoms.L2_domain.draft_ops_read import create_draft
from app.atoms.L2_domain.draft_ops_templates import create_template, delete_template


def _seed_db(tmp_path: Path) -> tuple[Path, InvocationContext, str]:
    db = tmp_path / "dchains.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-4o"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "gpt-4o-mini"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    return db, ctx, did


def test_hook_lifecycle_add_update_move_remove_and_sync(tmp_path: Path) -> None:
    db, ctx, did = _seed_db(tmp_path)
    tid = create_template(db, ctx, did, id="tpl-main", name="Main")["template_id"]
    add_leg(db, ctx, did, template_id=tid, leg_id="P-1")
    add_leg(db, ctx, did, template_id=tid, leg_id="P-2")

    h1 = add_hook(
        db, ctx, did, template_id=tid, hook_id="hk-1", hook_type="override_ua",
        ua_mode="override", user_agent="HookUA/1.0", headers_json='{"X-One": "1"}', position=0,
    )
    assert [it["type"] for it in h1["items"]] == ["hook", "leg", "leg"]
    assert h1["leg_ids"] == ["P-1", "P-2"]

    upd = update_hook(db, ctx, did, template_id=tid, hook_id="hk-1", user_agent="HookUA/2.0", headers={"X-Two": "2"})
    assert upd["hook"]["user_agent"] == "HookUA/2.0" and upd["hook"]["headers"] == {"X-Two": "2"}

    mv = move_hook(db, ctx, did, template_id=tid, hook_id="hk-1", to_index=1)
    assert [it["type"] for it in mv["items"]] == ["leg", "hook", "leg"]

    rem = remove_hook(db, ctx, did, template_id=tid, hook_id="hk-1")
    assert [it["type"] for it in rem["items"]] == ["leg", "leg"]
    assert rem["removed_hook"]["id"] == "hk-1"


def test_subchain_lifecycle_cycle_rejection_and_delete_template_guard(tmp_path: Path) -> None:
    db, ctx, did = _seed_db(tmp_path)
    t_leaf = create_template(db, ctx, did, id="tpl-leaf", name="Leaf")["template_id"]
    add_leg(db, ctx, did, template_id=t_leaf, leg_id="P-1")
    t_top = create_template(db, ctx, did, id="tpl-top", name="Top")["template_id"]
    add_leg(db, ctx, did, template_id=t_top, leg_id="P-2")

    s1 = add_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_leaf, position=0)
    assert [it["type"] for it in s1["items"]] == ["template", "leg"]

    with pytest.raises(RoutingConflictError):
        delete_template(db, ctx, did, template_id=t_leaf)

    with pytest.raises(RoutingRepoError, match="vòng lặp"):
        add_subchain(db, ctx, did, template_id=t_leaf, sub_template_id=t_top)
    with pytest.raises(RoutingRepoError, match="vòng lặp"):
        add_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_top)
    with pytest.raises(RoutingRepoError):
        add_subchain(db, ctx, did, template_id=t_top, sub_template_id="tpl-missing")

    mv = move_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_leaf, to_index=1)
    assert mv["items"][1]["type"] == "template"
    rem = remove_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_leaf)
    assert rem["leg_ids"] == ["P-2"]


def test_set_template_items_and_rbac_enforcement(tmp_path: Path) -> None:
    db, ctx, did = _seed_db(tmp_path)
    t_leaf = create_template(db, ctx, did, id="tpl-leaf", name="Leaf")["template_id"]
    t_top = create_template(db, ctx, did, id="tpl-top", name="Top")["template_id"]

    res = set_template_items(
        db, ctx, did, template_id=t_top,
        items=[
            {"type": "hook", "hook_type": "set_headers", "id": "hk-root", "headers": {"X-Root": "1"}},
            {"type": "template", "template_id": t_leaf},
            {"type": "leg", "leg_id": "P-2"},
        ],
    )
    assert [it["type"] for it in res["items"]] == ["hook", "template", "leg"]
    assert res["leg_ids"] == ["P-2"]

    proxy = InvocationContext("proxy_client", "cli-1")
    with pytest.raises(ControlPlanePermissionError):
        add_hook(db, proxy, did, template_id=t_top, user_agent="Bad/1.0")


def test_time_lock_crud_type_switch_commit_and_undo(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_live_routing_state
    from app.atoms.L2_domain.draft_verify_commit import commit_draft, undo_version

    db, ctx, did = _seed_db(tmp_path)
    tid = create_template(db, ctx, did, id="tpl-clock", name="Clock")["template_id"]
    add_leg(db, ctx, did, template_id=tid, leg_id="P-1")
    windows = [{"start_hour": 9, "end_hour": 11}, {"start_hour": 13, "end_hour": 17}]
    added = add_hook(db, ctx, did, template_id=tid, hook_id="clock", hook_type="time_lock", time_windows=windows, pos=0)
    assert added["hook"]["mode"] == "allow"
    assert len(added["hook"]["time_windows"]) == 2
    blocked = update_hook(db, ctx, did, template_id=tid, hook_id="clock", mode="block")["hook"]
    assert blocked["mode"] == "block" and blocked["time_windows"] == added["hook"]["time_windows"]
    with pytest.raises(RoutingRepoError):
        update_hook(db, ctx, did, template_id=tid, hook_id="clock", time_windows=[])
    committed = commit_draft(db, ctx, did, base_version=1)
    with transaction(db) as conn:
        assert get_live_routing_state(conn).templates[0].items[0] == blocked
    new_did = create_draft(db, ctx)["draft_id"]
    headers = update_hook(db, ctx, new_did, template_id=tid, hook_id="clock", hook_type="set_headers",
                          headers={"X-New": "1"})["hook"]
    assert headers == {"type": "hook", "id": "clock", "hook_type": "set_headers", "headers": {"X-New": "1"}}
    restored = update_hook(db, ctx, new_did, template_id=tid, hook_id="clock", hook_type="time_lock",
                          time_windows_json='[{"start_hour":22,"end_hour":2}]')["hook"]
    assert restored["mode"] == "allow" and "headers" not in restored
    commit_draft(db, ctx, new_did, base_version=committed.version)
    undo_version(db, ctx, target_version=committed.version)
    with transaction(db) as conn:
        assert get_live_routing_state(conn).templates[0].items[0] == blocked


def test_cache_hit_guard_json_validate_commit_and_undo(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_live_routing_state
    from app.atoms.L2_domain.draft_validator import validate_draft
    from app.atoms.L2_domain.draft_verify_commit import commit_draft, undo_version

    db, ctx, did = _seed_db(tmp_path)
    tid = create_template(db, ctx, did, id="tpl-main", name="Main")["template_id"]
    raw = '[{"type":"hook","id":"guard","hook_type":"cache_hit_guard"},{"type":"leg","leg_id":"P-1"}]'
    items = set_template_items(db, ctx, did, template_id=tid, items=raw)
    expected = [{"type": "hook", "id": "guard", "hook_type": "cache_hit_guard"}, {"type": "leg", "leg_id": "P-1"}]
    assert items["items"] == expected and items["leg_ids"] == ["P-1"]
    assert validate_draft(db, did, ctx=ctx).valid
    committed = commit_draft(db, ctx, did, base_version=1)
    next_did = create_draft(db, ctx)["draft_id"]
    removed = remove_hook(db, ctx, next_did, template_id=tid, hook_id="guard")
    assert removed["removed_hook"] == expected[0]
    commit_draft(db, ctx, next_did, base_version=committed.version)
    undo_version(db, ctx, target_version=committed.version)
    with transaction(db) as conn:
        assert list(get_live_routing_state(conn).templates[0].items) == expected


def test_move_hook_and_subchain_reject_out_of_bounds_to_index(tmp_path: Path) -> None:
    db, ctx, did = _seed_db(tmp_path)
    t_leaf = create_template(db, ctx, did, id="tpl-leaf", name="Leaf")["template_id"]
    add_leg(db, ctx, did, template_id=t_leaf, leg_id="P-1")
    t_top = create_template(db, ctx, did, id="tpl-top", name="Top")["template_id"]
    add_leg(db, ctx, did, template_id=t_top, leg_id="P-2")
    add_hook(db, ctx, did, template_id=t_top, hook_id="hk-oob", hook_type="set_headers", headers={"X-A": "1"})
    add_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_leaf)

    for bad_pos in (99, -1):
        with pytest.raises(RoutingRepoError, match="to_index out of range"):
            move_hook(db, ctx, did, template_id=t_top, hook_id="hk-oob", to_index=bad_pos)
        with pytest.raises(RoutingRepoError, match="to_index out of range"):
            move_subchain(db, ctx, did, template_id=t_top, sub_template_id=t_leaf, to_index=bad_pos)

    rem = remove_hook(db, ctx, did, template_id=t_top, hook_id="hk-oob")
    assert [it["type"] for it in rem["items"]] == ["leg", "template"]
