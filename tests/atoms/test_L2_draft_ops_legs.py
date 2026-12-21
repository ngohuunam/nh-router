"""Unit tests for L2_domain/draft_ops_legs."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_routing_drafts import RoutingRepoError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_legs import (
    add_leg,
    discard_draft,
    move_leg,
    remove_leg,
    set_attribute,
    set_error_script,
)
from app.atoms.L2_domain.draft_ops_read import create_draft
from app.atoms.L2_domain.draft_ops_templates import create_template


def test_leg_chain_ops_set_attribute_and_error_script(tmp_path: Path) -> None:
    db = tmp_path / "dops_l.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})

    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    tid = create_template(db, ctx, did, name="Chain")["template_id"]
    add_leg(db, ctx, did, template_id=tid, leg_id="P-1")
    add_leg(db, ctx, did, template_id=tid, leg_id="P-2")
    moved = move_leg(db, ctx, did, template_id=tid, leg_id="P-2", to_index=0)
    assert moved["leg_ids"] == ["P-2", "P-1"]
    rem = remove_leg(db, ctx, did, template_id=tid, leg_id="P-1")
    assert rem["is_empty"] is False

    ov = set_attribute(db, ctx, did, leg_id="P-2", attr="VISION", value="block")
    assert ov["leg_override"]["fields"]["capabilities"]["VISION"]["mode"] == "block"
    es = set_error_script(db, ctx, did, leg_id="P-2", preset="persistent")
    assert es["error_script_preset"] == "persistent"


def test_discard_draft_and_invalid_attribute_rejected(tmp_path: Path) -> None:
    db = tmp_path / "dops_l2.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    with pytest.raises(RoutingRepoError):
        set_attribute(db, ctx, did, leg_id="P-1", attr="", value="x")
    disc = discard_draft(db, ctx, did)
    assert disc["status"] == "discarded"


def test_set_attribute_respects_catalog_capabilities_supported_flag(tmp_path: Path) -> None:
    db = tmp_path / "dops_l3.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(
            conn,
            {
                "id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1",
                "catalog_capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": False, "mode": "block"},
                    "IMAGE": {"supported": False, "mode": "block"},
                    "VIDEO": {"supported": False, "mode": "block"},
                },
                "capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": True, "mode": "block"},
                    "IMAGE": {"supported": True, "mode": "block"},
                    "VIDEO": {"supported": True, "mode": "block"},
                },
            },
        )
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    ov = set_attribute(db, ctx, did, leg_id="P-1", attr="VISION", value="block")
    assert ov["leg_override"]["fields"]["capabilities"]["VISION"] == {"supported": False, "mode": "block"}


def test_set_error_script_custom_merges_existing_leg_and_draft_script(tmp_path: Path) -> None:
    from app.atoms.L2_domain.error_script_rules import PRESET_SCRIPTS

    db = tmp_path / "dops_es_custom.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(
            conn,
            {
                "id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1",
                "error_script_preset": "persistent",
                "error_script": PRESET_SCRIPTS["persistent"],
            },
        )
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]

    res1 = set_error_script(db, ctx, did, leg_id="P-1", preset="custom", rules={"5xx": [{"action": "stop"}]})
    assert res1["error_script_preset"] == "custom"
    assert res1["error_script"]["5xx"] == [{"action": "stop"}]
    assert res1["error_script"]["429"] == PRESET_SCRIPTS["persistent"]["429"]

    res2 = set_error_script(
        db, ctx, did, leg_id="P-1", preset="custom", rules=[{"on": "timeout", "action": "stop"}],
    )
    assert res2["error_script"]["5xx"] == [{"action": "stop"}]
    assert res2["error_script"]["429"] == PRESET_SCRIPTS["persistent"]["429"]
    assert res2["error_script"]["timeout"] == [{"action": "stop"}]

    with pytest.raises(RoutingRepoError):
        set_error_script(db, ctx, did, leg_id="P-1", preset="custom", rules=None)


def test_set_attribute_and_commit_turn_limit_pair(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_legs import get_leg
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    db = tmp_path / "dops_turn_limit.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]

    ov1 = set_attribute(db, ctx, did, leg_id="P-1", attr="max_requests_per_turn", value=20)
    assert ov1["leg_override"]["fields"]["max_requests_per_turn"] == 20
    assert ov1["leg_override"]["fields"]["allow_requests_per_turn"] == 18

    with pytest.raises(RoutingRepoError):
        set_attribute(db, ctx, did, leg_id="P-1", attr="allow_requests_per_turn", value=25)

    commit_draft(db, ctx, did, base_version=1, draft_revision=ov1["draft_revision"])
    with transaction(db) as conn:
        leg = get_leg(conn, "P-1")
    assert (leg["max_requests_per_turn"], leg["allow_requests_per_turn"]) == (20, 18)


def test_set_attribute_model_id_commits_to_leg_catalog(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_legs import get_leg
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    db = tmp_path / "dops_model_id.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "old-model"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    draft = create_draft(db, ctx)
    changed = set_attribute(db, ctx, draft["draft_id"], leg_id="P-1", attr="model_id", value="  new-model  ")
    with transaction(db) as conn:
        assert get_leg(conn, "P-1")["model_id"] == "old-model"
    commit_draft(db, ctx, draft["draft_id"], base_version=1, draft_revision=changed["draft_revision"])
    with transaction(db) as conn:
        assert get_leg(conn, "P-1")["model_id"] == "new-model"
    with pytest.raises(RoutingRepoError):
        set_attribute(db, ctx, create_draft(db, ctx)["draft_id"], leg_id="P-1", attr="model_id", value=" ")


def test_set_attribute_template_stop_on_turn_limit_clone_commit_and_undo(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_live_routing_state
    from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
    from app.atoms.L2_domain.draft_ops_templates import clone_template
    from app.atoms.L2_domain.draft_verify_commit import commit_draft, undo_version

    db = tmp_path / "dops_tpl_stop_400.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    d1 = create_draft(db, ctx)
    tid = create_template(db, ctx, d1["draft_id"], id="tpl-1", name="Main")["template_id"]
    add_leg(db, ctx, d1["draft_id"], template_id=tid, leg_id="P-1")
    c1 = commit_draft(db, ctx, d1["draft_id"], base_version=1)

    d2 = create_draft(db, ctx)
    with pytest.raises(RoutingRepoError):
        set_attribute(db, ctx, d2["draft_id"], template_id=tid, attr="unknown_tpl_attr", value=True)
    r_on = set_attribute(db, ctx, d2["draft_id"], template_id=tid, attr="stop_on_turn_limit", value=True)
    assert r_on["template"]["stop_on_turn_limit"] is True
    cloned = clone_template(db, ctx, d2["draft_id"], source=tid, new_id="tpl-2", name="Copy")
    assert cloned["template"]["stop_on_turn_limit"] is True
    c2 = commit_draft(db, ctx, d2["draft_id"], base_version=c1.version)

    with transaction(db) as conn:
        live = {t.id: t for t in get_live_routing_state(conn).templates}
        snap = rebuild_snapshot_from_db(conn)
    assert live["tpl-1"].stop_on_turn_limit is True and live["tpl-2"].stop_on_turn_limit is True
    assert snap.templates_by_id["tpl-1"].stop_on_turn_limit is True

    undo_version(db, ctx, target_version=c1.version)
    with transaction(db) as conn:
        live_after = {t.id: t for t in get_live_routing_state(conn).templates}
        snap_after = rebuild_snapshot_from_db(conn)
    assert live_after["tpl-1"].stop_on_turn_limit is False
    assert snap_after.templates_by_id["tpl-1"].stop_on_turn_limit is False
    assert c2.version > c1.version


def test_turn_limit_scope_items_and_strict_ceiling_guard(tmp_path: Path) -> None:
    db = tmp_path / "dops_v048.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    tid = create_template(db, ctx, did, id="tpl-1", name="Main")["template_id"]

    # Strict active-ceiling guard: stop/return_400 rejected without max_requests_per_turn > 0
    with pytest.raises(RoutingRepoError, match="stop/400"):
        set_error_script(db, ctx, did, leg_id="P-1", preset="custom", rules={"turn_limit": [{"action": "stop"}]})

    set_attribute(db, ctx, did, leg_id="P-1", attr="max_requests_per_turn", value=4)
    set_attribute(db, ctx, did, leg_id="P-1", attr="turn_limit_scope", value="session")
    es_ok = set_error_script(db, ctx, did, leg_id="P-1", preset="custom", rules={"turn_limit": [{"action": "return_400"}]})
    assert es_ok["error_script"]["turn_limit"] == [{"action": "stop"}]

    # Cannot clear max_requests_per_turn while turn_limit -> stop is active
    with pytest.raises(RoutingRepoError, match="stop/400"):
        set_attribute(db, ctx, did, leg_id="P-1", attr="max_requests_per_turn", value=None)

    with pytest.raises(RoutingRepoError):
        set_attribute(db, ctx, did, leg_id="P-1", attr="turn_limit_scope", value="bad")

    # set_attribute(template_id=..., attr="items") & add_leg(item=...)
    r_items = set_attribute(
        db, ctx, did, template_id=tid, attr="items",
        value=[
            {"type": "hook", "hook_type": "override_ua", "id": "hk-1", "ua_mode": "override", "user_agent": "UA/1"},
            {"type": "leg", "leg_id": "P-1"},
        ],
    )
    assert [it["type"] for it in r_items["items"]] == ["hook", "leg"] and r_items["leg_ids"] == ["P-1"]
    r_hk = add_leg(db, ctx, did, template_id=tid, item={"type": "hook", "hook_type": "set_headers", "id": "hk-2", "headers": {"X-A": "1"}})
    assert len(r_hk["items"]) == 3


def test_set_attribute_per_chain_leg_enabled_isolated_and_preserved_across_move(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_draft

    db = tmp_path / "dops_chain_toggle.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    t1 = create_template(db, ctx, did, id="tpl-1", name="T1")["template_id"]
    t2 = create_template(db, ctx, did, id="tpl-2", name="T2")["template_id"]
    add_leg(db, ctx, did, template_id=t1, leg_id="P-1")
    add_leg(db, ctx, did, template_id=t1, leg_id="P-2")
    add_leg(db, ctx, did, template_id=t2, leg_id="P-1")

    with pytest.raises(RoutingRepoError, match="Unsupported chain leg attribute"):
        set_attribute(db, ctx, did, template_id=t1, leg_id="P-1", attr="max_context", value=1000)

    r_off = set_attribute(db, ctx, did, template_id=t1, leg_id="P-1", attr="enabled", value=False)
    assert r_off["enabled"] is False
    assert r_off["items"] == [{"type": "leg", "leg_id": "P-1", "enabled": False}, {"type": "leg", "leg_id": "P-2"}]

    moved = move_leg(db, ctx, did, template_id=t1, leg_id="P-1", to_index=1)
    assert moved["items"] == [{"type": "leg", "leg_id": "P-2"}, {"type": "leg", "leg_id": "P-1", "enabled": False}]

    with transaction(db) as conn:
        st = get_draft(conn, did).state
    assert st["leg_overrides"] == {}
    t2_obj = next(t for t in st["templates"] if t["id"] == t2)
    assert t2_obj["items"] == [{"type": "leg", "leg_id": "P-1"}]

    r_on = set_attribute(db, ctx, did, template_id=t1, leg_id="P-1", attr="enabled", value=True)
    assert r_on["enabled"] is True
    assert r_on["items"] == [{"type": "leg", "leg_id": "P-2"}, {"type": "leg", "leg_id": "P-1"}]
