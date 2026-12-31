"""Unit tests for L1_persistence/schema_statements."""
from __future__ import annotations

from app.atoms.L1_persistence.schema_statements import (
    _BASELINE_SNAPSHOT_JSON,
    _GREENFIELD_COLUMN_MIGRATIONS,
    ASSISTANT_CLIENT_ID,
    ASSISTANT_CLIENT_NAME,
    DDL_STATEMENTS,
    EXPECTED_INDEXES,
    EXPECTED_TABLES,
)


def test_expected_tables_indexes_and_ddl_count() -> None:
    assert len(EXPECTED_TABLES) == 21
    assert len(EXPECTED_INDEXES) == 30
    assert len(DDL_STATEMENTS) == 45
    assert ASSISTANT_CLIENT_ID == "cli-assistant"
    assert ASSISTANT_CLIENT_NAME == "Assistant"
    assert '"templates":[]' in _BASELINE_SNAPSHOT_JSON


def test_greenfield_migrations_and_ddl_clauses_present() -> None:
    joined = "\n".join(DDL_STATEMENTS)
    assert "gemini_v1beta" in joined
    assert "protocol_capabilities_json" in joined
    assert "cache_write_tokens" in joined
    assert "reasoning_tokens" in joined
    assert "diagnostic_events" in joined
    assert "system_events" in joined
    assert "schema_migrations" in joined
    assert "src_proto" in joined
    assert "turn_limit_error_patterns_json" in joined
    assert "template_items" in joined
    assert "turn_limit_scope" in joined
    assert "prior_session_turns" in joined
    assert "antigravity_settings" in joined
    assert "antigravity_config_json" in joined
    assert "oauth_meta_json" in joined
    assert "'disabled'" in joined
    assert "continuity_override_json" in joined
    assert "continuity_revision" in joined
    assert "route_policies_json" in joined
    assert "route_policy_identity" in joined
    assert "unused_capabilities_json" in joined
    assert len(_GREENFIELD_COLUMN_MIGRATIONS) == 40
