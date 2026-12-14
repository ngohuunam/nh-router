"""Unit tests for L1_persistence/repo_template_chains."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.repo_routing_records import RoutingConflictError, RoutingRepoError, opt_bool
from app.atoms.L1_persistence.repo_template_chains import (
    hydrate_template_items,
    normalize_template_items,
    replace_template_chains,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_normalize_template_items_mixed_and_legacy_fallback() -> None:
    items, leg_ids = normalize_template_items(
        {
            "items": [
                {"type": "hook", "hook_type": "override_ua", "id": "h1", "ua_mode": "override", "user_agent": "Bot/1", "headers": {"X-H": "v", "Authorization": "secret"}},
                {"type": "leg", "leg_id": "P-1"},
                {"type": "template", "template_id": "tpl-sub"},
                {"type": "leg", "leg_id": "P-2"},
            ]
        }
    )
    assert leg_ids == ["P-1", "P-2"]
    assert items[0] == {"type": "hook", "hook_type": "override_ua", "id": "h1", "ua_mode": "override", "user_agent": "Bot/1", "headers": {"X-H": "v"}}
    assert items[2] == {"type": "template", "template_id": "tpl-sub"}

    legacy_items, legacy_lids = normalize_template_items({"leg_ids": ["P-1", "P-2"]})
    assert legacy_lids == ["P-1", "P-2"]
    assert legacy_items == [{"type": "leg", "leg_id": "P-1"}, {"type": "leg", "leg_id": "P-2"}]

    for bad in (
        {"items": "not-list"},
        {"items": [{"type": "bogus"}]},
        {"items": [{"type": "leg"}]},
        {"items": [{"type": "template"}]},
        {"items": [{"type": "hook", "hook_type": "bad_hook"}]},
        {"items": [{"type": "hook", "hook_type": "override_ua", "ua_mode": "invalid"}]},
        {"items": [{"type": "hook", "hook_type": "set_headers", "headers": {"Bad Key": "1"}}]},
    ):
        with pytest.raises(RoutingRepoError):
            normalize_template_items(bad)


def test_replace_template_chains_two_pass_and_hydrate_with_legacy_fallback(tmp_path: Path) -> None:
    db = tmp_path / "chains.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})

        # Parent template A (sort_order=0) references sub-template B (sort_order=1) before B is ordered
        replace_template_chains(
            conn,
            [
                {
                    "id": "tpl-a", "name": "Parent", "sort_order": 0,
                    "items": [
                        {"type": "hook", "hook_type": "override_ua", "ua_mode": "override", "user_agent": "Hermes/1.0"},
                        {"type": "template", "template_id": "tpl-b"},
                        {"type": "leg", "leg_id": "P-1"},
                    ],
                },
                {
                    "id": "tpl-b", "name": "Child", "sort_order": 1,
                    "items": [{"type": "leg", "leg_id": "P-2"}],
                },
            ],
            100.0,
            opt_bool_fn=opt_bool,
        )
        items_map, legs_map = hydrate_template_items(conn)
        assert legs_map["tpl-a"] == ("P-1",)
        assert legs_map["tpl-b"] == ("P-2",)
        assert items_map["tpl-a"][0]["user_agent"] == "Hermes/1.0"
        assert items_map["tpl-a"][1] == {"type": "template", "template_id": "tpl-b"}
        assert items_map["tpl-a"][2] == {"type": "leg", "leg_id": "P-1"}

        # Simulate raw legacy insert into templates + template_legs without template_items
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-leg', 'Legacy', 2, 1.0, 1.0)")
        conn.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-leg', 'P-1', 0)")
        items_map2, legs_map2 = hydrate_template_items(conn)
        assert legs_map2["tpl-leg"] == ("P-1",)
        assert items_map2["tpl-leg"] == ({"type": "leg", "leg_id": "P-1"},)

        with pytest.raises(RoutingConflictError):
            replace_template_chains(
                conn,
                [{"id": "tpl-bad", "name": "Bad", "items": [{"type": "template", "template_id": "missing-sub"}]}],
                101.0,
                opt_bool_fn=opt_bool,
            )


def test_hook_headers_case_insensitive_dedup_and_corrupt_type_override(tmp_path: Path) -> None:
    items, _ = normalize_template_items(
        {
            "items": [
                {
                    "type": "hook",
                    "hook_type": "set_headers",
                    "headers": {"X-Foo": "old", "X-Keep": "1", "x-foo": "new"},
                }
            ]
        }
    )
    assert items == [{"type": "hook", "hook_type": "set_headers", "headers": {"X-Keep": "1", "x-foo": "new"}}]

    db = tmp_path / "corrupt_hook.db"
    init_database(db)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-c', 'Corrupt', 0, 1.0, 1.0)"
        )
        conn.execute(
            "INSERT INTO template_items (template_id, position, item_type, leg_id, sub_template_id, config_json) "
            "VALUES ('tpl-c', 0, 'hook', NULL, NULL, '{\"type\":\"leg\",\"hook_type\":\"override_ua\"}')"
        )
        items_map, _ = hydrate_template_items(conn)
        assert items_map["tpl-c"][0]["type"] == "hook"
        assert items_map["tpl-c"][0]["hook_type"] == "override_ua"


def test_time_lock_normalize_persist_and_hydrate(tmp_path: Path) -> None:
    raw = {"type": "hook", "id": "clock", "hook_type": "time_lock", "mode": "block",
           "time_windows": [{"start_hour": 9.5, "end_hour": 11}, {"start_hour": 13, "end_hour": 17, "tz_offset": 0}],
           "ua_mode": "override", "user_agent": "Stale/1", "headers": {"X-Stale": "1"}}
    items, leg_ids = normalize_template_items({"items": [raw]})
    expected = {"type": "hook", "id": "clock", "hook_type": "time_lock", "mode": "block",
                "time_windows": [{"start_hour": 9.5, "end_hour": 11, "tz_offset": 7},
                                 {"start_hour": 13, "end_hour": 17, "tz_offset": 0}]}
    assert items == [expected] and leg_ids == []
    with pytest.raises(RoutingRepoError):
        normalize_template_items({"items": [{**raw, "time_windows": []}]})
    db = tmp_path / "time_lock.db"
    init_database(db)
    with transaction(db) as conn:
        replace_template_chains(conn, [{"id": "clock-tpl", "name": "Clock", "items": items}], 1, opt_bool_fn=opt_bool)
        hydrated, _ = hydrate_template_items(conn)
        assert hydrated["clock-tpl"] == (expected,)


def test_cache_hit_guard_persists_only_common_fields(tmp_path: Path) -> None:
    expected = {"type": "hook", "id": "guard", "hook_type": "cache_hit_guard", "label": "Cache"}
    raw = {**expected, "label": " Cache ", "ua_mode": "override", "user_agent": "Old/1", "headers": {"X-Old": "1"},
           "mode": "block", "time_windows": [{"start_hour": 9, "end_hour": 11}], "threshold": 0.9}
    assert normalize_template_items({"items": [raw]}) == ([expected], [])
    with pytest.raises(RoutingRepoError, match="hook.label"):
        normalize_template_items({"items": [{**raw, "label": True}]})
    db = tmp_path / "guard.db"
    init_database(db)
    with transaction(db) as conn:
        replace_template_chains(conn, [{"id": "tpl", "name": "Main", "items": [raw]}], 1, opt_bool_fn=opt_bool)
        hydrated, _ = hydrate_template_items(conn)
        assert hydrated["tpl"] == (expected,)


def test_per_chain_leg_enabled_persist_hydrate_and_validation(tmp_path: Path) -> None:
    items, leg_ids = normalize_template_items(
        {
            "items": [
                {"type": "leg", "leg_id": "P-1", "enabled": False},
                {"type": "leg", "leg_id": "P-2", "enabled": True},
            ]
        }
    )
    assert leg_ids == ["P-1", "P-2"]
    assert items == [{"type": "leg", "leg_id": "P-1", "enabled": False}, {"type": "leg", "leg_id": "P-2"}]

    with pytest.raises(RoutingRepoError):
        normalize_template_items({"items": [{"type": "leg", "leg_id": "P-1", "enabled": "invalid-bool"}]})

    db = tmp_path / "chain_leg_toggle.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        create_leg(conn, {"id": "P-2", "provider_id": "p1", "name": "L2", "model_id": "m2"})
        replace_template_chains(
            conn,
            [{"id": "tpl-1", "name": "Main", "sort_order": 0, "items": items}],
            100.0,
            opt_bool_fn=opt_bool,
        )
        items_map, legs_map = hydrate_template_items(conn)
        assert legs_map["tpl-1"] == ("P-1", "P-2")
        assert items_map["tpl-1"] == ({"type": "leg", "leg_id": "P-1", "enabled": False}, {"type": "leg", "leg_id": "P-2"})
