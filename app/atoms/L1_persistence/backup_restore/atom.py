"""[ATOM] L1_persistence/backup_restore — Apply and recover managed DB and sidecars
Layer: L1_persistence
CLI: none | Tool: none
Tx: owner | Inputs: DB path, staged rows, sidecars -> Outputs: persisted or recovered state
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

from app.atoms.L1_persistence.backup_journal import JournalError, mark_recovery_required, read_journal, write_journal
from app.atoms.L1_persistence.backup_snapshot import MANAGED_TABLES, export_backup
from app.atoms.L1_persistence.backup_staging import StagingError, stage_archive
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.config import get_settings

DELETE_ORDER = ("client_assignments", "template_items", "template_legs", "routing_drafts", "routing_versions",
                "routing_state_meta", "clients", "templates", "leg_credentials", "legs", "providers",
                "wallet_snapshots", "antigravity_settings")
INSERT_ORDER = ("providers", "legs", "leg_credentials", "wallet_snapshots", "templates", "template_legs",
                "template_items", "clients", "client_assignments", "routing_state_meta", "routing_drafts",
                "routing_versions", "antigravity_settings")
SIDECARS = ("ui_users.json", "tray_config.json")


class RestorePersistenceError(RuntimeError):
    """Managed state could not be safely applied or recovered."""


def _insert_rows(conn: Any, rows: dict[str, tuple[dict[str, Any], ...]]) -> None:
    for table in INSERT_ORDER:
        for row in rows[table]:
            columns = tuple(row)
            names = ",".join('"' + name.replace('"', '""') + '"' for name in columns)
            marks = ",".join("?" for _ in columns)
            conn.execute(f'INSERT INTO "{table}" ({names}) VALUES ({marks})', tuple(row[name] for name in columns))


def replace_managed_rows(db_path: DbPath, rows: dict[str, tuple[dict[str, Any], ...]]) -> None:
    """Replace allowlisted tables atomically; no log/audit table is referenced."""
    if set(rows) != set(MANAGED_TABLES):
        raise RestorePersistenceError("unsupported_schema")
    with transaction(db_path) as conn:
        conn.execute("PRAGMA defer_foreign_keys = ON")
        for table in DELETE_ORDER:
            conn.execute(f'DELETE FROM "{table}"')
        _insert_rows(conn, rows)
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise RestorePersistenceError("invalid_fk")


def _write_sidecar(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            os.chmod(temp, 0o600)
        os.replace(temp, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def _write_recovery_archive(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            os.chmod(temp, 0o600)
        os.replace(temp, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except OSError:
        temp.unlink(missing_ok=True)
        raise


def _sidecar_payloads(rows: dict[str, tuple[dict[str, Any], ...]], payloads: dict[str, bytes]) -> dict[str, bytes]:
    return {name: payloads[f"sidecars/{name}"] for name in SIDECARS}


def _restore_key() -> str | bytes | None:
    return get_settings().secret_key or None


def apply_managed_restore(db_path: DbPath, data_dir: Path, rows: dict[str, tuple[dict[str, Any], ...]],
                          sidecars: dict[str, bytes], *, operation_id: str, journal_path: Path,
                          archive_sha256: str, target_revision: str, principal_id: str) -> None:
    """Persist recoverable intent, replace sidecars then DB; startup can roll back any crash."""
    if set(sidecars) != set(SIDECARS):
        raise RestorePersistenceError("sidecar_corrupt")
    recovery_path = data_dir / f"backup-recovery-{operation_id}.zip"
    if recovery_path.parent.resolve() != data_dir.resolve() or len(recovery_path.name) > 240:
        raise RestorePersistenceError("invalid_request")
    old_archive = export_backup(db_path, data_dir)
    _write_recovery_archive(recovery_path, old_archive)
    record = {"version": 1, "operation_id": operation_id, "archive_sha256": archive_sha256,
              "target_revision": target_revision, "principal_id": principal_id, "updated_at": time.time(),
              "state": "prepared", "recovery_archive": recovery_path.name}
    write_journal(journal_path, record)
    try:
        write_journal(journal_path, {**record, "state": "applying"})
        for name in SIDECARS:
            _write_sidecar(data_dir / name, sidecars[name])
        replace_managed_rows(db_path, rows)
        write_journal(journal_path, {**record, "state": "committed"})
    except BaseException as exc:
        committed = False
        try:
            current = read_journal(journal_path)
            committed = current is not None and current["operation_id"] == operation_id and current["state"] == "committed"
            if not committed:
                recover_managed_restore(db_path, data_dir, journal_path)
        except BaseException as recovery_exc:
            try:
                mark_recovery_required(journal_path, "startup_recovery")
            except JournalError:
                pass
            raise RestorePersistenceError("recovery_required") from recovery_exc
        if not committed:
            raise RestorePersistenceError("restore_rolled_back") from exc
    try:
        recovery_path.unlink(missing_ok=True)
    except OSError:
        # The committed journal makes a leftover recovery archive harmless.
        pass


def recover_managed_restore(db_path: DbPath, data_dir: Path, journal_path: Path) -> bool:
    """Idempotently restore the pre-operation logical state before app startup."""
    journal = read_journal(journal_path)
    if journal is None or journal["state"] == "committed":
        return False
    name = journal.get("recovery_archive")
    if not isinstance(name, str) or Path(name).name != name or not name.startswith("backup-recovery-"):
        raise RestorePersistenceError("recovery_required")
    archive = data_dir / name
    if not archive.is_file():
        raise RestorePersistenceError("recovery_required")
    try:
        with stage_archive(archive, key=_restore_key()) as staged:
            replace_managed_rows(db_path, staged.rows)
            sidecars = _sidecar_payloads(staged.rows, staged.payloads)
            for sidecar in SIDECARS:
                _write_sidecar(data_dir / sidecar, sidecars[sidecar])
        write_journal(journal_path, {**journal, "state": "committed"})
        archive.unlink(missing_ok=True)
        return True
    except (OSError, StagingError, JournalError, RestorePersistenceError) as exc:
        try:
            mark_recovery_required(journal_path, "startup_recovery")
        except JournalError:
            pass
        raise RestorePersistenceError("recovery_required") from exc
