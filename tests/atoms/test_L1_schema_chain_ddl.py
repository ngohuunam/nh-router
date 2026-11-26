"""Unit tests for L1_persistence/schema_chain_ddl."""
from __future__ import annotations

import sqlite3

import pytest

from app.atoms.L1_persistence.schema_chain_ddl import (
    CHAIN_DDL_STATEMENTS,
    CHAIN_INDEXES,
    CHAIN_TABLES,
    LEG_CREDENTIALS_REBUILD_SQL,
    LEG_CREDENTIALS_TARGET_COLS,
    TURN_LIMIT_SCOPE_MIGRATIONS,
)
from app.atoms.L1_persistence.schema_ddl import apply_schema


def test_chain_ddl_constants_and_target_cols() -> None:
    assert CHAIN_TABLES == ("template_items",)
    assert CHAIN_INDEXES == ("idx_tpl_items_leg", "idx_tpl_items_sub")
    assert len(CHAIN_DDL_STATEMENTS) == 3
    assert len(TURN_LIMIT_SCOPE_MIGRATIONS) == 3
    assert {t for t, _, _ in TURN_LIMIT_SCOPE_MIGRATIONS} == {"providers", "legs", "leg_credentials"}
    assert "turn_limit_scope" in LEG_CREDENTIALS_TARGET_COLS
    assert "'disabled'" in LEG_CREDENTIALS_REBUILD_SQL
    assert "leg_credentials__new" in LEG_CREDENTIALS_REBUILD_SQL


def test_template_items_constraints_enforced() -> None:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        apply_schema(conn)
        conn.execute(
            "INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at) "
            "VALUES ('p1', 'P1', 'P', 'https://api.example.com', 'openai', 'api_key', 'topup', 1.0, 1.0)"
        )
        conn.execute(
            "INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, "
            "error_script_json, created_at, updated_at) VALUES ('P-1', 'p1', 'L1', 'm1', '{}', '{}', '{}', 1.0, 1.0)"
        )
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('t1', 'Main', 0, 1.0, 1.0)")
        conn.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('t2', 'Sub', 1, 1.0, 1.0)")
        conn.execute(
            "INSERT INTO template_items (template_id, position, item_type, leg_id) VALUES ('t1', 0, 'leg', 'P-1')"
        )
        conn.execute(
            "INSERT INTO template_items (template_id, position, item_type, config_json) "
            "VALUES ('t1', 1, 'hook', '{\"hook_type\":\"override_ua\",\"ua_mode\":\"override\"}')"
        )
        conn.execute(
            "INSERT INTO template_items (template_id, position, item_type, sub_template_id) "
            "VALUES ('t1', 2, 'template', 't2')"
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO template_items (template_id, position, item_type) VALUES ('t1', 3, 'bogus')"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM legs WHERE id = 'P-1'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM templates WHERE id = 't2'")
    finally:
        conn.close()
