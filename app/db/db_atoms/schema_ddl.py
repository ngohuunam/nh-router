"""[ATOM] db/db_atoms/schema_ddl — DDL khởi tạo 13+3 bảng SQLite hợp nhất & seed mặc định.
CLI: internal (via storage init) | Tool: none | Spec: BACKEND-PLAN.md §4
Tx: participant | Inputs: (conn: sqlite3.Connection) -> Outputs: None"""
from __future__ import annotations

import json
import sqlite3
import time

from app.db.db_atoms.crypto_aead import encrypt_secret, hash_token, mask_client_token

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS providers (
        id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, prefix TEXT NOT NULL,
        base_url TEXT NOT NULL,
        protocol TEXT NOT NULL CHECK (protocol IN ('openai', 'anthropic', 'gemini', 'other')),
        auth_mode TEXT NOT NULL CHECK (auth_mode IN ('api_key', 'oauth', 'both')),
        billing_mode TEXT NOT NULL CHECK (billing_mode IN ('topup', 'subscription')),
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused')),
        balance_api_path TEXT NOT NULL DEFAULT '', poll_interval_sec INTEGER NOT NULL DEFAULT 300,
        topup_url TEXT NOT NULL DEFAULT '', last_balance_vnd REAL,
        last_balance_raw TEXT NOT NULL DEFAULT '', last_balance_at REAL,
        plan_name TEXT NOT NULL DEFAULT '',
        quota_unit TEXT NOT NULL DEFAULT 'tokens' CHECK (quota_unit IN ('requests', 'tokens')),
        quota_limit REAL NOT NULL DEFAULT 0, quota_used_api REAL,
        quota_source_note TEXT NOT NULL DEFAULT '', quota_used_at REAL,
        reset_day INTEGER NOT NULL DEFAULT 1, manage_url TEXT NOT NULL DEFAULT '',
        quota_exhausted_until REAL NOT NULL DEFAULT 0, last_ping_ms REAL,
        last_ping_status TEXT NOT NULL DEFAULT '', last_ping_at REAL,
        extra_json TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL, updated_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS legs (
        id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
        name TEXT NOT NULL, model_id TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
        entity_revision INTEGER NOT NULL DEFAULT 1, key_generation INTEGER NOT NULL DEFAULT 1,
        catalog_capabilities_json TEXT NOT NULL, capabilities_json TEXT NOT NULL,
        max_context INTEGER NOT NULL DEFAULT 128000, allow_context_up_to INTEGER NOT NULL DEFAULT 128000,
        max_output INTEGER NOT NULL DEFAULT 8192, allow_output_up_to INTEGER NOT NULL DEFAULT 8192,
        time_windows_json TEXT NOT NULL DEFAULT '[]',
        error_script_preset TEXT NOT NULL DEFAULT 'standard'
            CHECK (error_script_preset IN ('standard', 'persistent', 'fail_fast', 'custom')),
        error_script_json TEXT NOT NULL, pricing_json TEXT NOT NULL DEFAULT '{}',
        created_at REAL NOT NULL, updated_at REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_legs_provider ON legs(provider_id)",
    """CREATE TABLE IF NOT EXISTS leg_credentials (
        id TEXT PRIMARY KEY, leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE CASCADE,
        cred_type TEXT NOT NULL CHECK (cred_type IN ('api_key', 'oauth')),
        label TEXT NOT NULL, secret_ciphertext TEXT NOT NULL, masked_value TEXT NOT NULL,
        key_fingerprint TEXT NOT NULL, key_generation INTEGER NOT NULL DEFAULT 1,
        oauth_email TEXT NOT NULL DEFAULT '', oauth_refresh_ciphertext TEXT NOT NULL DEFAULT '',
        oauth_expires_at REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cooldown', 'dead', 'reauth_required')),
        cooldown_until REAL NOT NULL DEFAULT 0, last_used_at REAL,
        total_requests INTEGER NOT NULL DEFAULT 0, last_error TEXT NOT NULL DEFAULT '',
        sort_order INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_creds_leg ON leg_credentials(leg_id, sort_order)",
    "CREATE INDEX IF NOT EXISTS idx_creds_fp ON leg_credentials(key_fingerprint)",
    """CREATE TABLE IF NOT EXISTS key_reveal_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cred_id TEXT NOT NULL, leg_id TEXT NOT NULL,
        actor TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 1, revealed_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS wallet_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
        timestamp REAL NOT NULL, balance_vnd REAL NOT NULL, delta_vnd REAL NOT NULL DEFAULT 0.0,
        is_anomaly INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_wallet_prov_ts ON wallet_snapshots(provider_id, timestamp DESC)",
    """CREATE TABLE IF NOT EXISTS templates (
        id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL,
        sort_order INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS template_legs (
        template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
        leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE RESTRICT,
        position INTEGER NOT NULL, PRIMARY KEY (template_id, leg_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_tpl_legs_pos ON template_legs(template_id, position)",
    """CREATE TABLE IF NOT EXISTS clients (
        id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL,
        token_hash TEXT UNIQUE NOT NULL, token_ciphertext TEXT NOT NULL, token_masked TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1, is_internal INTEGER NOT NULL DEFAULT 0,
        created_at REAL NOT NULL, updated_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS client_assignments (
        client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
        request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
        template_id TEXT REFERENCES templates(id) ON DELETE RESTRICT,
        PRIMARY KEY (client_id, request_type)
    )""",
    """CREATE TABLE IF NOT EXISTS routing_state_meta (
        id INTEGER PRIMARY KEY CHECK (id = 1), current_version INTEGER NOT NULL DEFAULT 1,
        catalog_revision INTEGER NOT NULL DEFAULT 1, updated_at REAL NOT NULL,
        updated_by TEXT NOT NULL DEFAULT 'system', summary TEXT NOT NULL DEFAULT 'Khởi tạo mặc định'
    )""",
    """CREATE TABLE IF NOT EXISTS routing_drafts (
        draft_id TEXT PRIMARY KEY, base_version INTEGER NOT NULL,
        draft_revision INTEGER NOT NULL DEFAULT 1, owner_principal TEXT NOT NULL,
        state_json TEXT NOT NULL, ops_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'committed', 'discarded', 'invalidated')),
        created_by TEXT NOT NULL DEFAULT 'user', created_at REAL NOT NULL, updated_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS routing_versions (
        version INTEGER PRIMARY KEY, snapshot_json TEXT NOT NULL, diff_summary TEXT NOT NULL,
        diff_lines_json TEXT NOT NULL DEFAULT '[]', committed_by TEXT NOT NULL, committed_at REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        session_id TEXT PRIMARY KEY, prefix_hash TEXT NOT NULL DEFAULT '',
        last_prompt_tokens INTEGER NOT NULL DEFAULT 0, last_output_tokens INTEGER NOT NULL DEFAULT 0,
        is_stale INTEGER NOT NULL DEFAULT 0, consecutive_errors INTEGER NOT NULL DEFAULT 0,
        total_requests INTEGER NOT NULL DEFAULT 0, last_active_ts REAL NOT NULL,
        turn_counter INTEGER NOT NULL DEFAULT 0, last_user_prompt_hash TEXT NOT NULL DEFAULT '',
        last_turn_id TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS request_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE NOT NULL, timestamp REAL NOT NULL,
        session_id TEXT NOT NULL, turn_id TEXT NOT NULL,
        client_id TEXT NOT NULL DEFAULT '', client_label TEXT NOT NULL DEFAULT '',
        request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
        template_id TEXT NOT NULL DEFAULT '', template_name TEXT NOT NULL DEFAULT '',
        provider_id TEXT NOT NULL DEFAULT '', leg_id TEXT NOT NULL DEFAULT '',
        model_id TEXT NOT NULL DEFAULT '', protocol TEXT NOT NULL DEFAULT '',
        config_version INTEGER NOT NULL DEFAULT 1,
        path_summary TEXT NOT NULL DEFAULT '', path_full TEXT NOT NULL DEFAULT '',
        outcome_category TEXT NOT NULL CHECK (
            outcome_category IN ('success', 'recovered', 'final_error', 'client_4xx',
                                 'gate_blocked_all', 'client_disabled', 'unassigned_type')
        ),
        status_code INTEGER NOT NULL DEFAULT 200,
        final_error_class TEXT NOT NULL DEFAULT '', final_error_message TEXT NOT NULL DEFAULT '',
        input_tokens INTEGER NOT NULL DEFAULT 0, cached_tokens INTEGER NOT NULL DEFAULT 0,
        predicted_cached_tokens INTEGER NOT NULL DEFAULT -1,
        output_tokens INTEGER NOT NULL DEFAULT 0, total_tokens INTEGER NOT NULL DEFAULT 0,
        cost_vnd REAL NOT NULL DEFAULT 0.0, official_cost_vnd REAL NOT NULL DEFAULT 0.0,
        saved_vnd REAL NOT NULL DEFAULT 0.0, latency_ms REAL NOT NULL DEFAULT 0.0,
        key_fingerprint TEXT NOT NULL DEFAULT '', key_masked TEXT NOT NULL DEFAULT '',
        is_off_peak INTEGER NOT NULL DEFAULT 0, peak_multiplier REAL NOT NULL DEFAULT 1.0,
        verification_status TEXT NOT NULL DEFAULT 'unverified'
            CHECK (verification_status IN ('matched', 'mismatch', 'unverified')),
        verification_note TEXT NOT NULL DEFAULT '', provider_request_id TEXT NOT NULL DEFAULT '',
        client_request_id TEXT NOT NULL DEFAULT '', prefix_hash TEXT NOT NULL DEFAULT '',
        since_prev_request_s REAL NOT NULL DEFAULT -1.0,
        user_prompt TEXT NOT NULL DEFAULT '', route_reason TEXT NOT NULL DEFAULT ''
    )""",
    "CREATE INDEX IF NOT EXISTS idx_logs_ts ON request_logs(timestamp DESC)",
    "CREATE INDEX IF NOT EXISTS idx_logs_turn ON request_logs(session_id, turn_id, timestamp DESC)",
    "CREATE INDEX IF NOT EXISTS idx_logs_client_ts ON request_logs(client_id, timestamp DESC)",
    "CREATE INDEX IF NOT EXISTS idx_logs_leg_ts ON request_logs(leg_id, timestamp DESC)",
    "CREATE INDEX IF NOT EXISTS idx_logs_outcome_ts ON request_logs(outcome_category, timestamp DESC)",
    "CREATE INDEX IF NOT EXISTS idx_logs_vstatus ON request_logs(verification_status)",
    """CREATE TABLE IF NOT EXISTS request_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_log_id INTEGER NOT NULL REFERENCES request_logs(id) ON DELETE CASCADE,
        attempt_no INTEGER NOT NULL, leg_id TEXT NOT NULL,
        provider_id TEXT NOT NULL DEFAULT '', model_id TEXT NOT NULL DEFAULT '',
        key_fingerprint TEXT NOT NULL DEFAULT '', key_masked TEXT NOT NULL DEFAULT '',
        attempt_kind TEXT NOT NULL CHECK (attempt_kind IN ('gate_blocked', 'upstream_call')),
        gate_reason TEXT NOT NULL DEFAULT '', status_code INTEGER NOT NULL DEFAULT 0,
        error_class TEXT NOT NULL DEFAULT '', error_message TEXT NOT NULL DEFAULT '',
        script_action TEXT NOT NULL DEFAULT '',
        input_tokens INTEGER NOT NULL DEFAULT 0, cached_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        cost_vnd REAL NOT NULL DEFAULT 0.0, official_cost_vnd REAL NOT NULL DEFAULT 0.0,
        saved_vnd REAL NOT NULL DEFAULT 0.0, applied_pricing_json TEXT NOT NULL DEFAULT '{}',
        provider_request_id TEXT NOT NULL DEFAULT '',
        billing_certainty TEXT NOT NULL DEFAULT 'exact'
            CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled')),
        latency_ms REAL NOT NULL DEFAULT 0.0, timestamp REAL NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_attempts_log ON request_attempts(request_log_id, attempt_no)",
    """CREATE TABLE IF NOT EXISTS log_tags (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        target_type TEXT NOT NULL CHECK (target_type IN ('request', 'turn')),
        target_id TEXT NOT NULL, tag TEXT NOT NULL,
        color_index INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL,
        UNIQUE(target_type, target_id, tag)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_tags_target ON log_tags(target_type, target_id)",
    "CREATE INDEX IF NOT EXISTS idx_tags_tag ON log_tags(tag)",
]


def apply_schema_ddl(conn: sqlite3.Connection) -> None:
    """Thực thi DDL 13+3 bảng và index."""
    for stmt in SCHEMA_STATEMENTS:
        conn.execute(stmt)


def seed_default_state(conn: sqlite3.Connection) -> None:
    """Khởi tạo metadata v1, template 'Chuẩn' và client nội bộ 'Assistant' nếu chưa có."""
    now = time.time()
    row = conn.execute("SELECT current_version FROM routing_state_meta WHERE id = 1").fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO routing_state_meta(id, current_version, catalog_revision, updated_at, updated_by, summary) "
            "VALUES (1, 1, 1, ?, 'system', 'Khởi tạo mặc định')",
            (now,),
        )
        conn.execute(
            "INSERT OR IGNORE INTO templates(id, name, sort_order, created_at, updated_at) "
            "VALUES ('tpl-chuan', 'Chuẩn', 0, ?, ?)",
            (now, now),
        )
        raw_token = "sk-client-assistant-internal"
        conn.execute(
            "INSERT OR IGNORE INTO clients(id, name, token_hash, token_ciphertext, token_masked, "
            "enabled, is_internal, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)",
            ("cli-assistant", "Assistant", hash_token(raw_token), encrypt_secret(raw_token),
             mask_client_token(raw_token), now, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO client_assignments(client_id, request_type, template_id) "
            "VALUES ('cli-assistant', 'TEXT_TOOL', 'tpl-chuan')"
        )
        snap = json.dumps({"templates": [{"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": []}],
                           "client_assignments": {"cli-assistant": {"TEXT_TOOL": "tpl-chuan"}}}, ensure_ascii=False)
        conn.execute(
            "INSERT OR IGNORE INTO routing_versions(version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at) "
            "VALUES (1, ?, 'Khởi tạo mặc định', '[]', 'system', ?)",
            (snap, now),
        )
