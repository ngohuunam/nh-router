from __future__ import annotations

import app
from pathlib import Path

from app.atoms.L0_foundation.backup_archive import encode_archive, inspect_archive
from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.backup_preflight import preflight_restore


def _target(root: Path) -> tuple[Path, Path]:
    db = root / "target.db"
    data = root / "data"
    data.mkdir(parents=True)
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text('{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING","allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    return db, data


def test_preflight_returns_add_remove_diff_without_mutating_target(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _target(tmp_path / "source")
    target_db, target_data = _target(tmp_path / "target")
    with transaction(source_db) as conn:
        conn.execute("INSERT INTO providers(id,name,prefix,base_url,protocol,auth_mode,billing_mode,created_at,updated_at) VALUES('new','New','N','https://example.test','openai','api_key','topup',1,1)")
    archive = export_backup(source_db, source_data)
    before = inspect_archive(export_backup(target_db, target_data)).payloads
    result = preflight_restore(archive, target_db=target_db, data_dir=target_data, key=key)
    assert result.diff["providers"]["added"] == 1
    assert result.diff["providers"]["removed"] == 0
    after = inspect_archive(export_backup(target_db, target_data)).payloads
    assert before == after


def test_empty_archive_and_cleanup_are_supported(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _target(tmp_path)
    target_db, target_data = _target(tmp_path / "target")
    inspected = inspect_archive(export_backup(source_db, source_data))
    payloads = inspected.payloads
    payloads["db/providers.json"] = b"[]"
    archive = encode_archive(payloads, producer_version=app.__version__,
                             schema_fingerprint=inspected.manifest["schema_fingerprint"],
                             coverage={"server":"complete"})
    result = preflight_restore(archive, target_db=target_db, data_dir=target_data, key=key)
    assert result.diff["providers"]["removed"] == 0
