"""[ATOM] L1_persistence/schema_logging_ddl — Logging v0.4.0 SQLite DDL tables, indexes, and column migrations
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: none -> Outputs: logging DDL tuples and migration metadata
"""
from __future__ import annotations

LOGGING_MIGRATION_VERSION = "0001_logging_v040"

LOGGING_TABLES: tuple[str, ...] = (
    "schema_migrations",
    "diagnostic_events",
    "system_events",
)

LOGGING_INDEXES: tuple[str, ...] = (
    "idx_diag_ts",
    "idx_diag_req",
    "idx_diag_trace",
    "idx_diag_sev_code",
    "idx_diag_log_fk",
    "idx_diag_attempt_fk",
    "idx_sys_ts",
    "idx_sys_sev_code",
)

LOGGING_DDL_STATEMENTS: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS diagnostic_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('DEBUG', 'INFO', 'WARNING', 'ERROR')),
    category TEXT NOT NULL,
    event_code TEXT NOT NULL,
    source TEXT NOT NULL,
    request_id TEXT,
    trace_id TEXT,
    attempt_no INTEGER,
    attempt_uid TEXT,
    request_log_id INTEGER REFERENCES request_logs(id) ON DELETE CASCADE,
    request_attempt_id INTEGER REFERENCES request_attempts(id) ON DELETE CASCADE,
    session_id TEXT,
    turn_id TEXT,
    client_id TEXT,
    leg_id TEXT,
    provider_id TEXT,
    field TEXT,
    spec_ref TEXT,
    message_redacted TEXT NOT NULL DEFAULT '',
    wire_shape_json TEXT,
    context_json TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_diag_ts ON diagnostic_events(ts_utc DESC)",
    "CREATE INDEX IF NOT EXISTS idx_diag_req ON diagnostic_events(request_id, attempt_no, id)",
    "CREATE INDEX IF NOT EXISTS idx_diag_trace ON diagnostic_events(trace_id, id)",
    "CREATE INDEX IF NOT EXISTS idx_diag_sev_code ON diagnostic_events(severity, event_code, ts_utc DESC)",
    "CREATE INDEX IF NOT EXISTS idx_diag_log_fk ON diagnostic_events(request_log_id)",
    "CREATE INDEX IF NOT EXISTS idx_diag_attempt_fk ON diagnostic_events(request_attempt_id)",
    """CREATE TABLE IF NOT EXISTS system_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('DEBUG', 'INFO', 'WARNING', 'ERROR')),
    category TEXT NOT NULL,
    event_code TEXT NOT NULL,
    component TEXT NOT NULL,
    message_redacted TEXT NOT NULL DEFAULT '',
    details_json TEXT)""",
    "CREATE INDEX IF NOT EXISTS idx_sys_ts ON system_events(ts_utc DESC)",
    "CREATE INDEX IF NOT EXISTS idx_sys_sev_code ON system_events(severity, event_code, ts_utc DESC)",
)

LOGGING_POST_MIGRATION_INDEXES: tuple[tuple[str, str], ...] = (
    ("idx_logs_trace", "CREATE INDEX IF NOT EXISTS idx_logs_trace ON request_logs(trace_id)"),
    (
        "idx_logs_drift_ts",
        "CREATE INDEX IF NOT EXISTS idx_logs_drift_ts ON request_logs(drift_count, timestamp DESC) WHERE drift_count > 0",
    ),
    (
        "idx_logs_warn_ts",
        "CREATE INDEX IF NOT EXISTS idx_logs_warn_ts ON request_logs(warning_count, timestamp DESC) WHERE warning_count > 0",
    ),
    (
        "idx_attempts_leg_log",
        "CREATE INDEX IF NOT EXISTS idx_attempts_leg_log ON request_attempts(leg_id, request_log_id)",
    ),
    (
        "idx_diag_code_ts",
        "CREATE INDEX IF NOT EXISTS idx_diag_code_ts ON diagnostic_events(event_code, ts_utc DESC)",
    ),
    (
        "idx_tags_type_tag",
        "CREATE INDEX IF NOT EXISTS idx_tags_type_tag ON log_tags(target_type, tag, target_id)",
    ),
)

LOGGING_COLUMN_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    ("request_logs", "trace_id", "TEXT NOT NULL DEFAULT ''"),
    ("request_logs", "session_source", "TEXT NOT NULL DEFAULT ''"),
    ("request_logs", "turn_source", "TEXT NOT NULL DEFAULT ''"),
    (
        "request_logs",
        "billing_certainty",
        "TEXT NOT NULL DEFAULT 'exact' CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled'))",
    ),
    ("request_logs", "warning_count", "INTEGER NOT NULL DEFAULT 0"),
    ("request_logs", "drift_count", "INTEGER NOT NULL DEFAULT 0"),
    ("request_attempts", "attempt_uid", "TEXT NOT NULL DEFAULT ''"),
    ("request_attempts", "dst_proto", "TEXT NOT NULL DEFAULT ''"),
    ("request_attempts", "error_code", "TEXT NOT NULL DEFAULT ''"),
    ("request_attempts", "error_wire_shape_json", "TEXT NOT NULL DEFAULT ''"),
    ("request_attempts", "warnings_count", "INTEGER NOT NULL DEFAULT 0"),
    ("request_attempts", "cap_reached", "INTEGER NOT NULL DEFAULT 0"),
    ("request_attempts", "matched_window_id", "TEXT NOT NULL DEFAULT ''"),
    ("request_attempts", "recovered", "INTEGER NOT NULL DEFAULT 0"),
)
