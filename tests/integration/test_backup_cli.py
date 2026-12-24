from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L4a_cli.cli_runtime import run_cli


def test_cli_preflight_stale_target_and_json_redaction(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    db = tmp_path / "router.db"
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text(
        '{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING",'
        '"allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data))
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    archive = tmp_path / "backup.zip"
    archive.write_bytes(export_backup(db, data))

    code, before = run_cli(["backup", "import", str(archive), "--dry-run", "--json"], emit=False)
    assert code == 0 and before["ok"] is True
    (data / "ui_users.json").write_text(
        '{"version":1,"users":[{"id":"new-user","name":"New"}],"client_owners":{}}', encoding="utf-8")
    code, stale = run_cli(["backup", "import", str(archive), "--apply", "--target-revision",
                           before["data"]["target_revision"], "--confirm-digest",
                           before["data"]["archive_sha256"], "--json"], emit=False)
    assert code == 4 and stale["error"]["code"] == "TARGET_REVISION_STALE"
    assert "test-cli-secret" not in json.dumps(stale)
