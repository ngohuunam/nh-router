"""Unit tests for L1_persistence/repo_catalog_legs."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_legs import (
    create_leg,
    delete_leg,
    get_leg,
    list_catalog,
    update_leg,
)
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_leg_crud_bounds_and_revision_bump(tmp_path: Path) -> None:
    db = tmp_path / "legs.db"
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
        with pytest.raises(CatalogValidationError):
            create_leg(
                conn,
                {
                    "provider_id": "p1",
                    "name": "Bad Bounds",
                    "model_id": "gpt-4o",
                    "max_context": 1000,
                    "allow_context_up_to": 2000,
                },
            )
        leg = create_leg(conn, {"provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        assert leg["id"] == "P-1"
        assert leg["entity_revision"] == 1
        upd = update_leg(conn, "P-1", {"allow_output_up_to": 4096})
        assert upd["entity_revision"] == 2
        assert upd["allow_output_up_to"] == 4096


def test_list_catalog_and_delete_leg(tmp_path: Path) -> None:
    db = tmp_path / "legs2.db"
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
        create_leg(conn, {"provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cat = list_catalog(conn)
        assert len(cat["providers"]) == 1
        assert len(cat["legs"]) == 1
        assert get_leg(conn, "P-1")["credentials"] == []
        delete_leg(conn, "P-1")
        assert list_catalog(conn)["legs"] == []


def test_m7_r2_leg_validates_time_windows_and_error_script(tmp_path: Path) -> None:
    db = tmp_path / "legs_r2.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        with pytest.raises(CatalogValidationError):
            create_leg(conn, {"provider_id": "p1", "name": "BadTW", "model_id": "m1", "time_windows": [{"start_hour": 25, "end_hour": -1}]})
        with pytest.raises(CatalogValidationError):
            create_leg(conn, {"provider_id": "p1", "name": "BadES", "model_id": "m1", "error_script": {"bogus": []}})
        lg = create_leg(conn, {"provider_id": "p1", "name": "Good", "model_id": "m1"})
        with pytest.raises(CatalogValidationError):
            update_leg(conn, lg["id"], {"time_windows": ["bad"]})
        with pytest.raises(CatalogValidationError):
            update_leg(conn, lg["id"], {"error_script": {"bogus": []}})


def test_default_leg_capabilities_support_all_five_gates(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_legs import DEFAULT_LEG_CAPABILITIES

    for cap in ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"):
        assert DEFAULT_LEG_CAPABILITIES[cap]["supported"] is True
    db = tmp_path / "caps.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        leg = create_leg(conn, {"provider_id": "p1", "name": "Vis", "model_id": "gpt-4o"})
        for cap in ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"):
            assert leg["capabilities"][cap]["supported"] is True
        assert leg["capabilities"]["TEXT"]["mode"] == "allow"
        assert leg["capabilities"]["VISION"]["mode"] == "block"


def test_rem03_leg_validates_capabilities_and_catalog_capabilities(tmp_path: Path) -> None:
    import json

    db = tmp_path / "legs_rem03.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        ok_leg = create_leg(
            conn,
            {
                "provider_id": "p1",
                "name": "PartialOk",
                "model_id": "gpt-4o",
                "capabilities": {"TEXT": {"supported": True, "mode": "block"}},
                "catalog_capabilities": {"IMAGE": {"supported": False}},
            },
        )
        assert ok_leg["capabilities"]["TEXT"] == {"supported": True, "mode": "block"}
        assert ok_leg["catalog_capabilities"]["IMAGE"] == {"supported": False}

        bad_caps_list = [
            {"TEXT": {"supported": True, "mode": "bogus"}},
            {"TEXT": {"mode": True}},
            {"TEXT": {"supported": "yes"}},
            {"TEXT": "bad"},
            {"BOGUS": {"supported": True}},
        ]
        for bad in bad_caps_list:
            for field in ("capabilities", "catalog_capabilities"):
                with pytest.raises(CatalogValidationError):
                    create_leg(conn, {"provider_id": "p1", "name": "Bad", "model_id": "m1", field: bad})
                with pytest.raises(CatalogValidationError):
                    create_leg(conn, {"provider_id": "p1", "name": "BadJ", "model_id": "m1", f"{field}_json": json.dumps(bad)})
                with pytest.raises(CatalogValidationError):
                    update_leg(conn, ok_leg["id"], {field: bad})
                with pytest.raises(CatalogValidationError):
                    update_leg(conn, ok_leg["id"], {f"{field}_json": json.dumps(bad)})

        upd = update_leg(
            conn,
            ok_leg["id"],
            {"capabilities": {"VISION": {"supported": False}}, "catalog_capabilities": {"VIDEO": {"supported": True, "mode": "block"}}},
        )
        assert upd["capabilities"]["VISION"] == {"supported": False}
        assert upd["catalog_capabilities"]["VIDEO"] == {"supported": True, "mode": "block"}


def test_leg_turn_limit_crud_and_defaults(tmp_path: Path) -> None:
    db = tmp_path / "legs_tl.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        lg = create_leg(conn, {"provider_id": "p1", "name": "TurnLeg", "model_id": "m1", "max_requests_per_turn": 20})
        assert (lg["max_requests_per_turn"], lg["allow_requests_per_turn"]) == (20, 18)
        upd = update_leg(conn, lg["id"], {"allow_requests_per_turn": 19})
        assert (upd["max_requests_per_turn"], upd["allow_requests_per_turn"]) == (20, 19)
        upd2 = update_leg(conn, lg["id"], {"allow_requests_per_turn": None})
        assert (upd2["max_requests_per_turn"], upd2["allow_requests_per_turn"]) == (None, None)


def test_leg_turn_limit_scope_strict_stop_rule_and_template_items_delete_guard(tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
    from app.atoms.L1_persistence.repo_catalog_legs import DEFAULT_ERROR_SCRIPT
    from app.atoms.L1_persistence.repo_catalog_providers import update_provider
    from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError

    assert DEFAULT_ERROR_SCRIPT["turn_limit"] == [{"action": "next_leg"}]
    db = tmp_path / "legs_v048.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        stop_es = {**DEFAULT_ERROR_SCRIPT, "turn_limit": [{"action": "stop"}]}
        with pytest.raises(CatalogValidationError):
            create_leg(conn, {"provider_id": "p1", "name": "NoCeil", "model_id": "m1", "error_script": stop_es})

        lg = create_leg(
            conn,
            {
                "id": "P-1", "provider_id": "p1", "name": "WithCeil", "model_id": "m1",
                "max_requests_per_turn": 10, "turn_limit_scope": "session", "error_script": stop_es,
            },
        )
        assert lg["turn_limit_scope"] == "session"
        with pytest.raises(CatalogValidationError):
            update_leg(conn, "P-1", {"max_requests_per_turn": None})

        # Cred ceiling permits turn_limit -> stop even if leg & provider have None
        lg2 = create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "CredCeil", "model_id": "m1"})
        add_leg_credential(conn, "P-2", {"label": "K1", "secret": "sk-1234567890", "max_requests_per_turn": 5})
        upd = update_leg(conn, "P-2", {"error_script": stop_es})
        assert upd["error_script"]["turn_limit"] == [{"action": "stop"}]

        # Provider ceiling permits simultaneous leg update clearing max_requests_per_turn
        update_provider(conn, "p1", {"max_requests_per_turn": 20})
        upd_prov = update_leg(conn, "P-1", {"max_requests_per_turn": None, "turn_limit_scope": "turn"})
        assert upd_prov["turn_limit_scope"] == "turn"

        # delete_leg blocked by template_items reference
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('t1', 'T1', 0, 1.0, 1.0)")
        conn.execute("INSERT INTO template_items (template_id, position, item_type, leg_id) VALUES ('t1', 0, 'leg', 'P-1')")
        with pytest.raises(CatalogConflictError):
            delete_leg(conn, "P-1")
