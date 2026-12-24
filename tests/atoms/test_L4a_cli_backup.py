from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L4a_cli.cli_runtime import run_cli


def _fixture(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path]:
    data = tmp_path / "data folder"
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
    archive = tmp_path / "source backup.zip"
    archive.write_bytes(export_backup(db, data))
    return db, data, archive


def test_schema_envelope_export_atomic_and_inspect_metadata(tmp_path: Path, monkeypatch) -> None:
    _db, _data, archive = _fixture(tmp_path, monkeypatch)
    code, schema = run_cli(["--json", "schema"], emit=False)
    assert code == 0
    commands = schema["data"]["commands"]["subcommands"]["backup"]["subcommands"]
    assert set(commands) == {"export", "inspect", "import"}

    output = tmp_path / "space in name" / "output.zip"
    output.parent.mkdir()
    code, exported = run_cli(["backup", "export", "--out", str(output), "--json"], emit=False)
    assert code == 0 and exported["ok"] is True
    assert output.read_bytes() and exported["data"]["log_preserved"] is True
    code, collision = run_cli(["backup", "export", "--out", str(output), "--json"], emit=False)
    assert code == 4 and collision["error"]["code"] == "OUTPUT_EXISTS"
    code, inspected = run_cli(["backup", "inspect", str(archive), "--json"], emit=False)
    assert code == 0 and inspected["data"]["browser"] == "absent"
    assert inspected["data"]["log_preserved"] is True
    assert "rows" not in inspected["data"] and "test-backup-key" not in json.dumps(inspected)


def test_import_dry_run_confirmation_offline_and_log_preservation(tmp_path: Path, monkeypatch) -> None:
    _db, data, archive = _fixture(tmp_path, monkeypatch)
    (data / "restore-log.txt").write_text("keep this log", encoding="utf-8")
    code, dry = run_cli(["backup", "import", str(archive), "--dry-run", "--json"], emit=False)
    assert code == 0 and dry["data"]["browser"] == "absent" and dry["data"]["log_preserved"] is True, dry
    digest = dry["data"]["archive_sha256"]
    revision = dry["data"]["target_revision"]
    code, required = run_cli(["backup", "import", str(archive), "--apply", "--target-revision", revision, "--json"], emit=False)
    assert code == 2 and required["error"]["code"] == "CONFIRMATION_REQUIRED"
    coordinator = RestoreCoordinator(_db)
    with coordinator.process_lock():
        code, conflict = run_cli(["backup", "import", str(archive), "--apply", "--target-revision", revision,
                                  "--confirm-digest", digest, "--json"], emit=False)
    assert code == 4 and conflict["error"]["code"] in {"RESTORE_LOCK_CONFLICT", "OFFLINE_REQUIRED"}
    assert (data / "restore-log.txt").read_text(encoding="utf-8") == "keep this log"
    code, applied = run_cli(["backup", "import", str(archive), "--apply", "--target-revision", revision,
                             "--confirm-digest", digest, "--json"], emit=False)
    assert code == 0 and applied["data"]["persisted"] is True
    assert (data / "restore-log.txt").read_text(encoding="utf-8") == "keep this log"
    assert "test-backup-key" not in json.dumps(dry) and archive.read_bytes()[:4] == b"PK\x03\x04"


def test_portable_export_requires_key_reveal_and_passes_key(tmp_path: Path, monkeypatch) -> None:
    _db, _data, _archive = _fixture(tmp_path, monkeypatch)
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    output = tmp_path / "portable.zip"
    code, denied = run_cli(["backup", "export", "--portable", "--out", str(output), "--json"], emit=False)
    assert code == 5
    assert denied["error"]["code"] == "PERMISSION_DENIED"

    captured = {}
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "ui_admin")
    monkeypatch.setattr(
        "app.atoms.L4a_cli.cli_backup.atom.export_backup",
        lambda *args, **kwargs: captured.update(kwargs) or b"portable-secret-fake",
    )
    code, allowed = run_cli(["backup", "export", "--portable", "--out", str(output), "--json"], emit=False)
    assert code == 0 and allowed["ok"] is True
    assert captured["portable"] is True and captured["key"]
