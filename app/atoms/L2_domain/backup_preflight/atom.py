"""[ATOM] L2_domain/backup_preflight — Validate backup, target revision, and managed-state diff
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: archive, target DB/sidecars -> Outputs: BackupPreflight
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import app
from app.atoms.L0_foundation.backup_archive import ArchiveError, inspect_archive
from app.atoms.L1_persistence.backup_snapshot import BackupSnapshotError, MANAGED_TABLES, collect_backup_snapshot
from app.atoms.L1_persistence.backup_staging import StagingError, stage_archive
from app.atoms.L1_persistence.sqlite_tx import DbPath


class PreflightError(ValueError):
    """Stable error raised when restore preflight cannot be completed."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class BackupPreflight:
    archive_sha256: str
    target_revision: str
    principal_scope: str
    expires_at: float
    coverage: dict[str, str]
    diff: dict[str, dict[str, int]]
    warnings: tuple[str, ...]
    log_preserved: bool
    rows: dict[str, tuple[dict[str, Any], ...]]
    requires_same_key: bool = True


def _revision(payloads: dict[str, bytes]) -> str:
    digest = hashlib.sha256()
    for name in sorted(payloads):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(hashlib.sha256(payloads[name]).digest())
    return "sha256:" + digest.hexdigest()


def _version_tuple(value: object) -> tuple[int, ...]:
    try:
        parts = tuple(int(part) for part in str(value).split("."))
    except ValueError as exc:
        raise PreflightError("unsupported_schema", "Archive producer version is invalid") from exc
    if not parts or any(part < 0 for part in parts):
        raise PreflightError("unsupported_schema", "Archive producer version is invalid")
    return parts


def _target_rows(payloads: dict[str, bytes]) -> dict[str, list[dict[str, Any]]]:
    result = {}
    for table in MANAGED_TABLES:
        try:
            result[table] = json.loads(payloads[f"db/{table}.json"])
        except (KeyError, json.JSONDecodeError) as exc:
            raise PreflightError("unsupported_schema", "Target managed snapshot is invalid") from exc
    return result


def _table_diff(incoming: tuple[dict[str, Any], ...], current: list[dict[str, Any]],
                primary_key: tuple[str, ...]) -> dict[str, int]:
    primary_keys = {"providers": ("id",), "legs": ("id",), "leg_credentials": ("id",),
                    "wallet_snapshots": ("id",), "templates": ("id",), "template_legs": ("template_id", "leg_id"),
                    "template_items": ("template_id", "position"), "clients": ("id",),
                    "client_assignments": ("client_id", "request_type"), "routing_state_meta": ("id",),
                    "routing_drafts": ("draft_id",), "routing_versions": ("version",),
                    "antigravity_settings": ("id",)}
    old = {tuple(row[column] for column in primary_key): row for row in current}
    new = {tuple(row[column] for column in primary_key): row for row in incoming}
    added = set(new) - set(old)
    removed = set(old) - set(new)
    common = set(new) & set(old)
    replaced = sum(new[key] != old[key] for key in common)
    return {"added": len(added), "removed": len(removed), "replaced": replaced,
            "unchanged": len(common) - replaced}


def preflight_restore(source: Path | bytes, *, target_db: DbPath, data_dir: Path,
                      key: str | bytes | None = None, expected_revision: str | None = None,
                      principal: str = "local", ttl_s: int = 900) -> BackupPreflight:
    """Validate an archive against a read-only target snapshot and return a precise diff."""
    if isinstance(ttl_s, bool) or not isinstance(ttl_s, int) or not 1 <= ttl_s <= 3600:
        raise PreflightError("invalid_request", "Preflight TTL must be between 1 and 3600 seconds")
    if not isinstance(principal, str) or not principal or len(principal) > 256:
        raise PreflightError("principal_forbidden", "Preflight principal is invalid")
    try:
        with stage_archive(source, key=key) as staged:
            snapshot = collect_backup_snapshot(target_db, data_dir)
            fingerprint = staged.manifest.get("schema_fingerprint")
            if fingerprint != snapshot.schema_fingerprint:
                raise PreflightError("unsupported_schema", "Archive schema fingerprint is not supported")
            producer_version = staged.manifest.get("producer", {}).get("version")
            if _version_tuple(producer_version) > _version_tuple(app.__version__):
                raise PreflightError("unsupported_schema", "Archive producer version is not supported")
            rows_for_refs = staged.rows
            clients = {row["id"] for row in rows_for_refs["clients"]}
            users_payload = staged.payloads.get("sidecars/ui_users.json", b"{}")
            users = json.loads(users_payload).get("users", [])
            user_ids = {user.get("id") for user in users if isinstance(user, dict)}
            owners = json.loads(users_payload).get("client_owners", {})
            if any(owner not in user_ids for owner in owners.values()):
                raise PreflightError("invalid_reference", "UI ownership references an unknown user")
            revision = _revision(snapshot.payloads)
            if expected_revision is not None and expected_revision != revision:
                raise PreflightError("target_revision_stale", "Managed target changed since it was inspected")
            target_rows = _target_rows(snapshot.payloads)
            keys = {"providers": ("id",), "legs": ("id",), "leg_credentials": ("id",),
                    "wallet_snapshots": ("id",), "templates": ("id",),
                    "template_legs": ("template_id", "leg_id"),
                    "template_items": ("template_id", "position"), "clients": ("id",),
                    "client_assignments": ("client_id", "request_type"), "routing_state_meta": ("id",),
                    "routing_drafts": ("draft_id",), "routing_versions": ("version",),
                    "antigravity_settings": ("id",)}
            diff = {table: _table_diff(staged.rows[table], target_rows[table], keys[table])
                    for table in MANAGED_TABLES}
            coverage = dict(staged.manifest.get("coverage", {}))
            portable = staged.manifest.get("requires_same_key") is False
            warnings = (("plaintext_credentials", "destination_logs_preserved") if portable
                        else ("requires_same_key", "destination_logs_preserved"))
            return BackupPreflight(staged.archive_sha256, revision, principal, time.time() + ttl_s,
                                   coverage, diff, warnings, True, dict(staged.rows), not portable)
    except ArchiveError as exc:
        raise PreflightError(exc.code, str(exc)) from exc
    except StagingError as exc:
        raise PreflightError(exc.code, str(exc)) from exc
    except BackupSnapshotError as exc:
        raise PreflightError(exc.code, str(exc)) from exc
