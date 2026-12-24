"""[ATOM] L2_domain/backup_restore_flow — Revalidate and apply managed restore
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: archive, preflight binding, coordinator -> Outputs: restore receipt
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.backup_archive import ArchiveError, inspect_archive
from app.atoms.L1_persistence.backup_restore import RestorePersistenceError, apply_managed_restore
from app.atoms.L1_persistence.backup_snapshot import BackupSnapshotError, collect_backup_snapshot
from app.atoms.L2_domain.backup_coordination import CoordinationError, RestoreCoordinator


class RestoreFlowError(ValueError):
    """Stable restore validation or coordination failure."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class BackupRestoreReceipt:
    operation_id: str
    archive_sha256: str
    persisted: bool
    runtime_synced: bool
    recovery_required: bool
    log_preserved: bool = True
    browser_pending: bool = True
    browser_failed: bool = False


def _revision(payloads: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name in sorted(payloads):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(payloads[name]).digest())
    return "sha256:" + digest.hexdigest()


def _validate_binding(source: Path | bytes, preflight: Any, principal: str, operation_id: str) -> None:
    if not isinstance(operation_id, str) or not operation_id or len(operation_id) > 128:
        raise RestoreFlowError("invalid_request")
    if principal != preflight.principal_scope:
        raise RestoreFlowError("principal_forbidden")
    if time.time() > preflight.expires_at:
        raise RestoreFlowError("preflight_expired")
    try:
        inspected = inspect_archive(source)
    except ArchiveError as exc:
        raise RestoreFlowError(exc.code) from exc
    if inspected.archive_sha256 != preflight.archive_sha256:
        raise RestoreFlowError("preflight_stale")


def apply_restore(source: Path | bytes, preflight: Any, *, target_db: Any, data_dir: Path,
                  principal: str, operation_id: str, coordinator: RestoreCoordinator,
                  snapshot_store: Any, journal_path: Path) -> BackupRestoreReceipt:
    """Recheck target and archive while exclusive, then return durable/runtime receipt fields."""
    _validate_binding(source, preflight, principal, operation_id)
    try:
        with coordinator.restore_exclusive():
            current = collect_backup_snapshot(target_db, data_dir)
            if _revision(current.payloads) != preflight.target_revision:
                raise RestoreFlowError("target_revision_stale")
            inspected = inspect_archive(source)
            sidecars = {name: inspected.payloads[f"sidecars/{name}"]
                        for name in ("ui_users.json", "tray_config.json")}
            try:
                apply_managed_restore(target_db, data_dir, preflight.rows, sidecars,
                                      operation_id=operation_id, journal_path=journal_path,
                                      archive_sha256=preflight.archive_sha256,
                                      target_revision=preflight.target_revision, principal_id=principal)
            except RestorePersistenceError as exc:
                return BackupRestoreReceipt(operation_id, preflight.archive_sha256, False, False,
                                            exc.args[0] == "recovery_required")
    except CoordinationError as exc:
        raise RestoreFlowError(str(exc)) from exc
    try:
        snapshot_store.refresh_snapshot_from_db(target_db, force=True)
        synced = True
    except Exception:
        synced = False
    return BackupRestoreReceipt(operation_id, preflight.archive_sha256, True, synced, False)
