"""[ATOM] L1_persistence/schema_ddl — SQLite schema application, migrations, seeds, and init orchestrator
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, DbPath | None -> Outputs: SchemaInitResult
"""
from __future__ import annotations

import re
import secrets
import sqlite3
import time
from dataclasses import dataclass

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, hash_token, mask_secret
from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L1_persistence.schema_chain_ddl import (
    CHAIN_DDL_STATEMENTS,
    LEG_CREDENTIALS_REBUILD_SQL,
    LEG_CREDENTIALS_TARGET_COLS,
)
from app.atoms.L1_persistence.schema_logging_ddl import (
    LOGGING_MIGRATION_VERSION,
    LOGGING_POST_MIGRATION_INDEXES,
    TURN_COALESCE_MIGRATION_VERSION,
    coalesce_historical_turn_ids,
)
from app.atoms.L1_persistence.schema_statements import (
    _BASELINE_SNAPSHOT_JSON,
    _GREENFIELD_COLUMN_MIGRATIONS,
    ASSISTANT_CLIENT_ID,
    ASSISTANT_CLIENT_NAME,
    DDL_STATEMENTS,
    EXPECTED_TABLES,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, resolve_db_path, transaction


@dataclass(frozen=True, slots=True)
class SchemaInitResult:
    db_path: str | None
    tables_count: int
    applied_migrations: tuple[str, ...]
    seeded_meta: bool
    seeded_baseline_version: bool
    seeded_assistant: bool


def apply_schema(conn: sqlite3.Connection) -> int:
    """Create all tables and non-migrated indexes on an active connection without committing."""
    for stmt in DDL_STATEMENTS:
        conn.execute(stmt)
    return len(EXPECTED_TABLES)


def _rebuild_leg_credentials_for_disabled(conn: sqlite3.Connection, applied: list[str]) -> None:
    sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='leg_credentials'").fetchone()
    if sql_row is None or not sql_row[0]:
        return
    cred_cols = [str(row[1]) for row in conn.execute("PRAGMA table_info(leg_credentials)").fetchall()]
    if "status" not in cred_cols or "'disabled'" in str(sql_row[0]).lower():
        return
    copy_cols = [c for c in LEG_CREDENTIALS_TARGET_COLS if c in cred_cols]
    cols_csv = ", ".join(copy_cols)
    conn.execute("DROP TABLE IF EXISTS leg_credentials__new")
    conn.execute(LEG_CREDENTIALS_REBUILD_SQL)
    conn.execute(f"INSERT INTO leg_credentials__new ({cols_csv}) SELECT {cols_csv} FROM leg_credentials")
    conn.execute("DROP TABLE leg_credentials")
    conn.execute("ALTER TABLE leg_credentials__new RENAME TO leg_credentials")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_creds_leg ON leg_credentials(leg_id, sort_order)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_creds_fp ON leg_credentials(key_fingerprint)")
    applied.append("leg_credentials.status_disabled_check")


def _migrate_template_items(conn: sqlite3.Connection, applied: list[str]) -> None:
    has_tpl = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='templates'").fetchone() is not None
    has_tlegs = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='template_legs'").fetchone() is not None
    if not (has_tpl and has_tlegs):
        return
    had_items = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='template_items'").fetchone() is not None
    for stmt in CHAIN_DDL_STATEMENTS:
        conn.execute(stmt)
    if not had_items:
        applied.append("template_items")
    cur = conn.execute(
        "INSERT OR IGNORE INTO template_items (template_id, position, item_type, leg_id, sub_template_id, config_json) "
        "SELECT tl.template_id, ROW_NUMBER() OVER (PARTITION BY tl.template_id ORDER BY tl.position ASC, tl.rowid ASC) - 1, "
        "'leg', tl.leg_id, NULL, '{}' FROM template_legs tl "
        "WHERE NOT EXISTS (SELECT 1 FROM template_items ti WHERE ti.template_id = tl.template_id)"
    )
    if int(cur.rowcount or 0) > 0:
        applied.append("template_items.backfill")


def migrate_schema(conn: sqlite3.Connection) -> tuple[str, ...]:
    """Idempotently add missing columns, rebuild cred CHECK, backfill template_items, and record migrations."""
    applied: list[str] = []
    cols_cache: dict[str, set[str]] = {}
    for table, col, definition in _GREENFIELD_COLUMN_MIGRATIONS:
        cols = cols_cache.get(table)
        if cols is None:
            cols = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            cols_cache[table] = cols
        if cols and col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")
            cols.add(col)
            applied.append(f"{table}.{col}")
    # ALTER TABLE cannot add a random DEFAULT to populated tables. Mirror the fresh-schema default on legacy inserts.
    for col in ("continuity_revision", "route_policy_identity"):
        if col not in cols_cache.get("clients", set()):
            continue
        conn.execute(f"UPDATE clients SET {col} = lower(hex(randomblob(16))) WHERE {col} = ''")
        conn.execute(
            f"CREATE TRIGGER IF NOT EXISTS clients_seed_{col} AFTER INSERT ON clients "
            f"WHEN NEW.{col} = '' BEGIN UPDATE clients SET {col} = lower(hex(randomblob(16))) WHERE id = NEW.id; END"
        )
    if "route_policy_identity" in cols_cache.get("clients", set()):
        conn.execute(
            "CREATE TRIGGER IF NOT EXISTS clients_keep_route_policy_identity BEFORE UPDATE OF route_policy_identity ON clients "
            "WHEN OLD.route_policy_identity <> '' AND NEW.route_policy_identity IS NOT OLD.route_policy_identity "
            "BEGIN SELECT RAISE(ABORT, 'route_policy_identity is immutable'); END"
        )
    _rebuild_leg_credentials_for_disabled(conn, applied)
    _migrate_template_items(conn, applied)
    req_cols = cols_cache.get("request_logs", set())
    for _, idx_sql in LOGGING_POST_MIGRATION_INDEXES:
        m = re.search(r"\bON\s+(\w+)\s*\(([^)]+)\)", idx_sql)
        if not m:
            continue
        tbl = m.group(1)
        need = {part.strip().split()[0] for part in m.group(2).split(",") if part.strip()}
        t_cols = cols_cache.get(tbl)
        if t_cols is None:
            t_cols = {str(row[1]) for row in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
            cols_cache[tbl] = t_cols
        if need <= t_cols:
            conn.execute(idx_sql)
    has_mig_tbl = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    ).fetchone()
    if has_mig_tbl:
        already = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (LOGGING_MIGRATION_VERSION,),
        ).fetchone()
        if already is None:
            if "user_prompt" in req_cols:
                conn.execute("UPDATE request_logs SET user_prompt = '' WHERE user_prompt != ''")
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (LOGGING_MIGRATION_VERSION, "logging_v040_schema", utc_iso_ms()),
            )
        coalesced_already = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?",
            (TURN_COALESCE_MIGRATION_VERSION,),
        ).fetchone()
        if coalesced_already is None:
            if {"turn_id", "src_proto"} <= req_cols and coalesce_historical_turn_ids(conn) > 0:
                applied.append("request_logs.turn_id_coalesce")
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (TURN_COALESCE_MIGRATION_VERSION, "turn_loop_coalesce_v0512", utc_iso_ms()),
            )
    return tuple(applied)


def seed_defaults(conn: sqlite3.Connection, *, now: float | None = None) -> tuple[bool, bool, bool]:
    """Idempotently seed routing_state_meta(id=1), routing_versions(1), and Assistant client."""
    ts = float(now if now is not None else time.time())
    cur_meta = conn.execute(
        "INSERT OR IGNORE INTO routing_state_meta "
        "(id, current_version, catalog_revision, updated_at, updated_by, summary) "
        "VALUES (1, 1, 1, ?, 'system', 'Khởi tạo mặc định')",
        (ts,),
    )
    cur_ver = conn.execute(
        "INSERT OR IGNORE INTO routing_versions "
        "(version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at) "
        "VALUES (1, ?, 'Khởi tạo mặc định', '[]', 'system', ?)",
        (_BASELINE_SNAPSHOT_JSON, ts),
    )
    seeded_assistant = False
    existing = conn.execute(
        "SELECT 1 FROM clients WHERE id = ? OR is_internal = 1 LIMIT 1",
        (ASSISTANT_CLIENT_ID,),
    ).fetchone()
    if existing is None:
        raw_token = f"sk-client-int-{secrets.token_urlsafe(18)}"
        conn.execute(
            "INSERT INTO clients "
            "(id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)",
            (
                ASSISTANT_CLIENT_ID,
                ASSISTANT_CLIENT_NAME,
                hash_token(raw_token),
                encrypt_secret(raw_token),
                mask_secret(raw_token),
                ts,
                ts,
            ),
        )
        seeded_assistant = True
    conn.execute("INSERT OR IGNORE INTO antigravity_settings (id, updated_at) VALUES (1, ?)", (ts,))
    return cur_meta.rowcount > 0, cur_ver.rowcount > 0, seeded_assistant


def init_database(db_path: DbPath | None = None) -> SchemaInitResult:
    """Initialize SQLite schema, run idempotent migrations, and seed defaults in one transaction."""
    resolved = resolve_db_path(db_path)
    with transaction(db_path) as conn:
        tables_count = apply_schema(conn)
        migrations = migrate_schema(conn)
        seeded_meta, seeded_ver, seeded_assistant = seed_defaults(conn)
    return SchemaInitResult(
        db_path=str(resolved),
        tables_count=tables_count,
        applied_migrations=migrations,
        seeded_meta=seeded_meta,
        seeded_baseline_version=seeded_ver,
        seeded_assistant=seeded_assistant,
    )
