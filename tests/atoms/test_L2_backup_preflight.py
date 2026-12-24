from __future__ import annotations

from pathlib import Path

import pytest
import app

from app.atoms.L0_foundation.backup_archive import encode_archive, inspect_archive

from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L2_domain.backup_preflight import PreflightError, preflight_restore


def _sources(root: Path, name: str) -> tuple[Path, Path]:
    db = root / f"{name}.db"
    data = root / f"{name}-data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text('{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING","allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    return db, data


def test_empty_archive_diff_is_empty_and_target_unchanged(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    target_db, target_data = _sources(tmp_path, "target")
    archive = export_backup(target_db, target_data)
    result = preflight_restore(archive, target_db=target_db, data_dir=target_data, key=key)
    assert result.log_preserved is True
    assert all(counts["added"] == counts["removed"] == 0 for counts in result.diff.values())


def test_stale_revision_is_rejected(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _sources(tmp_path, "source")
    target_db, target_data = _sources(tmp_path, "target")
    with pytest.raises(PreflightError) as error:
        preflight_restore(export_backup(source_db, source_data), target_db=target_db,
                          data_dir=target_data, key=key, expected_revision="stale")
    assert error.value.code == "target_revision_stale"


def test_future_producer_is_rejected(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _sources(tmp_path, "source")
    target_db, target_data = _sources(tmp_path, "target")
    inspected = inspect_archive(export_backup(source_db, source_data))
    archive = encode_archive(inspected.payloads, producer_version="999.0.0",
                             schema_fingerprint=inspected.manifest["schema_fingerprint"],
                             coverage=inspected.manifest["coverage"])
    with pytest.raises(PreflightError) as error:
        preflight_restore(archive, target_db=target_db, data_dir=target_data, key=key)
    assert error.value.code == "unsupported_schema"


def test_missing_target_sidecar_uses_runtime_default_without_database_write(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _sources(tmp_path, "source")
    target_db, target_data = _sources(tmp_path, "target")
    before = target_db.read_bytes()
    (target_data / "tray_config.json").unlink()
    result = preflight_restore(export_backup(source_db, source_data), target_db=target_db,
                               data_dir=target_data, key=key)
    assert result.log_preserved is True
    assert not (target_data / "tray_config.json").exists()
    assert target_db.read_bytes() == before


def test_portable_preflight_derives_key_mode_and_plaintext_warning_from_manifest(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    source_db, source_data = _sources(tmp_path, "source-portable")
    target_db, target_data = _sources(tmp_path, "target-portable")
    archive = export_backup(source_db, source_data, portable=True, key=key)
    result = preflight_restore(archive, target_db=target_db, data_dir=target_data, key=key)
    assert result.requires_same_key is False
    assert "plaintext_credentials" in result.warnings
    assert "requires_same_key" not in result.warnings
