"""Tests for L1_persistence/schema_ddl (Atom #5)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.atoms.L0_foundation.crypto_aead import decrypt_secret, hash_token, mask_secret
from app.atoms.L1_persistence.schema_ddl import (
    ASSISTANT_CLIENT_ID,
    ASSISTANT_CLIENT_NAME,
    DDL_STATEMENTS,
    EXPECTED_INDEXES,
    EXPECTED_TABLES,
    SchemaInitResult,
    apply_schema,
    init_database,
    migrate_schema,
    seed_defaults,
)
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction


def test_init_database_creates_all_19_tables_and_23_indexes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "init.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-schema-ddl-secret-key")

    result = init_database()
    assert isinstance(result, SchemaInitResult)
    assert result.tables_count == 21
    assert len(EXPECTED_TABLES) == 21
    assert len(EXPECTED_INDEXES) == 30
    assert len(DDL_STATEMENTS) == 45
    assert result.seeded_meta is True
    assert result.seeded_baseline_version is True
    assert result.seeded_assistant is True

    with read_connection(db_file) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
            ).fetchall()
        }
        indexes = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_autoindex_%'"
            ).fetchall()
        }
        assert tables == set(EXPECTED_TABLES)
        assert indexes == set(EXPECTED_INDEXES)


def test_greenfield_adjustments_columns_and_protocol_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "greenfield.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-schema-ddl-secret-key")
    init_database(db_file)

    with transaction(db_file) as conn:
        for idx, proto in enumerate(
            ("openai", "anthropic", "openai_responses", "gemini", "gemini_v1beta", "other")
        ):
            conn.execute(
                """
                INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at)
                VALUES (?, ?, ?, 'https://api.example.com', ?, 'api_key', 'topup', 1.0, 1.0)
                """,
                (f"prov-{idx}", f"Prov {idx}", f"P{idx}", proto),
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at)
                VALUES ('prov-bad', 'Prov Bad', 'PB', 'https://api.example.com', 'unknown', 'api_key', 'topup', 1.0, 1.0)
                """
            )

        prov_cols = {r[1] for r in conn.execute("PRAGMA table_info(providers)").fetchall()}
        leg_cols = {r[1] for r in conn.execute("PRAGMA table_info(legs)").fetchall()}
        cred_cols = {r[1] for r in conn.execute("PRAGMA table_info(leg_credentials)").fetchall()}
        log_cols = {r[1] for r in conn.execute("PRAGMA table_info(request_logs)").fetchall()}
        att_cols = {r[1] for r in conn.execute("PRAGMA table_info(request_attempts)").fetchall()}

        assert "protocol_capabilities_json" in prov_cols
        assert {"capabilities_json", "catalog_capabilities_json", "protocol_capabilities_json"} <= leg_cols
        assert "provider_id" not in cred_cols
        assert {"cache_write_tokens", "reasoning_tokens"} <= log_cols
        assert "client_token" not in log_cols
        assert {"cache_write_tokens", "reasoning_tokens"} <= att_cols
        assert "client_token" not in att_cols


def test_foreign_keys_and_check_constraints_enforced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "fk_checks.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-schema-ddl-secret-key")
    init_database(db_file)

    with transaction(db_file) as conn:
        conn.execute(
            """
            INSERT INTO providers (id, name, prefix, base_url, protocol, auth_mode, billing_mode, created_at, updated_at)
            VALUES ('p1', 'Provider 1', 'A', 'https://api.example.com', 'openai', 'api_key', 'topup', 1.0, 1.0)
            """
        )
        conn.execute(
            """
            INSERT INTO legs (id, provider_id, name, model_id, catalog_capabilities_json, capabilities_json, error_script_json, created_at, updated_at)
            VALUES ('A-1', 'p1', 'Leg A1', 'gpt-4o', '{}', '{}', '{}', 1.0, 1.0)
            """
        )
        conn.execute(
            """
            INSERT INTO leg_credentials (id, leg_id, cred_type, label, secret_ciphertext, masked_value, key_fingerprint, created_at)
            VALUES ('c1', 'A-1', 'api_key', 'Main', 'enc', 'sk-••••••••1234', 'fp1', 1.0)
            """
        )
        conn.execute("INSERT INTO templates (id, name, created_at, updated_at) VALUES ('tpl-1', 'Default', 1.0, 1.0)")
        conn.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-1', 'A-1', 0)")
        conn.execute(
            "INSERT INTO client_assignments (client_id, request_type, template_id) VALUES (?, 'TEXT_TOOL', 'tpl-1')",
            (ASSISTANT_CLIENT_ID,),
        )

        # ON DELETE RESTRICT checks
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM providers WHERE id = 'p1'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM legs WHERE id = 'A-1'")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("DELETE FROM templates WHERE id = 'tpl-1'")

        # CHECK constraints
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO routing_state_meta (id, updated_at) VALUES (2, 1.0)")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO routing_drafts (draft_id, base_version, owner_principal, state_json, status, created_at, updated_at) "
                "VALUES ('d1', 1, 'ui_admin', '{}', 'bad_status', 1.0, 1.0)"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category) "
                "VALUES ('r1', 1.0, 's1', 't1', 'TEXT_TOOL', 'invalid_cat')"
            )

        # ON DELETE CASCADE + UNIQUE on log_tags
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category) "
            "VALUES ('r-ok', 1.0, 's1', 't1', 'TEXT_TOOL', 'success')"
        )
        log_id = conn.execute("SELECT id FROM request_logs WHERE request_id = 'r-ok'").fetchone()[0]
        conn.execute(
            "INSERT INTO request_attempts (request_log_id, attempt_no, leg_id, attempt_kind, timestamp) "
            "VALUES (?, 1, 'A-1', 'upstream_call', 1.0)",
            (log_id,),
        )
        conn.execute("DELETE FROM request_logs WHERE id = ?", (log_id,))
        assert conn.execute("SELECT COUNT(*) FROM request_attempts").fetchone()[0] == 0

        conn.execute(
            "INSERT INTO log_tags (target_type, target_id, tag, created_at) VALUES ('request', 'r-ok', 'prod', 1.0)"
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO log_tags (target_type, target_id, tag, created_at) VALUES ('request', 'r-ok', 'prod', 2.0)"
            )


def test_seed_defaults_and_idempotency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "seed.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-schema-ddl-secret-key")
    first = init_database(db_file)
    assert (first.seeded_meta, first.seeded_baseline_version, first.seeded_assistant) == (True, True, True)

    with transaction(db_file) as conn:
        meta = conn.execute("SELECT * FROM routing_state_meta WHERE id = 1").fetchone()
        assert meta["current_version"] == 1
        assert meta["catalog_revision"] == 1

        ver = conn.execute("SELECT * FROM routing_versions WHERE version = 1").fetchone()
        snap = json.loads(ver["snapshot_json"])
        assert snap == {"templates": [], "leg_overrides": {}, "client_assignments": {}}

        cli = conn.execute("SELECT * FROM clients WHERE id = ?", (ASSISTANT_CLIENT_ID,)).fetchone()
        assert cli["name"] == ASSISTANT_CLIENT_NAME
        assert cli["is_internal"] == 1
        assert cli["enabled"] == 1
        raw_token = decrypt_secret(cli["token_ciphertext"])
        assert cli["token_hash"] == hash_token(raw_token)
        assert cli["token_masked"] == mask_secret(raw_token)

        conn.execute("UPDATE routing_state_meta SET current_version = 3 WHERE id = 1")

    second = init_database(db_file)
    assert (second.seeded_meta, second.seeded_baseline_version, second.seeded_assistant) == (False, False, False)

    with read_connection(db_file) as rconn:
        assert rconn.execute("SELECT current_version FROM routing_state_meta WHERE id = 1").fetchone()[0] == 3
        cli_after = rconn.execute("SELECT * FROM clients WHERE id = ?", (ASSISTANT_CLIENT_ID,)).fetchone()
        assert cli_after["token_hash"] == hash_token(raw_token)


def test_migrate_schema_adds_missing_greenfield_columns_idempotently(tmp_path: Path) -> None:
    raw_db = tmp_path / "legacy_cols.db"
    conn = sqlite3.connect(str(raw_db))
    try:
        conn.execute("CREATE TABLE providers (id TEXT PRIMARY KEY, name TEXT NOT NULL)")
        conn.execute("CREATE TABLE legs (id TEXT PRIMARY KEY, provider_id TEXT NOT NULL)")
        conn.execute("CREATE TABLE leg_credentials (id TEXT PRIMARY KEY, leg_id TEXT NOT NULL)")
        conn.execute("CREATE TABLE request_logs (id INTEGER PRIMARY KEY, request_id TEXT NOT NULL)")
        conn.execute("CREATE TABLE request_attempts (id INTEGER PRIMARY KEY, request_log_id INTEGER NOT NULL)")
        conn.commit()

        applied = migrate_schema(conn)
        assert len(applied) == 34
        assert {
            "providers.protocol_capabilities_json",
            "providers.max_requests_per_turn",
            "providers.allow_requests_per_turn",
            "providers.turn_limit_error_patterns_json",
            "providers.turn_limit_scope",
            "legs.protocol_capabilities_json",
            "legs.max_requests_per_turn",
            "legs.allow_requests_per_turn",
            "legs.turn_limit_scope",
            "leg_credentials.max_requests_per_turn",
            "leg_credentials.allow_requests_per_turn",
            "leg_credentials.turn_limit_scope",
            "request_logs.src_proto",
            "request_logs.prior_session_turns",
            "request_logs.cache_write_tokens",
            "request_logs.reasoning_tokens",
            "request_logs.trace_id",
            "request_logs.billing_certainty",
            "request_attempts.cache_write_tokens",
            "request_attempts.attempt_uid",
            "request_attempts.error_wire_shape_json",
        } <= set(applied)
        assert migrate_schema(conn) == ()
    finally:
        conn.close()


def test_migrate_schema_adds_client_unused_capabilities_json_to_legacy_table(tmp_path: Path) -> None:
    conn = sqlite3.connect(str(tmp_path / "legacy-clients.db"))
    try:
        conn.execute("CREATE TABLE clients (id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL)")
        applied = migrate_schema(conn)
        assert "clients.unused_capabilities_json" in applied
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(clients)").fetchall()}
        assert "unused_capabilities_json" in columns
        assert migrate_schema(conn) == ()
    finally:
        conn.close()


def test_migrate_schema_adds_stop_on_turn_limit_to_legacy_templates_table(tmp_path: Path) -> None:
    raw_db = tmp_path / "legacy_tpl.db"
    conn = sqlite3.connect(str(raw_db))
    try:
        conn.execute(
            "CREATE TABLE templates (id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, "
            "sort_order INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL)"
        )
        conn.execute(
            "INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('t1', 'Main', 0, 1.0, 1.0)"
        )
        conn.commit()
        applied = migrate_schema(conn)
        assert applied == ("templates.stop_on_turn_limit",)
        assert migrate_schema(conn) == ()
        cols = {row[1] for row in conn.execute("PRAGMA table_info(templates)").fetchall()}
        assert "stop_on_turn_limit" in cols
        val = conn.execute("SELECT stop_on_turn_limit FROM templates WHERE id = 't1'").fetchone()[0]
        assert val == 0
    finally:
        conn.close()


def test_apply_and_seed_work_inside_caller_transaction_without_implicit_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "rollback.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-schema-ddl-secret-key")

    with pytest.raises(RuntimeError):
        with transaction(db_file) as conn:
            assert apply_schema(conn) == 21
            assert migrate_schema(conn) == ()
            seeded = seed_defaults(conn, now=1234.5)
            assert seeded == (True, True, True)
            assert conn.in_transaction is True
            raise RuntimeError("abort schema init")

    with read_connection(db_file) as rconn:
        tables = rconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        assert tables == []


def test_init_database_works_with_ephemeral_secret_key_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NH_ROUTER_SECRET_KEY", raising=False)
    monkeypatch.delenv("NH_MASTER_KEY", raising=False)
    monkeypatch.delenv("ROUTER_MASTER_KEY", raising=False)

    db_file = tmp_path / "ephemeral.db"
    res = init_database(db_file)
    assert res.seeded_assistant is True

    with read_connection(db_file) as rconn:
        cli = rconn.execute("SELECT * FROM clients WHERE id = ?", (ASSISTANT_CLIENT_ID,)).fetchone()
        raw = decrypt_secret(cli["token_ciphertext"])
        assert raw.startswith("sk-client-")


def test_legacy_16_table_migration_creates_idx_logs_trace_and_scrubs_user_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-legacy-migration-key")
    legacy_db = tmp_path / "legacy_16.db"
    conn = sqlite3.connect(str(legacy_db))
    try:
        conn.execute(
            "CREATE TABLE request_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE NOT NULL, "
            "timestamp REAL NOT NULL, session_id TEXT NOT NULL, turn_id TEXT NOT NULL, "
            "client_id TEXT NOT NULL DEFAULT '', leg_id TEXT NOT NULL DEFAULT '', "
            "verification_status TEXT NOT NULL DEFAULT 'unverified', "
            "request_type TEXT NOT NULL, outcome_category TEXT NOT NULL, user_prompt TEXT NOT NULL DEFAULT '')"
        )
        conn.execute(
            "CREATE TABLE request_attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "request_log_id INTEGER NOT NULL, attempt_no INTEGER NOT NULL, leg_id TEXT NOT NULL, "
            "attempt_kind TEXT NOT NULL, timestamp REAL NOT NULL)"
        )
        conn.execute(
            "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, request_type, outcome_category, user_prompt) "
            "VALUES ('req-old-1', 100.0, 's1', 't1', 'TEXT_TOOL', 'success', 'CANARY_OLD_PROMPT')"
        )
        conn.commit()
    finally:
        conn.close()

    res = init_database(legacy_db)
    assert res.tables_count == 21
    assert "request_logs.trace_id" in res.applied_migrations
    res2 = init_database(legacy_db)
    assert res2.applied_migrations == ()

    with read_connection(legacy_db) as rconn:
        up = rconn.execute("SELECT user_prompt FROM request_logs WHERE request_id = 'req-old-1'").fetchone()[0]
        assert up == ""
        migs = [r[0] for r in rconn.execute("SELECT version FROM schema_migrations").fetchall()]
        assert "0001_logging_v040" in migs
        idxs = {r[0] for r in rconn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert {
            "idx_logs_trace",
            "idx_logs_drift_ts",
            "idx_logs_warn_ts",
            "idx_attempts_leg_log",
            "idx_diag_code_ts",
            "idx_tags_type_tag",
        } <= idxs


def test_migrate_rebuilds_leg_credentials_for_disabled_and_backfills_template_items(tmp_path: Path) -> None:
    db_file = tmp_path / "upgrade_v048.db"
    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE providers (
                id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, prefix TEXT NOT NULL, base_url TEXT NOT NULL,
                protocol TEXT NOT NULL, auth_mode TEXT NOT NULL, billing_mode TEXT NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE TABLE legs (
                id TEXT PRIMARY KEY, provider_id TEXT NOT NULL REFERENCES providers(id) ON DELETE RESTRICT,
                name TEXT NOT NULL, model_id TEXT NOT NULL, catalog_capabilities_json TEXT NOT NULL,
                capabilities_json TEXT NOT NULL, error_script_json TEXT NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE TABLE leg_credentials (
                id TEXT PRIMARY KEY, leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE CASCADE,
                cred_type TEXT NOT NULL CHECK (cred_type IN ('api_key', 'oauth')), label TEXT NOT NULL,
                secret_ciphertext TEXT NOT NULL, masked_value TEXT NOT NULL, key_fingerprint TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cooldown', 'dead', 'reauth_required')),
                created_at REAL NOT NULL, max_requests_per_turn INTEGER, allow_requests_per_turn INTEGER
            );
            CREATE TABLE templates (
                id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL, updated_at REAL NOT NULL
            );
            CREATE TABLE template_legs (
                template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
                leg_id TEXT NOT NULL REFERENCES legs(id) ON DELETE RESTRICT,
                position INTEGER NOT NULL, PRIMARY KEY (template_id, leg_id)
            );
            INSERT INTO providers VALUES ('p1', 'P1', 'P', 'https://api.example.com', 'openai', 'api_key', 'topup', 1.0, 1.0);
            INSERT INTO legs VALUES ('P-1', 'p1', 'L1', 'gpt-4o', '{}', '{}', '{}', 1.0, 1.0);
            INSERT INTO leg_credentials VALUES ('c1', 'P-1', 'api_key', 'Main', 'enc', 'sk-1', 'fp1', 'dead', 1.0, 20, 18);
            INSERT INTO templates VALUES ('tpl-1', 'Main', 0, 1.0, 1.0);
            INSERT INTO template_legs VALUES ('tpl-1', 'P-1', 5);
            """
        )
        conn.commit()
    finally:
        conn.close()

    with transaction(db_file) as tx:
        applied = migrate_schema(tx)
        assert "leg_credentials.status_disabled_check" in applied
        assert "template_items" in applied
        assert "template_items.backfill" in applied
        assert "providers.turn_limit_scope" in applied
        assert "legs.turn_limit_scope" in applied
        assert "leg_credentials.turn_limit_scope" in applied
        assert migrate_schema(tx) == ()

        tx.execute("UPDATE leg_credentials SET status = 'disabled' WHERE id = 'c1'")
        row = tx.execute("SELECT status, max_requests_per_turn, allow_requests_per_turn, turn_limit_scope FROM leg_credentials WHERE id = 'c1'").fetchone()
        assert tuple(row) == ("disabled", 20, 18, "turn")
        items = tx.execute("SELECT position, item_type, leg_id FROM template_items WHERE template_id = 'tpl-1'").fetchall()
        assert [tuple(r) for r in items] == [(0, "leg", "P-1")]
        idxs = {r[0] for r in tx.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
        assert {"idx_creds_leg", "idx_creds_fp", "idx_tpl_items_leg", "idx_tpl_items_sub"} <= idxs
        with pytest.raises(sqlite3.IntegrityError):
            tx.execute("UPDATE providers SET turn_limit_scope = 'bad' WHERE id = 'p1'")
        with pytest.raises(sqlite3.IntegrityError):
            tx.execute("UPDATE legs SET turn_limit_scope = 'bad' WHERE id = 'P-1'")
        with pytest.raises(sqlite3.IntegrityError):
            tx.execute("UPDATE leg_credentials SET turn_limit_scope = 'bad' WHERE id = 'c1'")


def test_coalesce_historical_turn_ids_groups_tool_loops_and_preserves_title_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-coalesce-secret-key")
    db_file = tmp_path / "coalesce.db"
    init_database(db_file)
    with transaction(db_file) as tx:
        tx.execute("DELETE FROM schema_migrations WHERE version = '0002_turn_loop_coalesce_v0512'")
        rows = [
            ("r1", 10.0, "s1", "turn_4_aaaa", 5, 0),
            ("r2", 10.5, "s1", "turn_1_title", 2, 0),
            ("r3", 20.0, "s1", "turn_5_bbbb", 7, 1),
            ("r4", 30.0, "s1", "turn_6_cccc", 8, 2),
            ("r5", 40.0, "s1", "turn_7_dddd", 9, 2),
            ("r6", 50.0, "s1", "turn_8_eeee", 10, 3),
        ]
        for rid, ts, sid, tid, msg, fco in rows:
            tx.execute(
                "INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, src_proto, turn_source, request_type, outcome_category) "
                "VALUES (?, ?, ?, ?, 'openai_responses', 'payload:user_turn', 'TEXT_TOOL', 'success')",
                (rid, ts, sid, tid),
            )
            ws = json.dumps({"stages": {"client_req": {"item_types": {"message": msg, "function_call_output": fco}}}})
            tx.execute(
                "INSERT INTO diagnostic_events (ts_utc, severity, category, event_code, source, request_id, wire_shape_json) "
                "VALUES ('2026-11-29T00:00:00Z', 'INFO', 'wire_trace', 'NH_WIRE_TRACE', 'bridge', ?, ?)",
                (rid, ws),
            )
        tx.execute("INSERT INTO log_tags (target_type, target_id, tag, created_at) VALUES ('turn', 's1::turn_5_bbbb', 'loop-tag', 1.0)")
        applied = migrate_schema(tx)
        assert "request_logs.turn_id_coalesce" in applied
        assert migrate_schema(tx) == ()

    with read_connection(db_file) as rconn:
        got = dict(rconn.execute("SELECT request_id, turn_id FROM request_logs ORDER BY timestamp ASC").fetchall())
        assert got == {
            "r1": "turn_4_aaaa",
            "r2": "turn_1_title",
            "r3": "turn_4_aaaa",
            "r4": "turn_4_aaaa",
            "r5": "turn_7_dddd",
            "r6": "turn_7_dddd",
        }
        tag_target = rconn.execute("SELECT target_id FROM log_tags WHERE tag = 'loop-tag'").fetchone()[0]
        assert tag_target == "s1::turn_4_aaaa"
