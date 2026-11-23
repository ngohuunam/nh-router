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
    assert len(EXPECTED_TABLES) == 16
    assert len(EXPECTED_INDEXES) == 14
    assert len(DDL_STATEMENTS) == 30
    assert ASSISTANT_CLIENT_ID == "cli-assistant"
    assert ASSISTANT_CLIENT_NAME == "Assistant"
    assert '"templates":[]' in _BASELINE_SNAPSHOT_JSON


def test_greenfield_migrations_and_ddl_clauses_present() -> None:
    joined = "\n".join(DDL_STATEMENTS)
    assert "gemini_v1beta" in joined
    assert "protocol_capabilities_json" in joined
    assert "cache_write_tokens" in joined
    assert "reasoning_tokens" in joined
    assert len(_GREENFIELD_COLUMN_MIGRATIONS) == 6
