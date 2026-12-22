from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import app

from app.atoms.L0_foundation.backup_archive import encode_archive, inspect_archive
from app.atoms.L0_foundation.crypto_aead import encrypt_secret, generate_aead_key
from app.atoms.L1_persistence.backup_snapshot import MANAGED_TABLES, export_backup
from app.atoms.L1_persistence.backup_staging import StagingError, stage_archive
from app.atoms.L1_persistence.schema_ddl import init_database


def _sources(tmp_path: Path) -> tuple[Path, Path]:
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text('{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING","allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    return db, data


def test_valid_archive_stages_and_cleans_temp(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    with stage_archive(archive, key=os.environ["NH_ROUTER_SECRET_KEY"]) as staged:
        path = staged.staging_path
        assert set(staged.rows) == set(MANAGED_TABLES)
        assert path.exists()
    assert not path.exists()


def test_bad_archive_is_rejected() -> None:
    with pytest.raises(StagingError):
        stage_archive(b"not a zip")


def test_wrong_key_is_rejected(tmp_path: Path, monkeypatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    with pytest.raises(StagingError) as error:
        stage_archive(export_backup(db, data), key=generate_aead_key())
    assert error.value.code == "key_mismatch"


def test_encrypted_archive_requires_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    db, data = _sources(tmp_path)
    with pytest.raises(StagingError) as error:
        stage_archive(export_backup(db, data))
    assert error.value.code == "key_required"


def test_invalid_fk_is_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    db, data = _sources(tmp_path)
    inspected = inspect_archive(export_backup(db, data))
    payloads = dict(inspected.payloads)
    payloads["db/legs.json"] = json.dumps([{"id":"l","provider_id":"missing","name":"L","model_id":"m","enabled":1,"entity_revision":1,"key_generation":1,"catalog_capabilities_json":"{}","capabilities_json":"{}","protocol_capabilities_json":"{}","max_context":128000,"allow_context_up_to":128000,"max_output":8192,"allow_output_up_to":8192,"max_requests_per_turn":None,"allow_requests_per_turn":None,"turn_limit_scope":"turn","time_windows_json":"[]","error_script_preset":"standard","error_script_json":"{}","pricing_json":"{}","antigravity_config_json":"{}","created_at":1,"updated_at":1}]).encode()
    bad = encode_archive(payloads, producer_version=app.__version__,
                         schema_fingerprint=inspected.manifest["schema_fingerprint"],
                         coverage={"server": "complete"})
    with pytest.raises(StagingError) as error:
        stage_archive(bad, key=os.environ["NH_ROUTER_SECRET_KEY"])
    assert error.value.code == "invalid_fk"


def test_invalid_antigravity_client_reference_is_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    db, data = _sources(tmp_path)
    inspected = inspect_archive(export_backup(db, data))
    payloads = dict(inspected.payloads)
    settings = json.loads(payloads["db/antigravity_settings.json"])
    settings[0]["client_id"] = "missing-client"
    payloads["db/antigravity_settings.json"] = json.dumps(settings).encode()
    bad = encode_archive(payloads, producer_version=app.__version__,
                         schema_fingerprint=inspected.manifest["schema_fingerprint"],
                         coverage={"server": "complete"})
    with pytest.raises(StagingError) as error:
        stage_archive(bad, key=os.environ["NH_ROUTER_SECRET_KEY"])
    assert error.value.code == "invalid_reference"


@pytest.mark.parametrize("table,column", [("routing_drafts", "state_json"), ("routing_versions", "snapshot_json")])
def test_dangling_json_template_reference_is_rejected(tmp_path: Path, monkeypatch, table: str, column: str) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", generate_aead_key())
    db, data = _sources(tmp_path)
    inspected = inspect_archive(export_backup(db, data))
    payloads = dict(inspected.payloads)
    rows = json.loads(payloads[f"db/{table}.json"])
    row = next((item for item in rows if item[column]), None)
    if row is None:
        if table != "routing_drafts":
            pytest.fail(f"fixture must contain a {table} JSON row")
        row = {"draft_id": "draft-test", "base_version": 1, "draft_revision": 1,
               "owner_principal": "local", "state_json": "{}", "ops_json": "[]",
               "status": "open", "created_by": "user", "created_at": 1.0, "updated_at": 1.0}
        rows.append(row)
    state = json.loads(row[column])
    state["client_assignments"] = {"cli-assistant": {"TEXT_TOOL": "missing-template"}}
    row[column] = json.dumps(state)
    payloads[f"db/{table}.json"] = json.dumps(rows).encode()
    bad = encode_archive(payloads, producer_version=app.__version__,
                         schema_fingerprint=inspected.manifest["schema_fingerprint"],
                         coverage={"server": "complete"})
    with pytest.raises(StagingError) as error:
        stage_archive(bad, key=os.environ["NH_ROUTER_SECRET_KEY"])
    assert error.value.code == "invalid_reference"
