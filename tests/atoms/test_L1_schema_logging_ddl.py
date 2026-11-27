"""Unit tests for L1_persistence/schema_logging_ddl."""
from __future__ import annotations

from app.atoms.L1_persistence.schema_logging_ddl import (
    LOGGING_COLUMN_MIGRATIONS,
    LOGGING_DDL_STATEMENTS,
    LOGGING_INDEXES,
    LOGGING_MIGRATION_VERSION,
    LOGGING_POST_MIGRATION_INDEXES,
    LOGGING_TABLES,
)


def test_logging_ddl_constants_and_post_migration_index_separation() -> None:
    assert LOGGING_MIGRATION_VERSION == "0001_logging_v040"
    assert LOGGING_TABLES == ("schema_migrations", "diagnostic_events", "system_events")
    assert len(LOGGING_INDEXES) == 8
    assert "idx_diag_attempt_fk" in LOGGING_INDEXES
    assert len(LOGGING_DDL_STATEMENTS) == 11
    assert len(LOGGING_POST_MIGRATION_INDEXES) == 6
    post_names = {name for name, _ in LOGGING_POST_MIGRATION_INDEXES}
    assert post_names == {
        "idx_logs_trace",
        "idx_logs_drift_ts",
        "idx_logs_warn_ts",
        "idx_attempts_leg_log",
        "idx_diag_code_ts",
        "idx_tags_type_tag",
    }
    assert "idx_logs_trace" not in "\n".join(LOGGING_DDL_STATEMENTS)
    assert len(LOGGING_COLUMN_MIGRATIONS) == 14
