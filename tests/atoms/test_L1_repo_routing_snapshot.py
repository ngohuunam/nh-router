"""Unit tests for L1_persistence/repo_routing_snapshot."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_catalog_clients import get_client, update_client
from app.atoms.L1_persistence.repo_routing_records import RoutingConflictError, RoutingNotFoundError
from app.atoms.L1_persistence.repo_routing_snapshot import (
    _apply_leg_overrides,
    _replace_templates_and_assignments,
    build_initial_draft_state,
    get_live_routing_state,
    get_previous_version,
    get_routing_state_meta,
    get_version,
    list_recent_versions,
    list_versions_after,
)
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_live_state_versions_and_missing_version_error(tmp_path: Path) -> None:
    db = tmp_path / "rsnap.db"
    init_database(db)
    with transaction(db) as conn:
        meta = get_routing_state_meta(conn)
        assert meta.current_version == 1
        base_ver, state = build_initial_draft_state(conn)
        assert base_ver == 1
        assert ASSISTANT_CLIENT_ID in state["client_assignments"]
        assert get_version(conn, 1).version == 1
        assert len(list_recent_versions(conn)) == 1
        assert list_versions_after(conn, 0) != ()
        with pytest.raises(RoutingNotFoundError):
            get_previous_version(conn, 1)


def test_replace_templates_and_apply_leg_overrides_checks_revision(tmp_path: Path) -> None:
    db = tmp_path / "rsnap2.db"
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
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        update_client(conn, ASSISTANT_CLIENT_ID, {"unused_capabilities": ["VISION", "IMAGE"]})
        _replace_templates_and_assignments(
            conn,
            {
                "templates": [{"id": "tpl-1", "name": "Default", "sort_order": 0, "leg_ids": ["P-1"]}],
                "client_assignments": {ASSISTANT_CLIENT_ID: {
                    "TEXT_TOOL": "tpl-1", "VISION": "tpl-1", "IMAGE": None,
                }},
            },
            {ASSISTANT_CLIENT_ID},
            100.0,
        )
        assert get_live_routing_state(conn).client_assignments[ASSISTANT_CLIENT_ID]["TEXT_TOOL"] == "tpl-1"
        assert get_client(conn, ASSISTANT_CLIENT_ID)["unused_capabilities"] == ["IMAGE"]

        with pytest.raises(RoutingConflictError):
            _apply_leg_overrides(
                conn,
                {"P-1": {"base_entity_revision": 999, "fields": {"enabled": False}}},
                check_rev=True,
                ignore_missing=False,
                ts=101.0,
            )
        _apply_leg_overrides(
            conn,
            {"P-1": {"base_entity_revision": 1, "fields": {"enabled": False}}},
            check_rev=True,
            ignore_missing=False,
            ts=102.0,
        )
        assert conn.execute("SELECT enabled, entity_revision FROM legs WHERE id = 'P-1'").fetchone()[:] == (0, 2)


def test_m7_r2_bug10_snapshot_overrides_strict_bool_preset_and_client_rename_chars(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_routing_records import RoutingRepoError
    from app.atoms.L1_persistence.repo_routing_snapshot import _apply_client_mutations

    db = tmp_path / "rsnap_r2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        _apply_leg_overrides(conn, {"P-1": {"fields": {"enabled": "false"}}}, check_rev=False, ignore_missing=False, ts=105.0)
        assert conn.execute("SELECT enabled FROM legs WHERE id = 'P-1'").fetchone()[0] == 0
        for bad_fields in ({"error_script_preset": "bogus"}, {"allow_context_up_to": "bad"}, {"enabled": "maybe"}):
            with pytest.raises(RoutingRepoError):
                _apply_leg_overrides(conn, {"P-1": {"fields": bad_fields}}, check_rev=False, ignore_missing=False, ts=106.0)
        with pytest.raises(RoutingRepoError):
            _apply_client_mutations(conn, {"client_renames": {"c1": "bad\nname"}}, 107.0)


def test_apply_leg_overrides_deep_merges_capabilities_preserving_supported(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_legs import get_leg

    db = tmp_path / "rsnap_caps.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(
            conn,
            {
                "id": "P-1",
                "provider_id": "p1",
                "name": "Fast",
                "model_id": "gpt-4o",
                "capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": False, "mode": "block"},
                },
            },
        )
        _apply_leg_overrides(
            conn,
            {"P-1": {"fields": {"capabilities": {"VISION": {"mode": "allow"}}}}},
            check_rev=False,
            ignore_missing=False,
            ts=110.0,
        )
        caps = get_leg(conn, "P-1", include_credentials=False)["capabilities"]
        assert caps["TEXT"] == {"supported": True, "mode": "allow"}
        assert caps["VISION"] == {"supported": False, "mode": "allow"}


def test_replace_templates_roundtrips_hooks_subchains_and_override_turn_limit_scope(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_legs import get_leg
    from app.atoms.L1_persistence.repo_routing_records import RoutingRepoError
    from app.atoms.L1_persistence.repo_routing_snapshot import list_templates

    db = tmp_path / "rsnap_chains.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})
        _replace_templates_and_assignments(
            conn,
            {
                "templates": [
                    {
                        "id": "tpl-parent", "name": "Parent", "sort_order": 0,
                        "items": [
                            {"type": "hook", "hook_type": "set_headers", "headers": {"X-Chain": "1"}},
                            {"type": "template", "template_id": "tpl-child"},
                            {"type": "leg", "leg_id": "P-1"},
                        ],
                    },
                    {"id": "tpl-child", "name": "Child", "sort_order": 1, "leg_ids": ["P-2"]},
                ],
                "client_assignments": {},
            },
            {ASSISTANT_CLIENT_ID},
            200.0,
        )
        tpls = {t.id: t for t in list_templates(conn)}
        assert tpls["tpl-parent"].leg_ids == ("P-1",)
        assert tpls["tpl-parent"].items[0] == {"type": "hook", "hook_type": "set_headers", "headers": {"X-Chain": "1"}}
        assert tpls["tpl-parent"].items[1] == {"type": "template", "template_id": "tpl-child"}
        assert tpls["tpl-child"].items == ({"type": "leg", "leg_id": "P-2"},)

        _apply_leg_overrides(conn, {"P-1": {"fields": {"turn_limit_scope": "session"}}}, check_rev=False, ignore_missing=False, ts=201.0)
        assert get_leg(conn, "P-1", include_credentials=False)["turn_limit_scope"] == "session"
        with pytest.raises(RoutingRepoError):
            _apply_leg_overrides(conn, {"P-1": {"fields": {"turn_limit_scope": "bogus"}}}, check_rev=False, ignore_missing=False, ts=202.0)
