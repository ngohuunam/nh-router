from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.atoms.L1_persistence.backup_staging import stage_archive
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L2_domain.backup_preflight import preflight_restore
from app.atoms.L2_domain.backup_restore_flow import RestoreFlowError, apply_restore
from app.atoms.L0_foundation.crypto_aead import generate_aead_key


def _sources(tmp_path: Path) -> tuple[Path, Path]:
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text('{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING","allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    return db, data


def test_apply_returns_persisted_and_runtime_flags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    preflight = preflight_restore(archive, target_db=db, data_dir=data, key=key)
    coordinator = RestoreCoordinator(db)
    coordinator.acquire_process_lock()
    refreshed: list[object] = []
    try:
        receipt = apply_restore(archive, preflight, target_db=db, data_dir=data, principal="local",
                                operation_id="op-flow", coordinator=coordinator,
                                snapshot_store=SimpleNamespace(refresh_snapshot_from_db=lambda *_args, **_kw: refreshed.append(True)),
                                journal_path=data / "backup_restore_journal.json")
    finally:
        coordinator.release_process_lock()
    assert receipt.persisted and receipt.runtime_synced and not receipt.recovery_required
    assert receipt.log_preserved and receipt.browser_pending and refreshed


def test_apply_rechecks_principal_and_expiry_before_mutation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    preflight = preflight_restore(archive, target_db=db, data_dir=data, key=key)
    coordinator = RestoreCoordinator(db)
    coordinator.acquire_process_lock()
    try:
        with pytest.raises(RestoreFlowError, match="principal_forbidden"):
            apply_restore(archive, preflight, target_db=db, data_dir=data, principal="other",
                          operation_id="op-flow", coordinator=coordinator, snapshot_store=SimpleNamespace(),
                          journal_path=data / "backup_restore_journal.json")
    finally:
        coordinator.release_process_lock()


def test_runtime_refresh_failure_keeps_persisted_receipt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    preflight = preflight_restore(archive, target_db=db, data_dir=data, key=key)
    coordinator = RestoreCoordinator(db)
    coordinator.acquire_process_lock()
    try:
        receipt = apply_restore(archive, preflight, target_db=db, data_dir=data, principal="local",
                                operation_id="op-refresh", coordinator=coordinator,
                                snapshot_store=SimpleNamespace(
                                    refresh_snapshot_from_db=lambda *_args, **_kw: (_ for _ in ()).throw(OSError("refresh failed"))),
                                journal_path=data / "backup_restore_journal.json")
    finally:
        coordinator.release_process_lock()
    assert receipt.persisted and not receipt.runtime_synced and not receipt.recovery_required
