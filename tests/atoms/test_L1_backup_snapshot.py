"""Tests for the read-only backup snapshot exporter."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app.atoms.L0_foundation.backup_archive import inspect_archive
from app.atoms.L0_foundation.crypto_aead import decrypt_secret, encrypt_secret, generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import (
    MANAGED_TABLES,
    BackupSnapshotError,
    collect_backup_snapshot,
    export_backup,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
import app.atoms.L1_persistence.backup_snapshot.atom as snapshot_atom


def _sources(tmp_path: Path) -> tuple[Path, Path]:
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text(
        '{"version":1,"users":[{"id":"alice","name":"Alice"}],"client_owners":{"c1":"alice"}}',
        encoding="utf-8",
    )
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}',
        encoding="utf-8",
    )
    return db, data


def test_export_includes_every_managed_table_and_ciphertext_without_logs(tmp_path: Path) -> None:
    db, data = _sources(tmp_path)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
            "VALUES('p','Provider','P','https://example.test','openai','api_key','topup',1,1)"
        )
        conn.execute(
            "INSERT INTO legs(id,provider_id,name,model_id,catalog_capabilities_json,capabilities_json,error_script_json,created_at,updated_at) "
            "VALUES('l','p','Leg','model','{}','{}','{}',1,1)"
        )
        conn.execute(
            "INSERT INTO leg_credentials(id,leg_id,cred_type,label,secret_ciphertext,masked_value,key_fingerprint,created_at) "
            "VALUES('cred','l','api_key','Main','CIPHER_MARKER','sk-••••1234','fp',1)"
        )
        conn.execute(
            "INSERT INTO request_logs(request_id,timestamp,session_id,turn_id,request_type,outcome_category,user_prompt) "
            "VALUES('r',1,'s','t','TEXT_TOOL','success','LOG_MARKER request_logs')"
        )
    archive = export_backup(db, data)
    inspected = inspect_archive(archive)
    assert {f"db/{table}.json" for table in MANAGED_TABLES} <= inspected.payloads.keys()
    assert json.loads(inspected.payloads["db/leg_credentials.json"])[0]["secret_ciphertext"] == "CIPHER_MARKER"
    assert json.loads(inspected.payloads["sidecars/ui_users.json"])["client_owners"] == {"c1": "alice"}
    assert all(b"LOG_MARKER" not in payload for payload in inspected.payloads.values())
    assert b"LOG_MARKER" not in archive
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT user_prompt FROM request_logs WHERE request_id='r'").fetchone()[0] == "LOG_MARKER request_logs"
        assert conn.execute("SELECT secret_ciphertext FROM leg_credentials WHERE id='cred'").fetchone()[0] == "CIPHER_MARKER"


def test_missing_sidecars_use_runtime_defaults_without_writing_files(tmp_path: Path) -> None:
    db, data = _sources(tmp_path)
    for sidecar in ("ui_users.json", "tray_config.json"):
        (data / sidecar).unlink()

    snapshot = collect_backup_snapshot(db, data)

    assert json.loads(snapshot.payloads["sidecars/ui_users.json"]) == {
        "version": 1, "users": [], "client_owners": {}
    }
    tray = json.loads(snapshot.payloads["sidecars/tray_config.json"])
    assert tray == {
        "host": "127.0.0.1", "port": 8000, "bridge_log_level": "WARNING",
        "allow_loopback_upstream": False, "auto_start": True, "tailnet_host": "",
    }
    assert not (data / "ui_users.json").exists()
    assert not (data / "tray_config.json").exists()


@pytest.mark.parametrize("sidecar", ["ui_users.json", "tray_config.json"])
def test_corrupt_existing_sidecar_is_rejected(tmp_path: Path, sidecar: str) -> None:
    db, data = _sources(tmp_path)
    path = data / sidecar
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(BackupSnapshotError) as missing:
        collect_backup_snapshot(db, data)
    assert missing.value.code == "sidecar_corrupt"


def test_missing_sidecar_appearing_during_snapshot_is_rejected(tmp_path: Path, monkeypatch) -> None:
    db, data = _sources(tmp_path)
    (data / "ui_users.json").unlink()
    original = snapshot_atom._read_sidecars
    reads = 0

    def appear_between_reads(target: Path):
        nonlocal reads
        reads += 1
        if reads == 2:
            (data / "ui_users.json").write_text(
                '{"version":1,"users":[],"client_owners":{}}', encoding="utf-8"
            )
        return original(target)

    monkeypatch.setattr(snapshot_atom, "_read_sidecars", appear_between_reads)
    with pytest.raises(BackupSnapshotError) as error:
        collect_backup_snapshot(db, data)
    assert error.value.code == "sidecar_changed"


def test_unknown_managed_column_is_rejected(tmp_path: Path) -> None:
    db, data = _sources(tmp_path)
    with transaction(db) as conn:
        conn.execute("ALTER TABLE providers ADD COLUMN unclassified TEXT")
    with pytest.raises(BackupSnapshotError) as error:
        collect_backup_snapshot(db, data)
    assert error.value.code == "schema_unknown_column"


def test_portable_export_contains_allowlisted_plaintext_credentials_only(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    with transaction(db) as conn:
        conn.execute(
            "INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) "
            "VALUES('p','Provider','P','https://example.test','openai','api_key','topup',1,1)"
        )
        conn.execute(
            "INSERT INTO legs(id,provider_id,name,model_id,catalog_capabilities_json,capabilities_json,error_script_json,created_at,updated_at) "
            "VALUES('l','p','Leg','model','{}','{}','{}',1,1)"
        )
        conn.execute(
            "INSERT INTO leg_credentials(id,leg_id,cred_type,label,secret_ciphertext,masked_value,key_fingerprint,created_at) "
            "VALUES('cred','l','api_key','Main',?,?, 'fp',1)",
            (encrypt_secret("fake-api-key", key=key), "sk-••••-key"),
        )
    archive = export_backup(db, data, portable=True, key=key)
    inspected = inspect_archive(archive)
    assert inspected.manifest["requires_same_key"] is False
    entries = json.loads(inspected.payloads["secrets/credentials.json"])["entries"]
    assert [(entry["table"], entry["id"], entry["column"]) for entry in entries] == [
        ("clients", "cli-assistant", "token_ciphertext"),
        ("leg_credentials", "cred", "secret_ciphertext"),
    ]
    assert entries[0]["value"].startswith("sk-client-int-")
    assert entries[1]["value"] == "fake-api-key"


def test_legacy_export_does_not_include_plaintext_secret_entry(tmp_path: Path) -> None:
    db, data = _sources(tmp_path)
    archive = inspect_archive(export_backup(db, data))
    assert "secrets/credentials.json" not in archive.payloads
    assert archive.manifest["requires_same_key"] is True
