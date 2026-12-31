"""[ATOM] L1_persistence/schema_statements — SQLite DDL statements, indexes, and column migrations
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: none -> Outputs: DDL tuples and migration specs
"""
from __future__ import annotations

import json

from app.atoms.L1_persistence.schema_chain_ddl import (
    ANTIGRAVITY_COLUMN_MIGRATIONS,
    ANTIGRAVITY_DDL_STATEMENTS,
    ANTIGRAVITY_TABLES,
    CHAIN_DDL_STATEMENTS,
    CHAIN_INDEXES,
    CHAIN_TABLES,
    TURN_LIMIT_SCOPE_MIGRATIONS,
)
from app.atoms.L1_persistence.schema_logging_ddl import (
    LOGGING_COLUMN_MIGRATIONS,
    LOGGING_DDL_STATEMENTS,
    LOGGING_INDEXES,
    LOGGING_POST_MIGRATION_INDEXES,
    LOGGING_TABLES,
)

ASSISTANT_CLIENT_ID = "cli-assistant"
ASSISTANT_CLIENT_NAME = "Assistant"
_BASELINE_SNAPSHOT_JSON = json.dumps(
    {"templates": [], "leg_overrides": {}, "client_assignments": {}},
    separators=(",", ":"),
)

EXPECTED_TABLES: tuple[str, ...] = (
    "providers", "legs", "leg_credentials", "key_reveal_logs", "wallet_snapshots",
    "templates", "template_legs", *CHAIN_TABLES, "clients", "client_assignments",
    "routing_state_meta", "routing_drafts", "routing_versions",
    "sessions", "request_logs", "request_attempts", "log_tags", *LOGGING_TABLES,
    *ANTIGRAVITY_TABLES,
)
EXPECTED_INDEXES: tuple[str, ...] = (
    "idx_legs_provider", "idx_creds_leg", "idx_creds_fp", "idx_wallet_prov_ts", "idx_tpl_legs_pos",
    *CHAIN_INDEXES,
    "idx_logs_ts", "idx_logs_turn", "idx_logs_client_ts", "idx_logs_leg_ts",
    "idx_logs_outcome_ts", "idx_logs_vstatus", "idx_attempts_log", "idx_tags_target", "idx_tags_tag",
    *LOGGING_INDEXES,
    *(idx_name for idx_name, _ in LOGGING_POST_MIGRATION_INDEXES),
)

DDL_STATEMENTS: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, prefix TEXT NOT NULL, base_url TEXT NOT NULL,
    protocol TEXT NOT NULL CHECK (
        protocol IN ('openai', 'anthropic', 'openai_responses', 'gemini', 'gemini_v1beta', 'other')
    ),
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
    quota_exhausted_until REAL NOT NULL DEFAULT 0,
    last_ping_ms REAL, last_ping_status TEXT NOT NULL DEFAULT '', last_ping_at REAL,
    max_requests_per_turn INTEGER, allow_requests_per_turn INTEGER,
    turn_limit_scope TEXT NOT NULL DEFAULT 'turn' CHECK (turn_limit_scope IN ('turn', 'session')),
    turn_limit_error_patterns_json TEXT NOT NULL DEFAULT '[]',
    protocol_capabilities_json TEXT NOT NULL DEFAULT '{}', extra_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL, updated_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS legs (
    id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
    name TEXT NOT NULL, model_id TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
    entity_revision INTEGER NOT NULL DEFAULT 1, key_generation INTEGER NOT NULL DEFAULT 1,
    catalog_capabilities_json TEXT NOT NULL, capabilities_json TEXT NOT NULL,
    protocol_capabilities_json TEXT NOT NULL DEFAULT '{}',
    max_context INTEGER NOT NULL DEFAULT 128000, allow_context_up_to INTEGER NOT NULL DEFAULT 128000,
    max_output INTEGER NOT NULL DEFAULT 8192, allow_output_up_to INTEGER NOT NULL DEFAULT 8192,
    max_requests_per_turn INTEGER, allow_requests_per_turn INTEGER,
    turn_limit_scope TEXT NOT NULL DEFAULT 'turn' CHECK (turn_limit_scope IN ('turn', 'session')),
    time_windows_json TEXT NOT NULL DEFAULT '[]',
    error_script_preset TEXT NOT NULL DEFAULT 'standard'
        CHECK (error_script_preset IN ('standard', 'persistent', 'fail_fast', 'custom')),
    error_script_json TEXT NOT NULL, pricing_json TEXT NOT NULL DEFAULT '{}',
    antigravity_config_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL, updated_at REAL NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_legs_provider ON legs(provider_id)",
    """CREATE TABLE IF NOT EXISTS leg_credentials (
    id TEXT PRIMARY KEY, leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE CASCADE,
    cred_type TEXT NOT NULL CHECK (cred_type IN ('api_key', 'oauth')), label TEXT NOT NULL,
    secret_ciphertext TEXT NOT NULL, masked_value TEXT NOT NULL, key_fingerprint TEXT NOT NULL,
    key_generation INTEGER NOT NULL DEFAULT 1, oauth_email TEXT NOT NULL DEFAULT '',
    oauth_refresh_ciphertext TEXT NOT NULL DEFAULT '', oauth_expires_at REAL NOT NULL DEFAULT 0,
    oauth_meta_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cooldown', 'dead', 'reauth_required', 'disabled')),
    cooldown_until REAL NOT NULL DEFAULT 0, last_used_at REAL, total_requests INTEGER NOT NULL DEFAULT 0,
    last_error TEXT NOT NULL DEFAULT '', sort_order INTEGER NOT NULL DEFAULT 0,
    max_requests_per_turn INTEGER, allow_requests_per_turn INTEGER,
    turn_limit_scope TEXT NOT NULL DEFAULT 'turn' CHECK (turn_limit_scope IN ('turn', 'session')),
    created_at REAL NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_creds_leg ON leg_credentials(leg_id, sort_order)",
    "CREATE INDEX IF NOT EXISTS idx_creds_fp ON leg_credentials(key_fingerprint)",
    """CREATE TABLE IF NOT EXISTS key_reveal_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cred_id TEXT NOT NULL, leg_id TEXT NOT NULL,
    actor TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 1, revealed_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS wallet_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE CASCADE,
    timestamp REAL NOT NULL, balance_vnd REAL NOT NULL, delta_vnd REAL NOT NULL DEFAULT 0.0,
    is_anomaly INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX IF NOT EXISTS idx_wallet_prov_ts ON wallet_snapshots(provider_id, timestamp DESC)",
    """CREATE TABLE IF NOT EXISTS templates (
    id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0,
    stop_on_turn_limit INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS template_legs (
    template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
    leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE RESTRICT,
    position INTEGER NOT NULL, PRIMARY KEY (template_id, leg_id))""",
    "CREATE INDEX IF NOT EXISTS idx_tpl_legs_pos ON template_legs(template_id, position)",
    *CHAIN_DDL_STATEMENTS,
    """CREATE TABLE IF NOT EXISTS clients (
    id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, token_hash TEXT UNIQUE NOT NULL,
    token_ciphertext TEXT NOT NULL, token_masked TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
    is_internal INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    continuity_override_json TEXT, continuity_revision TEXT NOT NULL DEFAULT (lower(hex(randomblob(16)))),
    route_policy_identity TEXT NOT NULL DEFAULT (lower(hex(randomblob(16)))), unused_capabilities_json TEXT NOT NULL DEFAULT '[]')""",
    """CREATE TABLE IF NOT EXISTS client_assignments (
    client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
    template_id TEXT REFERENCES templates(id) ON DELETE RESTRICT, PRIMARY KEY (client_id, request_type))""",
    """CREATE TABLE IF NOT EXISTS routing_state_meta (
    id INTEGER PRIMARY KEY CHECK (id = 1), current_version INTEGER NOT NULL DEFAULT 1,
    catalog_revision INTEGER NOT NULL DEFAULT 1, updated_at REAL NOT NULL,
    updated_by TEXT NOT NULL DEFAULT 'system', summary TEXT NOT NULL DEFAULT 'Khởi tạo mặc định',
    route_policies_json TEXT NOT NULL DEFAULT '{}')""",
    """CREATE TABLE IF NOT EXISTS routing_drafts (
    draft_id TEXT PRIMARY KEY, base_version INTEGER NOT NULL, draft_revision INTEGER NOT NULL DEFAULT 1,
    owner_principal TEXT NOT NULL, state_json TEXT NOT NULL, ops_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'committed', 'discarded', 'invalidated')),
    created_by TEXT NOT NULL DEFAULT 'user', created_at REAL NOT NULL, updated_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS routing_versions (
    version INTEGER PRIMARY KEY, snapshot_json TEXT NOT NULL, diff_summary TEXT NOT NULL,
    diff_lines_json TEXT NOT NULL DEFAULT '[]', committed_by TEXT NOT NULL, committed_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, prefix_hash TEXT NOT NULL DEFAULT '',
    last_prompt_tokens INTEGER NOT NULL DEFAULT 0, last_output_tokens INTEGER NOT NULL DEFAULT 0,
    is_stale INTEGER NOT NULL DEFAULT 0, consecutive_errors INTEGER NOT NULL DEFAULT 0,
    total_requests INTEGER NOT NULL DEFAULT 0, last_active_ts REAL NOT NULL,
    turn_counter INTEGER NOT NULL DEFAULT 0, last_user_prompt_hash TEXT NOT NULL DEFAULT '',
    last_turn_id TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS request_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE NOT NULL, timestamp REAL NOT NULL,
    session_id TEXT NOT NULL, turn_id TEXT NOT NULL,
    client_id TEXT NOT NULL DEFAULT '', client_label TEXT NOT NULL DEFAULT '',
    request_type TEXT NOT NULL CHECK (request_type IN ('TEXT_TOOL', 'VISION', 'IMAGE', 'VIDEO')),
    template_id TEXT NOT NULL DEFAULT '', template_name TEXT NOT NULL DEFAULT '',
    provider_id TEXT NOT NULL DEFAULT '', leg_id TEXT NOT NULL DEFAULT '',
    model_id TEXT NOT NULL DEFAULT '', src_proto TEXT NOT NULL DEFAULT '', protocol TEXT NOT NULL DEFAULT '',
    config_version INTEGER NOT NULL DEFAULT 1, path_summary TEXT NOT NULL DEFAULT '',
    path_full TEXT NOT NULL DEFAULT '',
    outcome_category TEXT NOT NULL CHECK (outcome_category IN (
        'success', 'recovered', 'final_error', 'client_4xx',
        'gate_blocked_all', 'client_disabled', 'unassigned_type'
    )),
    status_code INTEGER NOT NULL DEFAULT 200, final_error_class TEXT NOT NULL DEFAULT '',
    final_error_message TEXT NOT NULL DEFAULT '', input_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0, cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0, predicted_cached_tokens INTEGER NOT NULL DEFAULT -1,
    output_tokens INTEGER NOT NULL DEFAULT 0, total_tokens INTEGER NOT NULL DEFAULT 0,
    cost_vnd REAL NOT NULL DEFAULT 0.0, official_cost_vnd REAL NOT NULL DEFAULT 0.0,
    saved_vnd REAL NOT NULL DEFAULT 0.0, latency_ms REAL NOT NULL DEFAULT 0.0,
    key_fingerprint TEXT NOT NULL DEFAULT '', key_masked TEXT NOT NULL DEFAULT '',
    is_off_peak INTEGER NOT NULL DEFAULT 0, peak_multiplier REAL NOT NULL DEFAULT 1.0,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('matched', 'mismatch', 'unverified')),
    verification_note TEXT NOT NULL DEFAULT '', provider_request_id TEXT NOT NULL DEFAULT '',
    client_request_id TEXT NOT NULL DEFAULT '', prefix_hash TEXT NOT NULL DEFAULT '',
    since_prev_request_s REAL NOT NULL DEFAULT -1.0, user_prompt TEXT NOT NULL DEFAULT '',
    route_reason TEXT NOT NULL DEFAULT '',
    trace_id TEXT NOT NULL DEFAULT '', session_source TEXT NOT NULL DEFAULT '',
    turn_source TEXT NOT NULL DEFAULT '',
    billing_certainty TEXT NOT NULL DEFAULT 'exact' CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled')),
    warning_count INTEGER NOT NULL DEFAULT 0, drift_count INTEGER NOT NULL DEFAULT 0,
    prior_session_turns INTEGER NOT NULL DEFAULT 0)""",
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
    script_action TEXT NOT NULL DEFAULT '', input_tokens INTEGER NOT NULL DEFAULT 0,
    cached_tokens INTEGER NOT NULL DEFAULT 0, cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_vnd REAL NOT NULL DEFAULT 0.0, official_cost_vnd REAL NOT NULL DEFAULT 0.0,
    saved_vnd REAL NOT NULL DEFAULT 0.0, applied_pricing_json TEXT NOT NULL DEFAULT '{}',
    provider_request_id TEXT NOT NULL DEFAULT '',
    billing_certainty TEXT NOT NULL DEFAULT 'exact'
        CHECK (billing_certainty IN ('exact', 'estimated', 'unbilled')),
    latency_ms REAL NOT NULL DEFAULT 0.0, timestamp REAL NOT NULL,
    attempt_uid TEXT NOT NULL DEFAULT '', dst_proto TEXT NOT NULL DEFAULT '',
    error_code TEXT NOT NULL DEFAULT '', error_wire_shape_json TEXT NOT NULL DEFAULT '',
    warnings_count INTEGER NOT NULL DEFAULT 0, cap_reached INTEGER NOT NULL DEFAULT 0,
    matched_window_id TEXT NOT NULL DEFAULT '', recovered INTEGER NOT NULL DEFAULT 0)""",
    "CREATE INDEX IF NOT EXISTS idx_attempts_log ON request_attempts(request_log_id, attempt_no)",
    """CREATE TABLE IF NOT EXISTS log_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_type TEXT NOT NULL CHECK (target_type IN ('request', 'turn')),
    target_id TEXT NOT NULL, tag TEXT NOT NULL, color_index INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL, UNIQUE(target_type, target_id, tag))""",
    "CREATE INDEX IF NOT EXISTS idx_tags_target ON log_tags(target_type, target_id)",
    "CREATE INDEX IF NOT EXISTS idx_tags_tag ON log_tags(tag)",
    *LOGGING_DDL_STATEMENTS,
    *ANTIGRAVITY_DDL_STATEMENTS,
)
_GREENFIELD_COLUMN_MIGRATIONS: tuple[tuple[str, str, str], ...] = (
    ("clients", "continuity_override_json", "TEXT"),
    ("clients", "continuity_revision", "TEXT NOT NULL DEFAULT ''"),
    ("clients", "route_policy_identity", "TEXT NOT NULL DEFAULT ''"),
    ("clients", "unused_capabilities_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("routing_state_meta", "route_policies_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("providers", "protocol_capabilities_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("providers", "max_requests_per_turn", "INTEGER"),
    ("providers", "allow_requests_per_turn", "INTEGER"),
    ("providers", "turn_limit_error_patterns_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("legs", "protocol_capabilities_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("legs", "max_requests_per_turn", "INTEGER"),
    ("legs", "allow_requests_per_turn", "INTEGER"),
    ("leg_credentials", "max_requests_per_turn", "INTEGER"),
    ("leg_credentials", "allow_requests_per_turn", "INTEGER"),
    ("templates", "stop_on_turn_limit", "INTEGER NOT NULL DEFAULT 0"),
    ("request_logs", "cache_write_tokens", "INTEGER NOT NULL DEFAULT 0"),
    ("request_logs", "reasoning_tokens", "INTEGER NOT NULL DEFAULT 0"),
    ("request_attempts", "cache_write_tokens", "INTEGER NOT NULL DEFAULT 0"),
    ("request_attempts", "reasoning_tokens", "INTEGER NOT NULL DEFAULT 0"),
    ("request_logs", "src_proto", "TEXT NOT NULL DEFAULT ''"),
    ("request_logs", "prior_session_turns", "INTEGER NOT NULL DEFAULT 0"),
    *TURN_LIMIT_SCOPE_MIGRATIONS, *LOGGING_COLUMN_MIGRATIONS, *ANTIGRAVITY_COLUMN_MIGRATIONS,
)
