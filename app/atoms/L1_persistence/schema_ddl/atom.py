"""[ATOM] L1_persistence/schema_ddl — SQLite schema application, migrations, seeds, and init orchestrator
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, DbPath | None -> Outputs: SchemaInitResult
"""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, hash_token, mask_secret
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
    """Create all 16 tables and 14 indexes on an active connection without committing."""
    for stmt in DDL_STATEMENTS:
        conn.execute(stmt)
    return len(EXPECTED_TABLES)


def migrate_schema(conn: sqlite3.Connection) -> tuple[str, ...]:
    """Idempotently add missing Greenfield columns onto existing tables."""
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
