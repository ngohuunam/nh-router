"""[ATOM] L1_persistence/schema_logging_ddl — Logging v0.4.0 SQLite DDL tables, indexes, and column migrations
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: none -> Outputs: logging DDL tuples and migration metadata
"""
from __future__ import annotations

import json
import sqlite3

LOGGING_MIGRATION_VERSION = "0001_logging_v040"
TURN_COALESCE_MIGRATION_VERSION = "0002_turn_loop_coalesce_v0512"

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


def coalesce_historical_turn_ids(conn: sqlite3.Connection) -> int:
    """Coalesce historical openai_responses tool-loop turn_ids using persisted NH_WIRE_TRACE item counts."""
    has_req = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='request_logs'").fetchone()
    has_diag = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='diagnostic_events'").fetchone()
    if not (has_req and has_diag):
        return 0
    rows = conn.execute(
        "SELECT r.id, r.session_id, r.turn_id, d.wire_shape_json "
        "FROM request_logs r "
        "JOIN diagnostic_events d ON (d.request_log_id = r.id OR d.request_id = r.request_id) "
        "AND d.event_code = 'NH_WIRE_TRACE' "
        "WHERE r.src_proto = 'openai_responses' AND r.turn_source = 'payload:user_turn' "
        "ORDER BY r.session_id ASC, r.timestamp ASC, r.id ASC"
    ).fetchall()
    seen_ids: set[int] = set()
    updates: list[tuple[str, int]] = []
    tag_updates: list[tuple[str, str]] = []
    cur_sid = ""
    active_tid = ""
    prev_fco = -1
    prev_msg = 0
    for r_id_raw, sid_raw, tid_raw, ws_raw in rows:
        r_id = int(r_id_raw)
        if r_id in seen_ids:
            continue
        seen_ids.add(r_id)
        sid, tid = str(sid_raw or ""), str(tid_raw or "")
        if sid != cur_sid:
            cur_sid, active_tid, prev_fco, prev_msg = sid, "", -1, 0
        try:
            ws = json.loads(ws_raw) if isinstance(ws_raw, str) else {}
            itypes = ws.get("stages", {}).get("client_req", {}).get("item_types") or {}
        except (TypeError, ValueError, AttributeError):
            itypes = {}
        fco = int(itypes.get("function_call_output") or 0)
        msg = int(itypes.get("message") or 0)
        if fco == 0 and msg <= 2 and prev_msg >= 4:
            continue
        if active_tid and fco > prev_fco >= 0:
            if tid != active_tid:
                updates.append((active_tid, r_id))
                tag_updates.append((f"{sid}::{active_tid}", f"{sid}::{tid}"))
        else:
            active_tid = tid
        prev_fco, prev_msg = fco, msg
    if updates:
        conn.executemany("UPDATE request_logs SET turn_id = ? WHERE id = ?", updates)
        has_tags = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='log_tags'").fetchone()
        if has_tags and tag_updates:
            conn.executemany(
                "UPDATE OR IGNORE log_tags SET target_id = ? WHERE target_type = 'turn' AND target_id = ?",
                tag_updates,
            )
    return len(updates)
