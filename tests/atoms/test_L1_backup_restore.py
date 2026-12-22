from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.atoms.L1_persistence.backup_restore import apply_managed_restore, recover_managed_restore
from app.atoms.L1_persistence.backup_snapshot import MANAGED_TABLES, collect_backup_snapshot, export_backup
from app.atoms.L1_persistence.backup_staging import stage_archive
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L0_foundation.backup_archive import inspect_archive
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L0_foundation.crypto_aead import generate_aead_key
from app.atoms.L1_persistence.sqlite_tx import transaction


def _sources(tmp_path: Path) -> tuple[Path, Path]:
    db = tmp_path / "router.db"
    data = tmp_path / "data"
    data.mkdir()
    init_database(db)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    (data / "tray_config.json").write_text('{"host":"127.0.0.1","port":8000,"bridge_log_level":"WARNING","allow_loopback_upstream":false,"auto_start":true,"tailnet_host":""}', encoding="utf-8")
    return db, data


def test_apply_preserves_logs_and_recover_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    with stage_archive(archive, key=key) as staged:
        inspected = inspect_archive(archive)
        journal = data / "backup_restore_journal.json"
        coordinator = RestoreCoordinator(db)
        coordinator.acquire_process_lock()
        try:
            apply_managed_restore(db, data, staged.rows,
                                  {"ui_users.json": inspected.payloads["sidecars/ui_users.json"],
                                   "tray_config.json": inspected.payloads["sidecars/tray_config.json"]},
                                  operation_id="op-1", journal_path=journal,
                                  archive_sha256=staged.archive_sha256, target_revision="sha256:old",
                                  principal_id="local")
        finally:
            coordinator.release_process_lock()
    assert journal.read_text(encoding="utf-8")
    assert recover_managed_restore(db, data, journal) is False
    assert set(MANAGED_TABLES) == set(staged.rows)


def test_restore_rejects_partial_rows_without_mutating(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    with stage_archive(archive, key=key) as staged:
        rows = dict(staged.rows)
        rows.pop("providers")
        with pytest.raises(Exception):
            apply_managed_restore(db, data, rows, {}, operation_id="op-2",
                                   journal_path=data / "journal.json", archive_sha256="a",
                                   target_revision="b", principal_id="local")


@pytest.mark.parametrize("failure_point", ["sidecar", "db", "commit"])
def test_restore_failures_roll_back_managed_state_and_preserve_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure_point: str,
) -> None:
    from app.atoms.L1_persistence.backup_restore import atom as restore_atom

    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    (data / "ui_users.json").write_text('{"version":1,"users":[],"client_owners":{}}', encoding="utf-8")
    with transaction(db) as conn:
        conn.execute("INSERT INTO system_events (ts_utc, severity, category, event_code, component, message_redacted) "
                     "VALUES ('2026-01-01T00:00:00Z', 'INFO', 'test', 'restore-sentinel', 'test', 'keep')")
    before = export_backup(db, data)
    before_payloads = collect_backup_snapshot(db, data).payloads
    with stage_archive(before, key=key) as staged:
        target_sidecars = {"ui_users.json": b'{"version":1,"users":[],"client_owners":{"changed":"user"}}',
                           "tray_config.json": staged.payloads["sidecars/tray_config.json"]}
        if failure_point == "sidecar":
            original = restore_atom._write_sidecar
            failed = False

            def fail_once(path: Path, raw: bytes) -> None:
                nonlocal failed
                if path.name == "tray_config.json" and not failed:
                    failed = True
                    raise OSError("injected sidecar boundary failure")
                original(path, raw)

            monkeypatch.setattr(restore_atom, "_write_sidecar", fail_once)
        elif failure_point == "db":
            original_replace = restore_atom.replace_managed_rows
            failed = False

            def fail_once(db_path, rows) -> None:
                nonlocal failed
                if not failed:
                    failed = True
                    raise restore_atom.RestorePersistenceError("injected db boundary failure")
                original_replace(db_path, rows)

            monkeypatch.setattr(restore_atom, "replace_managed_rows", fail_once)
        else:
            original_write = restore_atom.write_journal
            failed = False

            def fail_once(path, record) -> None:
                nonlocal failed
                if record["state"] == "committed" and not failed:
                    failed = True
                    raise restore_atom.JournalError("injected commit boundary failure")
                original_write(path, record)

            monkeypatch.setattr(restore_atom, "write_journal", fail_once)
        with pytest.raises(restore_atom.RestorePersistenceError, match="restore_rolled_back"):
            apply_managed_restore(db, data, staged.rows, target_sidecars, operation_id="op-fail",
                                  journal_path=data / "backup_restore_journal.json",
                                  archive_sha256=staged.archive_sha256, target_revision="sha256:old",
                                  principal_id="local")
    assert collect_backup_snapshot(db, data).payloads == before_payloads
    with transaction(db) as conn:
        assert conn.execute("SELECT message_redacted FROM system_events "
                            "WHERE event_code='restore-sentinel'").fetchone()[0] == "keep"


def test_commit_marker_persisted_before_error_is_not_reported_as_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L1_persistence.backup_restore import atom as restore_atom

    key = generate_aead_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key)
    db, data = _sources(tmp_path)
    archive = export_backup(db, data)
    with stage_archive(archive, key=key) as staged:
        original = restore_atom.write_journal
        raised = False

        def persist_then_raise(path: Path, record: dict[str, object]) -> None:
            nonlocal raised
            original(path, record)
            if record["state"] == "committed" and not raised:
                raised = True
                raise restore_atom.JournalError("commit persisted before reporting failure")

        monkeypatch.setattr(restore_atom, "write_journal", persist_then_raise)
        apply_managed_restore(db, data, staged.rows,
                              {"ui_users.json": staged.payloads["sidecars/ui_users.json"],
                               "tray_config.json": staged.payloads["sidecars/tray_config.json"]},
                              operation_id="op-commit-durable", journal_path=data / "journal.json",
                              archive_sha256=staged.archive_sha256, target_revision="sha256:old",
                              principal_id="local")

    assert restore_atom.read_journal(data / "journal.json")["state"] == "committed"
