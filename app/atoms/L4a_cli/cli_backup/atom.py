"""[ATOM] L4a_cli/cli_backup — CLI adapter for logical backup export and restore
Layer: L4a_cli
CLI: nhctl backup export|inspect|import | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.backup_archive import ArchiveError, inspect_archive
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.backup_snapshot import BackupSnapshotError, export_backup
from app.atoms.L1_persistence.snapshot_ram_cache import get_default_store
from app.atoms.L2_domain.backup_coordination import CoordinationError, RestoreCoordinator
from app.atoms.L2_domain.backup_preflight import PreflightError, preflight_restore
from app.atoms.L2_domain.backup_restore_flow import RestoreFlowError, apply_restore
from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_AUTH, EXIT_CONFLICT, EXIT_NOT_FOUND, EXIT_VALIDATION, CliCommandError, CliResult,
)
from app.config import get_settings


def _error(exc: Exception) -> CliCommandError:
    code = str(getattr(exc, "code", "backup_error"))
    if isinstance(exc, CoordinationError):
        code = str(exc)
    if code in {"offline_required", "restore_lock_conflict", "target_revision_stale", "preflight_stale"}:
        exit_code = EXIT_CONFLICT
    elif code in {"permission_denied", "principal_forbidden"}:
        exit_code = EXIT_AUTH
    elif code.endswith("_not_found") or isinstance(exc, FileNotFoundError):
        exit_code = EXIT_NOT_FOUND
        code = "archive_not_found" if isinstance(exc, FileNotFoundError) else code
    else:
        exit_code = EXIT_VALIDATION if isinstance(exc, (ArchiveError, PreflightError, BackupSnapshotError, ValueError)) else 7
    return CliCommandError(exit_code, code.upper(), code.replace("_", " ").capitalize())


def _atomic_write(destination: Path, payload: bytes, *, force: bool) -> None:
    parent = destination.parent
    if not parent.is_dir():
        raise CliCommandError(EXIT_NOT_FOUND, "OUTPUT_DIRECTORY_NOT_FOUND", "Output directory does not exist")
    if destination.exists() and not force:
        raise CliCommandError(EXIT_CONFLICT, "OUTPUT_EXISTS", "Output file exists; pass --force to replace it")
    fd, temp_name = tempfile.mkstemp(prefix=".nh-backup-", suffix=".tmp", dir=parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if destination.exists() and not force:
            raise CliCommandError(EXIT_CONFLICT, "OUTPUT_EXISTS", "Output file exists; pass --force to replace it")
        os.replace(temp, destination)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _cmd_export(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    portable = bool(ns.portable)
    require_permission(ctx, Permission.KEY_REVEAL if portable else Permission.CATALOG_READ)
    settings = get_settings()
    destination = Path(ns.out).expanduser()
    try:
        archive = export_backup(settings.db_path, settings.data_dir, portable=portable,
                                key=settings.secret_key or None)
        digest = hashlib.sha256(archive).hexdigest()
        _atomic_write(destination, archive, force=bool(ns.force))
    except CliCommandError:
        raise
    except Exception as exc:
        raise _error(exc) from exc
    return CliResult({"archive_sha256": digest, "bytes": len(archive), "coverage": {"server": "complete", "browser": "absent"},
                      "log_preserved": True, "output_written": True}, command="backup export")


def _safe_inspection(source: Path) -> dict[str, Any]:
    try:
        inspected = inspect_archive(source)
    except Exception as exc:
        raise _error(exc) from exc
    manifest = inspected.manifest
    return {"archive_sha256": inspected.archive_sha256, "format": manifest.get("format"),
            "format_version": manifest.get("format_version"), "producer": manifest.get("producer"),
            "coverage": manifest.get("coverage", {"server": "complete", "browser": "absent"}),
            "managed_tables": manifest.get("managed_tables", []), "excluded": manifest.get("excluded", []),
            "entries": [{"path": row.get("path"), "kind": row.get("kind"), "row_count": row.get("row_count"),
                         "bytes": row.get("bytes"), "sha256": row.get("sha256")}
                        for row in manifest.get("entries", []) if isinstance(row, dict)],
            "omissions": manifest.get("omissions", []), "requires_same_key": bool(manifest.get("requires_same_key")),
            "browser": "absent", "log_preserved": True}


def _cmd_inspect(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    return CliResult(_safe_inspection(Path(ns.archive).expanduser()), command="backup inspect")


def _preflight(source: Path, expected_revision: str | None = None) -> Any:
    settings = get_settings()
    try:
        return preflight_restore(source, target_db=settings.db_path, data_dir=settings.data_dir,
                                 key=settings.secret_key or None, expected_revision=expected_revision, principal="local")
    except Exception as exc:
        raise _error(exc) from exc


def _public_preflight(item: Any) -> dict[str, Any]:
    return {"archive_sha256": item.archive_sha256, "target_revision": item.target_revision,
            "principal_scope": item.principal_scope, "expires_at": item.expires_at, "coverage": item.coverage,
            "diff": item.diff, "warnings": list(item.warnings), "log_preserved": item.log_preserved,
            "browser": "absent", "requires_same_key": item.requires_same_key}


def _cmd_import(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    source = Path(ns.archive).expanduser()
    if ns.mode == "dry-run":
        require_permission(ctx, Permission.CATALOG_READ)
        preflight = _preflight(source)
        return CliResult(_public_preflight(preflight), command="backup import dry-run")
    require_permission(ctx, Permission.CATALOG_MUTATE)
    target_revision = str(ns.target_revision or "")
    if not target_revision:
        raise CliCommandError(EXIT_VALIDATION, "TARGET_REVISION_REQUIRED",
                              "Pass --target-revision from the dry-run result")
    preflight = _preflight(source, expected_revision=target_revision)
    if str(ns.confirm_digest or "").lower() != preflight.archive_sha256:
        raise CliCommandError(EXIT_VALIDATION, "CONFIRMATION_REQUIRED", "Pass --confirm-digest with the inspected archive digest")
    settings = get_settings()
    coordinator = RestoreCoordinator(settings.db_path)
    try:
        with coordinator.process_lock():
            receipt = apply_restore(source, preflight, target_db=settings.db_path, data_dir=settings.data_dir,
                                    principal="local", operation_id=uuid.uuid4().hex, coordinator=coordinator,
                                    snapshot_store=get_default_store(),
                                    journal_path=settings.data_dir / "backup_restore_journal.json")
    except Exception as exc:
        raise _error(exc) from exc
    return CliResult({"operation_id": receipt.operation_id, "archive_sha256": receipt.archive_sha256,
                      "persisted": receipt.persisted, "runtime_synced": receipt.runtime_synced,
                      "recovery_required": receipt.recovery_required, "log_preserved": receipt.log_preserved,
                      "browser_pending": receipt.browser_pending, "browser_failed": receipt.browser_failed},
                     command="backup import apply")


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    backup = subparsers.add_parser("backup", parents=[common], help="Export, inspect, and restore managed data")
    actions = backup.add_subparsers(dest="backup_command", required=True)
    export = actions.add_parser("export", parents=[common])
    export.add_argument("--out", required=True)
    export.add_argument("--force", action="store_true")
    export.add_argument("--portable", action="store_true")
    export.set_defaults(handler=_cmd_export, command_name="backup export")
    inspect = actions.add_parser("inspect", parents=[common])
    inspect.add_argument("archive")
    inspect.set_defaults(handler=_cmd_inspect, command_name="backup inspect")
    imp = actions.add_parser("import", parents=[common])
    imp.add_argument("archive")
    mode = imp.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_const", const="dry-run", dest="mode")
    mode.add_argument("--apply", action="store_const", const="apply", dest="mode")
    imp.add_argument("--confirm-digest")
    imp.add_argument("--target-revision")
    imp.set_defaults(handler=_cmd_import, command_name="backup import")
