from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L1_persistence.backup_restore import apply_managed_restore
from app.atoms.L1_persistence.backup_snapshot import MANAGED_TABLES, collect_backup_snapshot, export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, hash_token, mask_secret
from app.atoms.L1_persistence.backup_staging import stage_archive
from app.atoms.L2_domain.backup_preflight import preflight_restore
from app.atoms.L2_domain.backup_restore_flow import apply_restore
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L1_persistence.snapshot_ram_cache import get_default_store


def _target(tmp_path: Path, name: str) -> tuple[Path, Path]:
    data = tmp_path / name
    data.mkdir()
    db = tmp_path / f"{name}.db"
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
            "VALUES('provider-test','Test','T','https://example.invalid','openai','api_key','topup',1,1)"
        )
        conn.execute("INSERT INTO system_events (ts_utc, severity, category, event_code, component, message_redacted) "
                     "VALUES ('2026-01-01T00:00:00Z', 'INFO', 'test', 'restore-log-sentinel', 'test', 'keep-me')")
    return db, data


def _seed_full_state(db: Path, label: str, key: str) -> None:
    """Seed every managed table plus one row in each excluded log table."""
    provider = f"provider-{label}"
    leg = f"leg-{label}"
    credential = f"credential-{label}"
    template = f"template-{label}"
    client = f"client-{label}"
    token = f"token-{label}"
    secret = f"secret-{label}"
    marker = f"LOG_ONLY_{label}"
    state = (
        '{"templates":[{"id":"%s","name":"Template %s","leg_ids":["%s"],'
        '"items":[{"type":"leg","leg_id":"%s"}]}],'
        '"leg_overrides":{"%s":{"model_id":"model-%s"}},'
        '"client_assignments":{"%s":{"TEXT_TOOL":"%s"}}}'
        % (template, label, leg, leg, leg, label, client, template)
    )
    policy = '{"%s":{"TEXT_TOOL":[{"template_id":"%s"}]}}' % (client, template)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,10,11)",
            (provider, f"Provider {label}", label[:1].upper(), f"https://{label}.example.test",
             "openai", "api_key", "topup"),
        )
        conn.execute(
            "INSERT INTO legs(id,provider_id,name,model_id,catalog_capabilities_json,capabilities_json,error_script_json,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (leg, provider, f"Leg {label}", f"model-{label}", '{"TEXT":true}', '{"TEXT":true}',
             '{"standard":{}}', 10, 11),
        )
        conn.execute(
            "INSERT INTO leg_credentials(id,leg_id,cred_type,label,secret_ciphertext,masked_value,key_fingerprint,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (credential, leg, "api_key", f"Key {label}", encrypt_secret(secret, key=key),
             mask_secret(secret), fingerprint_secret(secret), 10),
        )
        conn.execute(
            "INSERT INTO wallet_snapshots(provider_id,timestamp,balance_vnd,delta_vnd,is_anomaly,note) "
            "VALUES(?,?,?,?,?,?)", (provider, 10, 1000.0, 1000.0, 0, f"wallet-{label}"),
        )
        conn.execute(
            "INSERT INTO templates(id,name,sort_order,stop_on_turn_limit,created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (template, f"Template {label}", 1, 0, 10, 11),
        )
        conn.execute(
            "INSERT INTO template_legs(template_id,leg_id,position) VALUES(?,?,?)", (template, leg, 0),
        )
        conn.execute(
            "INSERT INTO template_items(template_id,position,item_type,leg_id,sub_template_id,config_json) "
            "VALUES(?,?,?,?,?,?)", (template, 0, "leg", leg, None, '{"source":"fixture"}'),
        )
        conn.execute(
            "INSERT INTO clients(id,name,token_hash,token_ciphertext,token_masked,enabled,is_internal,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (client, f"Client {label}", hash_token(token), encrypt_secret(token, key=key),
             mask_secret(token), 1, 0, 10, 11),
        )
        conn.execute(
            "INSERT INTO client_assignments(client_id,request_type,template_id) VALUES(?,?,?)",
            (client, "TEXT_TOOL", template),
        )
        conn.execute(
            "UPDATE routing_state_meta SET route_policies_json=?, updated_at=?, summary=? WHERE id=1",
            (policy, 11, f"state-{label}"),
        )
        conn.execute(
            "INSERT INTO routing_drafts(draft_id,base_version,draft_revision,owner_principal,state_json,ops_json,status,created_by,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (f"draft-{label}", 1, 1, f"principal-{label}", state, "[]", "open", "fixture", 10, 11),
        )
        conn.execute(
            "UPDATE routing_versions SET snapshot_json=?, diff_summary=?, committed_by=?, committed_at=? WHERE version=1",
            (state, f"version-{label}", f"principal-{label}", 11),
        )
        conn.execute(
            "UPDATE antigravity_settings SET client_id=?, model_prefix=?, updated_at=? WHERE id=1",
            (client, f"agy-{label}", 11),
        )

        # Populate every excluded table with a target-only sentinel. None is part of the archive.
        conn.execute(
            "INSERT INTO sessions(session_id,last_active_ts) VALUES(?,?)", (f"session-{label}", 10),
        )
        conn.execute(
            "INSERT INTO request_logs(request_id,timestamp,session_id,turn_id,request_type,outcome_category,user_prompt) "
            "VALUES(?,?,?,?,?,?,?)", (f"request-{label}", 10, f"session-{label}", f"turn-{label}",
                                        "TEXT_TOOL", "success", marker),
        )
        request_log_id = conn.execute("SELECT id FROM request_logs WHERE request_id=?", (f"request-{label}",)).fetchone()[0]
        conn.execute(
            "INSERT INTO request_attempts(request_log_id,attempt_no,leg_id,attempt_kind,timestamp,error_message) "
            "VALUES(?,?,?,?,?,?)", (request_log_id, 1, leg, "upstream_call", 10, marker),
        )
        conn.execute(
            "INSERT INTO log_tags(target_type,target_id,tag,created_at) VALUES(?,?,?,?)",
            ("request", f"request-{label}", marker, 10),
        )
        conn.execute(
            "INSERT INTO diagnostic_events(ts_utc,severity,category,event_code,source,message_redacted) "
            "VALUES(?,?,?,?,?,?)", ("2026-01-01T00:00:00Z", "INFO", "fixture", marker, "test", marker),
        )
        conn.execute(
            "INSERT INTO system_events(ts_utc,severity,category,event_code,component,message_redacted) "
            "VALUES(?,?,?,?,?,?)", ("2026-01-01T00:00:00Z", "INFO", "fixture", marker, "test", marker),
        )
        conn.execute(
            "INSERT INTO key_reveal_logs(cred_id,leg_id,actor,confirmed,revealed_at) VALUES(?,?,?,?,?)",
            (credential, leg, f"actor-{label}", 1, 10),
        )
        conn.execute(
            "INSERT INTO schema_migrations(version,name,applied_at) VALUES(?,?,?)",
            (f"fixture-{label}", marker, "2026-01-01T00:00:00Z"),
        )


def _excluded_state(db: Path) -> dict[str, list[tuple[object, ...]]]:
    tables = ("sessions", "request_logs", "request_attempts", "log_tags", "diagnostic_events",
              "system_events", "key_reveal_logs", "schema_migrations")
    with transaction(db) as conn:
        return {table: [tuple(row) for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid')]
                for table in tables}


def test_import_restores_managed_state_and_preserves_destination_logs(
    tmp_path: Path, monkeypatch,
) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _target(tmp_path, "source")
    source_archive = export_backup(source_db, source_data)
    target_db, target_data = _target(tmp_path, "target")
    with transaction(target_db) as conn:
        conn.execute("DELETE FROM providers")
        conn.execute("INSERT INTO system_events (ts_utc, severity, category, event_code, component, message_redacted) "
                     "VALUES ('2026-01-02T00:00:00Z', 'INFO', 'test', 'destination-only', 'test', 'keep-too')")
    with stage_archive(source_archive, key=key) as staged:
        source_inspection = collect_backup_snapshot(source_db, source_data).payloads
        from app.atoms.L0_foundation.backup_archive import inspect_archive
        inspected = inspect_archive(source_archive)
        apply_managed_restore(target_db, target_data, staged.rows,
                              {name: inspected.payloads[f"sidecars/{name}"]
                               for name in ("ui_users.json", "tray_config.json")},
                              operation_id="integration-restore", journal_path=target_data / "journal.json",
                              archive_sha256=staged.archive_sha256, target_revision="sha256:target",
                              principal_id="local")
    restored = collect_backup_snapshot(target_db, target_data).payloads
    assert all(restored[name] == source_inspection[name] for name in source_inspection)
    with transaction(target_db) as conn:
        events = {row[0]: row[1] for row in conn.execute(
            "SELECT event_code, message_redacted FROM system_events WHERE event_code IN "
            "('restore-log-sentinel', 'destination-only')")}
    assert events == {"restore-log-sentinel": "keep-me", "destination-only": "keep-too"}


def test_full_logical_round_trip_on_different_target_preserves_all_excluded_logs(
    tmp_path: Path, monkeypatch,
) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _target(tmp_path, "source-full")
    target_db, target_data = _target(tmp_path, "target-full")
    (source_data / "ui_users.json").write_text(
        '{"version":1,"users":[{"id":"source-user","name":"Source User"}],'
        '"client_owners":{"client-source":"source-user"}}', encoding="utf-8",
    )
    (target_data / "ui_users.json").write_text(
        '{"version":1,"users":[{"id":"target-user","name":"Target User"}],'
        '"client_owners":{"client-target":"target-user"}}', encoding="utf-8",
    )
    (source_data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8010,"bridge_log_level":"INFO",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":"source-tailnet"}',
        encoding="utf-8",
    )
    (target_data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8020,"bridge_log_level":"ERROR",'
        '"allow_loopback_upstream":false,"auto_start":false,"tailnet_host":"target-tailnet"}',
        encoding="utf-8",
    )
    _seed_full_state(source_db, "source", key)
    _seed_full_state(target_db, "target", key)
    source_snapshot = collect_backup_snapshot(source_db, source_data)
    source_archive = export_backup(source_db, source_data)
    target_logs_before = _excluded_state(target_db)

    with stage_archive(source_archive, key=key) as staged:
        from app.atoms.L0_foundation.backup_archive import inspect_archive

        inspected = inspect_archive(source_archive)
        apply_managed_restore(
            target_db,
            target_data,
            staged.rows,
            {name: inspected.payloads[f"sidecars/{name}"] for name in ("ui_users.json", "tray_config.json")},
            operation_id="integration-full-round-trip",
            journal_path=target_data / "journal.json",
            archive_sha256=staged.archive_sha256,
            target_revision="sha256:target-before",
            principal_id="local",
        )

    restored = collect_backup_snapshot(target_db, target_data)
    assert all(json.loads(source_snapshot.payloads[f"db/{table}.json"]) for table in MANAGED_TABLES)
    assert restored.payloads == source_snapshot.payloads
    assert restored.schema_fingerprint == source_snapshot.schema_fingerprint
    assert _excluded_state(target_db) == target_logs_before
    assert b"LOG_ONLY_source" not in source_archive
    assert all(f"db/{table}.json" not in inspected.payloads for table in (
        "sessions", "request_logs", "request_attempts", "log_tags", "diagnostic_events",
        "system_events", "key_reveal_logs", "schema_migrations",
    ))


def test_portable_round_trip_rekeys_api_and_client_secrets_on_destination(
    tmp_path: Path, monkeypatch,
) -> None:
    source_key = generate_aead_key()
    destination_key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", source_key)
    source_db, source_data = _target(tmp_path, "source-portable-restore")
    _seed_full_state(source_db, "portable-source", source_key)
    source_archive = export_backup(source_db, source_data, portable=True, key=source_key)

    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", destination_key)
    target_db, target_data = _target(tmp_path, "target-portable-restore")
    with transaction(target_db) as conn:
        conn.execute("INSERT INTO system_events (ts_utc, severity, category, event_code, component, message_redacted) "
                     "VALUES ('2026-01-01T00:00:00Z', 'INFO', 'test', 'portable-destination-log', 'test', 'keep')")
    preflight = preflight_restore(source_archive, target_db=target_db, data_dir=target_data,
                                  key=destination_key, principal="local")
    assert preflight.requires_same_key is False
    assert "plaintext_credentials" in preflight.warnings
    coordinator = RestoreCoordinator(target_db)
    coordinator.acquire_process_lock()
    try:
        receipt = apply_restore(source_archive, preflight, target_db=target_db, data_dir=target_data,
                                principal="local", operation_id="portable-round-trip",
                                coordinator=coordinator, snapshot_store=get_default_store(),
                                journal_path=target_data / "journal.json")
    finally:
        coordinator.release_process_lock()
    assert receipt.persisted is True
    with transaction(target_db) as conn:
        credential = conn.execute("SELECT secret_ciphertext FROM leg_credentials WHERE id=?",
                                  ("credential-portable-source",)).fetchone()[0]
        client_token = conn.execute("SELECT token_ciphertext FROM clients WHERE id=?",
                                    ("client-portable-source",)).fetchone()[0]
        assert conn.execute("SELECT message_redacted FROM system_events WHERE event_code=?",
                            ("portable-destination-log",)).fetchone()[0] == "keep"
    from app.atoms.L0_foundation.crypto_aead import decrypt_secret
    assert decrypt_secret(credential, key=destination_key) == "secret-portable-source"
    assert decrypt_secret(client_token, key=destination_key) == "token-portable-source"
