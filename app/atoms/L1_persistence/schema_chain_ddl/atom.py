"""[ATOM] L1_persistence/schema_chain_ddl — Chain items DDL, turn_limit_scope migrations, and leg_credentials rebuild DDL
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: none -> Outputs: DDL tuples, migration specs, and rebuild SQL
"""
from __future__ import annotations

CHAIN_TABLES: tuple[str, ...] = ("template_items",)

CHAIN_INDEXES: tuple[str, ...] = (
    "idx_tpl_items_leg",
    "idx_tpl_items_sub",
)

CHAIN_DDL_STATEMENTS: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS template_items (
    template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    item_type TEXT NOT NULL CHECK (item_type IN ('leg', 'hook', 'template')),
    leg_id TEXT NULL REFERENCES legs(id) ON DELETE RESTRICT,
    sub_template_id TEXT NULL REFERENCES templates(id) ON DELETE RESTRICT,
    config_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (template_id, position))""",
    "CREATE INDEX IF NOT EXISTS idx_tpl_items_leg ON template_items(leg_id)",
    "CREATE INDEX IF NOT EXISTS idx_tpl_items_sub ON template_items(sub_template_id)",
)

_SCOPE_DEF = "TEXT NOT NULL DEFAULT 'turn' CHECK (turn_limit_scope IN ('turn', 'session'))"

TURN_LIMIT_SCOPE_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    ("providers", "turn_limit_scope", _SCOPE_DEF),
    ("legs", "turn_limit_scope", _SCOPE_DEF),
    ("leg_credentials", "turn_limit_scope", _SCOPE_DEF),
)

LEG_CREDENTIALS_TARGET_COLS: tuple[str, ...] = (
    "id",
    "leg_id",
    "cred_type",
    "label",
    "secret_ciphertext",
    "masked_value",
    "key_fingerprint",
    "key_generation",
    "oauth_email",
    "oauth_refresh_ciphertext",
    "oauth_expires_at",
    "status",
    "cooldown_until",
    "last_used_at",
    "total_requests",
    "last_error",
    "sort_order",
    "max_requests_per_turn",
    "allow_requests_per_turn",
    "turn_limit_scope",
    "created_at",
)

LEG_CREDENTIALS_REBUILD_SQL = """CREATE TABLE leg_credentials__new (
    id TEXT PRIMARY KEY, leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE CASCADE,
    cred_type TEXT NOT NULL CHECK (cred_type IN ('api_key', 'oauth')), label TEXT NOT NULL,
    secret_ciphertext TEXT NOT NULL, masked_value TEXT NOT NULL, key_fingerprint TEXT NOT NULL,
    key_generation INTEGER NOT NULL DEFAULT 1, oauth_email TEXT NOT NULL DEFAULT '',
    oauth_refresh_ciphertext TEXT NOT NULL DEFAULT '', oauth_expires_at REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cooldown', 'dead', 'reauth_required', 'disabled')),
    cooldown_until REAL NOT NULL DEFAULT 0, last_used_at REAL, total_requests INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '', sort_order INTEGER NOT NULL DEFAULT 0,
    max_requests_per_turn INTEGER, allow_requests_per_turn INTEGER,
    turn_limit_scope TEXT NOT NULL DEFAULT 'turn' CHECK (turn_limit_scope IN ('turn', 'session')),
    created_at REAL NOT NULL)"""
