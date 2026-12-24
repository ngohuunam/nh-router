"""[ATOM] L1_persistence/backup_staging — Validate backup rows in temporary trusted schema
Layer: L1_persistence
CLI: none | Tool: none
Tx: owner | Inputs: archive bytes/path, optional key -> Outputs: StagedBackup
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.backup_archive import ArchiveError, inspect_archive
from app.atoms.L0_foundation.backup_secret_transfer import BackupSecretTransferError, rekey_secret_transfer
from app.atoms.L0_foundation.crypto_aead import CryptoError, decrypt_secret
from app.atoms.L1_persistence.backup_snapshot import MANAGED_TABLES
from app.atoms.L1_persistence.repo_antigravity_settings import DEFAULT_AGY_CLIENT_ID
from app.atoms.L1_persistence.schema_statements import ASSISTANT_CLIENT_ID
from app.atoms.L1_persistence.schema_statements import DDL_STATEMENTS

class StagingError(ValueError):
    """Safe error with stable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code

@dataclass
class StagedBackup:
    manifest: dict[str, Any]
    payloads: dict[str, bytes]
    rows: dict[str, tuple[dict[str, Any], ...]]
    archive_sha256: str
    staging_path: Path
    _temporary: tempfile.TemporaryDirectory[str]
    _connection: sqlite3.Connection

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._temporary is not None:
            self._temporary.cleanup()
            self._temporary = None

    def __enter__(self) -> "StagedBackup":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

def _decode(payloads: dict[str, bytes]) -> dict[str, tuple[dict[str, Any], ...]]:
    rows = {}
    for table in MANAGED_TABLES:
        try:
            value = json.loads(payloads[f"db/{table}.json"], object_pairs_hook=_unique_pairs,
                               parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite")))
        except (KeyError, UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
            raise StagingError("unsupported_schema", "Managed table payload is missing or invalid") from exc
        if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
            raise StagingError("archive_corrupt", "Managed table rows must be objects")
        rows[table] = tuple(value)
    return rows

def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result

def _validate_key(rows: dict[str, tuple[dict[str, Any], ...]], key: str | bytes | None) -> None:
    encrypted = (("leg_credentials", "secret_ciphertext", True),
                 ("leg_credentials", "oauth_refresh_ciphertext", False),
                 ("clients", "token_ciphertext", True))
    fields = []
    for table, column, required in encrypted:
        for row in rows[table]:
            value = row.get(column) or ""
            if required and not value:
                raise StagingError("key_mismatch", "A required encrypted field is empty")
            if value:
                fields.append(value)
    if not fields:
        return
    if key is None:
        raise StagingError("key_required", "A key is required to validate archived ciphertext")
    try:
        for value in fields:
            decrypt_secret(value, key=key)
    except (CryptoError, TypeError) as exc:
        raise StagingError("key_mismatch", "Archive ciphertext cannot be opened with supplied key") from exc

def _validate_semantic_references(rows: dict[str, tuple[dict[str, Any], ...]]) -> None:
    clients = {str(row["id"]): row for row in rows["clients"] if "id" in row}
    legs = {str(row["id"]) for row in rows["legs"] if "id" in row}
    templates = {str(row["id"]) for row in rows["templates"] if "id" in row}
    internal = [row for row in clients.values() if row.get("is_internal")]
    if len(internal) > 1 or (internal and str(internal[0]["id"]) != ASSISTANT_CLIENT_ID):
        raise StagingError("invalid_reference", "Archive contains an invalid internal Assistant identity")
    for row in rows["antigravity_settings"]:
        client_id = str(row.get("client_id") or "")
        if client_id and client_id not in clients:
            raise StagingError("invalid_reference", "Antigravity settings reference an unknown client")
        if client_id == DEFAULT_AGY_CLIENT_ID:
            client = clients.get(client_id)
            if client is None or client.get("is_internal"):
                raise StagingError("invalid_reference", "Default Antigravity client identity is invalid")
    for row in rows["routing_drafts"]:
        _validate_routing_json(row.get("state_json"), clients, legs, templates, "draft")
    for row in rows["routing_versions"]:
        _validate_routing_json(row.get("snapshot_json"), clients, legs, templates, "version")
    for row in rows["routing_state_meta"]:
        _validate_policy_json(row.get("route_policies_json"), clients, templates)

def _validate_routing_json(raw: object, clients: dict[str, dict[str, Any]], legs: set[str],
                           templates: set[str], label: str) -> None:
    try:
        state = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (TypeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise StagingError("archive_corrupt", f"Routing {label} JSON is invalid") from exc
    if not isinstance(state, dict):
        raise StagingError("archive_corrupt", f"Routing {label} must be an object")
    refs: set[str] = set()
    assignments = state.get("client_assignments", {})
    if isinstance(assignments, dict):
        for slots in assignments.values():
            if isinstance(slots, dict):
                refs.update(str(value) for value in slots.values() if value)
    refs.update(str(item.get("template_id")) for rules in _policy_groups(state.get("client_route_policies", {}))
                for item in rules if isinstance(item, dict) and item.get("template_id"))
    defined = {str(item.get("id")) for item in state.get("templates", ()) if isinstance(item, dict) and item.get("id")}
    if not refs.issubset(templates | defined):
        raise StagingError("invalid_reference", f"Routing {label} references an unknown template")
    overrides = state.get("leg_overrides", {})
    if isinstance(overrides, dict) and not set(map(str, overrides)).issubset(legs):
        raise StagingError("invalid_reference", f"Routing {label} references an unknown leg")
    for template in state.get("templates", ()) if isinstance(state.get("templates", ()), list) else ():
        if not isinstance(template, dict):
            continue
        leg_refs = set(map(str, template.get("leg_ids", ()))) if isinstance(template.get("leg_ids", ()), list) else set()
        items = template.get("items", ())
        if isinstance(items, list):
            leg_refs.update(
                str(item["leg_id"])
                for item in items
                if isinstance(item, dict) and item.get("type") == "leg" and item.get("leg_id")
            )
        if not leg_refs.issubset(legs):
            raise StagingError("invalid_reference", f"Routing {label} template references an unknown leg")

def _policy_groups(value: object) -> tuple[list[Any], ...]:
    if not isinstance(value, dict):
        return ()
    return tuple(rules for by_type in value.values() if isinstance(by_type, dict)
                 for rules in by_type.values() if isinstance(rules, list))

def _validate_policy_json(raw: object, clients: dict[str, dict[str, Any]], templates: set[str]) -> None:
    try:
        policies = json.loads(raw, object_pairs_hook=_unique_pairs)
    except (TypeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise StagingError("archive_corrupt", "Route policy JSON is invalid") from exc
    if not isinstance(policies, dict):
        raise StagingError("archive_corrupt", "Route policies must be an object")
    for client_id, by_type in policies.items():
        if client_id not in clients:
            raise StagingError("invalid_reference", "Route policy references an unknown client")
        if not isinstance(by_type, dict):
            continue
        for rules in by_type.values():
            if not isinstance(rules, list):
                continue
            invalid = any(
                isinstance(rule, dict) and rule.get("template_id") and str(rule["template_id"]) not in templates
                for rule in rules
            )
            if invalid:
                raise StagingError("invalid_reference", "Route policy references an unknown template")

def _create_stage(rows: dict[str, tuple[dict[str, Any], ...]]) -> tuple[Any, sqlite3.Connection]:
    temporary = tempfile.TemporaryDirectory(prefix="nh-backup-stage-")
    path = Path(temporary.name) / "stage.sqlite3"
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA ignore_check_constraints=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        for statement in DDL_STATEMENTS:
            conn.execute(statement)
        order = ("providers", "legs", "leg_credentials", "wallet_snapshots", "templates", "template_legs",
                 "template_items", "clients", "client_assignments", "routing_state_meta", "routing_drafts",
                 "routing_versions", "antigravity_settings")
        for table in order:
            for row in rows[table]:
                columns = tuple(row)
                expected = {str(info[1]) for info in conn.execute(f'PRAGMA table_info("{table}")')}
                if set(columns) != expected:
                    raise StagingError("unsupported_schema", "Managed row columns differ from trusted schema")
                quoted = ",".join('"' + name.replace('"', '""') + '"' for name in columns)
                marks = ",".join("?" for _ in columns)
                conn.execute(f'INSERT INTO "{table}" ({quoted}) VALUES ({marks})', tuple(row[name] for name in columns))
        conn.execute("PRAGMA integrity_check")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise StagingError("invalid_fk", "Archive contains a dangling foreign key")
        conn.commit()
        return temporary, conn
    except StagingError:
        conn.close()
        temporary.cleanup()
        raise
    except (sqlite3.Error, KeyError, TypeError, ValueError) as exc:
        conn.close()
        temporary.cleanup()
        code = "invalid_primary_key" if "UNIQUE constraint" in str(exc) else "invalid_check"
        if "FOREIGN KEY" in str(exc).upper():
            code = "invalid_fk"
        raise StagingError(code, "Archive rows violate trusted database constraints") from exc

def stage_archive(source: Path | bytes, *, key: str | bytes | None = None) -> StagedBackup:
    """Inspect and stage all managed rows using only trusted schema DDL."""
    try:
        inspected = inspect_archive(source)
    except ArchiveError as exc:
        raise StagingError(exc.code, str(exc)) from exc
    rows = _decode(inspected.payloads)
    if inspected.manifest.get("requires_same_key") is False:
        payload = inspected.payloads.get("secrets/credentials.json")
        if key is None or payload is None:
            raise StagingError("key_required", "A destination key is required for portable credentials")
        try:
            portable_rows = rekey_secret_transfer(
                {table: list(rows[table]) for table in ("leg_credentials", "clients")},
                payload,
                key=key,
            )
        except (BackupSecretTransferError, TypeError) as exc:
            raise StagingError("key_mismatch", "Portable credentials do not match managed rows") from exc
        rows = {**rows, **{table: tuple(portable_rows[table]) for table in ("leg_credentials", "clients")}}
    else:
        _validate_key(rows, key)
    _validate_semantic_references(rows)
    temporary, conn = _create_stage(rows)
    staged_payloads = dict(inspected.payloads)
    staged_payloads.pop("secrets/credentials.json", None)
    return StagedBackup(inspected.manifest, staged_payloads, rows, inspected.archive_sha256,
                        Path(temporary.name) / "stage.sqlite3", temporary, conn)
