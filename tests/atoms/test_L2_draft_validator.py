"""Unit tests for L2_domain/draft_validator."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_engine import create_draft, create_template
from app.atoms.L2_domain.draft_validator import _validate_state, validate_draft


def test_validate_draft_empty_template_and_duplicate_name_errors(tmp_path: Path) -> None:
    db = tmp_path / "dval.db"
    init_database(db)
    ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    did = create_draft(db, ctx)["draft_id"]
    create_template(db, ctx, did, name="EmptyTpl")
    res = validate_draft(db, did, ctx=ctx)
    assert res.valid is False
    assert any("không có leg nào" in e for e in res.errors)


def test_validate_state_detects_entity_revision_conflict(tmp_path: Path) -> None:
    db = tmp_path / "dval2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    val, rev_conflict = _validate_state(
        {"templates": [], "leg_overrides": {"P-1": {"base_entity_revision": 99, "fields": {"enabled": False}}}},
        {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]},
        [],
        check_rev=True,
        allow_empty_baseline=True,
    )
    assert rev_conflict is True
    assert val.valid is False


def test_validate_state_allows_blocked_cap_when_catalog_unsupported_but_rejects_allow(tmp_path: Path) -> None:
    db = tmp_path / "dval3.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        leg = create_leg(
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
    ok_val, _ = _validate_state(
        {"templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}], "leg_overrides": {}},
        {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]},
        [],
        check_rev=True,
        allow_empty_baseline=True,
    )
    assert ok_val.valid is True
    assert ok_val.errors == ()

    bad_val, _ = _validate_state(
        {
            "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
            "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"capabilities": {"VISION": {"supported": False, "mode": "allow"}}}}},
        },
        {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]},
        [],
        check_rev=True,
        allow_empty_baseline=True,
    )
    assert bad_val.valid is False
    assert any("không hỗ trợ VISION nhưng đang bật allow" in e for e in bad_val.errors)


def test_rem07_validate_state_error_script_none_matches_overlay_draft_state(tmp_path: Path) -> None:
    from app.atoms.L2_domain.error_script_rules import PRESET_SCRIPTS
    from app.atoms.L2_domain.routing_overlay_view import overlay_draft_state

    db = tmp_path / "dval_rem07.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    cat = {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]}
    base_tpl = [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}]

    st1 = {"templates": base_tpl, "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"error_script": None}}}}
    val1, _ = _validate_state(st1, cat, [], check_rev=True, allow_empty_baseline=True)
    assert val1.valid is True and val1.errors == ()

    st2 = {
        "templates": base_tpl,
        "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"error_script_preset": "persistent", "error_script": None}}},
    }
    val2, _ = _validate_state(st2, cat, [], check_rev=True, allow_empty_baseline=True)
    assert val2.valid is True and val2.errors == ()
    ov2 = overlay_draft_state(st2, cat, [])
    assert ov2["legs_by_id"]["P-1"]["error_script"] == PRESET_SCRIPTS["persistent"]

    st3 = {
        "templates": base_tpl,
        "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"error_script_preset": "custom", "error_script": None}}},
    }
    val3, _ = _validate_state(st3, cat, [], check_rev=True, allow_empty_baseline=True)
    assert val3.valid is True and val3.errors == ()

    leg_no_es = {**leg, "error_script": None, "error_script_preset": "custom"}
    cat_no_es = {"providers": cat["providers"], "legs": [leg_no_es]}
    val4, _ = _validate_state(st3, cat_no_es, [], check_rev=True, allow_empty_baseline=True)
    assert val4.valid is False and any("P-1.error_script:" in e for e in val4.errors)

    st5 = {
        "templates": base_tpl,
        "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"error_script": {"5xx": [{"action": "bogus"}]}}}},
    }
    val5, _ = _validate_state(st5, cat, [], check_rev=True, allow_empty_baseline=True)
    assert val5.valid is False and any("P-1.error_script:" in e for e in val5.errors)


def test_validate_state_chains_cycles_diamond_and_turn_limit_ceiling(tmp_path: Path) -> None:
    db = tmp_path / "dval_v048.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    cat = {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]}

    # Cycle rejected, Diamond accepted
    cyc_st = {
        "templates": [
            {"id": "a", "name": "A", "sort_order": 0, "items": [{"type": "template", "template_id": "b"}]},
            {"id": "b", "name": "B", "sort_order": 1, "items": [{"type": "template", "template_id": "a"}]},
        ],
        "leg_overrides": {},
    }
    v_cyc, _ = _validate_state(cyc_st, cat, [], check_rev=False, allow_empty_baseline=True)
    assert v_cyc.valid is False and any("vòng lặp" in e for e in v_cyc.errors)

    dia_st = {
        "templates": [
            {"id": "leaf", "name": "Leaf", "sort_order": 0, "items": [{"type": "leg", "leg_id": "P-1"}]},
            {"id": "sa", "name": "SA", "sort_order": 1, "items": [{"type": "template", "template_id": "leaf"}]},
            {"id": "sb", "name": "SB", "sort_order": 2, "items": [{"type": "template", "template_id": "leaf"}]},
            {"id": "top", "name": "Top", "sort_order": 3, "items": [{"type": "template", "template_id": "sa"}, {"type": "template", "template_id": "sb"}]},
        ],
        "leg_overrides": {},
    }
    v_dia, _ = _validate_state(dia_st, cat, [], check_rev=False, allow_empty_baseline=True)
    assert v_dia.valid is True

    # turn_limit=stop rejected when ceiling absent, allowed when ceiling added in draft override
    bad_tl = {
        "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
        "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"error_script": {"turn_limit": [{"action": "stop"}]}}}},
    }
    v_bad_tl, _ = _validate_state(bad_tl, cat, [], check_rev=True, allow_empty_baseline=True)
    assert v_bad_tl.valid is False and any("stop/400" in e for e in v_bad_tl.errors)

    good_tl = {
        "templates": [{"id": "t1", "name": "T1", "sort_order": 0, "leg_ids": ["P-1"]}],
        "leg_overrides": {"P-1": {"base_entity_revision": 1, "fields": {"max_requests_per_turn": 4, "turn_limit_scope": "session", "error_script": {"turn_limit": [{"action": "stop"}]}}}},
    }
    v_good_tl, _ = _validate_state(good_tl, cat, [], check_rev=True, allow_empty_baseline=True)
    assert v_good_tl.valid is True


def test_validate_state_warns_when_all_chain_legs_disabled_but_remains_valid(tmp_path: Path) -> None:
    db = tmp_path / "dval_chain_off.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        leg = create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
    cat = {"providers": [{"id": "p1", "status": "active", "billing_mode": "topup"}], "legs": [leg]}
    clients = [{"id": "cli-1", "name": "Bot", "enabled": True, "is_internal": False, "assignments": {"TEXT_TOOL": "t1"}}]
    st = {
        "templates": [{"id": "t1", "name": "Main", "sort_order": 0, "items": [{"type": "leg", "leg_id": "P-1", "enabled": False}]}],
        "leg_overrides": {},
        "client_assignments": {"cli-1": {"TEXT_TOOL": "t1"}},
    }
    val, _ = _validate_state(st, cat, clients, check_rev=False)
    assert val.valid is True
    assert any("đang tắt toàn bộ leg" in w for w in val.warnings)
    assert any("đang tắt 100% leg" in w for w in val.warnings)


@pytest.mark.parametrize("model_id", [None, "", "   ", 12, False])
def test_validate_state_rejects_invalid_model_override(model_id) -> None:
    state = {"leg_overrides": {"L1": {"fields": {"model_id": model_id}}}}
    catalog = {"legs": [{"id": "L1", "entity_revision": 1}]}
    result, conflict = _validate_state(state, catalog, [], check_rev=False)
    assert not result.valid
    assert not conflict
    assert result.errors == ("L1.model_id phải là chuỗi không rỗng",)
