"""[ATOM] L1_persistence/backup_snapshot — Read-only logical DB and sidecar backup exporter
Layer: L1_persistence
CLI: none | Tool: none
Tx: owner | Inputs: DbPath, Path -> Outputs: BackupSnapshot or ZIP bytes
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import app
from app.atoms.L0_foundation.backup_archive import encode_archive
from app.atoms.L0_foundation.backup_secret_transfer import encode_secret_transfer
from app.atoms.L1_persistence.schema_statements import DDL_STATEMENTS
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction
from app.config import get_settings

MANAGED_TABLES = (
    "providers", "legs", "leg_credentials", "wallet_snapshots", "templates",
    "template_legs", "template_items", "clients", "client_assignments",
    "routing_state_meta", "routing_drafts", "routing_versions",
    "antigravity_settings",
)
_SIDECARS = ("ui_users.json", "tray_config.json")
_DEFAULT_UI_USERS = b'{"version":1,"users":[],"client_owners":{}}'
_LOG_MARKERS = frozenset({
    "sessions", "request_logs", "request_attempts", "log_tags",
    "diagnostic_events", "system_events", "key_reveal_logs", "schema_migrations",
})

class BackupSnapshotError(ValueError):
    """Stable error raised when a clean backup snapshot cannot be produced."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code

@dataclass(frozen=True, slots=True)
class BackupSnapshot:
    payloads: dict[str, bytes]
    schema_fingerprint: str
    sidecar_hashes: dict[str, str]
    coverage: dict[str, str]

def _json_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise BackupSnapshotError("sidecar_corrupt", "Duplicate JSON object key")
        result[key] = value
    return result

def _reject_constant(_: str) -> None:
    raise BackupSnapshotError("sidecar_corrupt", "Non-finite JSON number")

def _parse_json(raw: bytes, *, label: str) -> object:
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_json_pairs, parse_constant=_reject_constant)
    except BackupSnapshotError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise BackupSnapshotError("sidecar_corrupt", f"Invalid JSON in {label}") from exc

def _valid_text(value: object, *, field: str, max_len: int) -> str:
    if not isinstance(value, str) or not value or len(value) > max_len:
        raise BackupSnapshotError("sidecar_corrupt", f"Invalid {field}")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in value):
        raise BackupSnapshotError("sidecar_corrupt", f"Invalid {field}")
    return value

def _validate_ui_users(value: object) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {"version", "users", "client_owners"}:
        raise BackupSnapshotError("sidecar_corrupt", "ui_users.json shape is invalid")
    if value["version"] != 1 or not isinstance(value["users"], list) or not isinstance(value["client_owners"], dict):
        raise BackupSnapshotError("sidecar_corrupt", "ui_users.json types are invalid")
    users: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in value["users"]:
        if not isinstance(item, dict) or set(item) != {"id", "name"}:
            raise BackupSnapshotError("sidecar_corrupt", "ui_users.json user entry is invalid")
        uid = _valid_text(item["id"], field="user id", max_len=48).lower()
        name = _valid_text(item["name"], field="user name", max_len=64)
        if uid == "all" or uid in seen or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for char in uid):
            raise BackupSnapshotError("sidecar_corrupt", "ui_users.json user id is invalid")
        seen.add(uid)
        users.append({"id": uid, "name": name})
    owners: dict[str, str] = {}
    for client_id, uid in value["client_owners"].items():
        cid = _valid_text(client_id, field="client_id", max_len=128)
        owner = _valid_text(uid, field="client owner", max_len=48).lower()
        if owner not in seen:
            raise BackupSnapshotError("sidecar_corrupt", "ui_users.json owner references unknown user")
        owners[cid] = owner
    return {"version": 1, "users": users, "client_owners": owners}

def _validate_tray(value: object) -> dict[str, Any]:
    fields = {"host", "port", "bridge_log_level", "allow_loopback_upstream", "auto_start", "tailnet_host"}
    if not isinstance(value, dict) or set(value) != fields:
        raise BackupSnapshotError("sidecar_corrupt", "tray_config.json shape is invalid")
    if not isinstance(value["port"], int) or isinstance(value["port"], bool) or not 1 <= value["port"] <= 65535:
        raise BackupSnapshotError("sidecar_corrupt", "tray_config.json port is invalid")
    host = _valid_text(value["host"], field="host", max_len=255)
    level = _valid_text(value["bridge_log_level"], field="bridge_log_level", max_len=16).upper()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise BackupSnapshotError("sidecar_corrupt", "tray_config.json log level is invalid")
    for field in ("allow_loopback_upstream", "auto_start"):
        if not isinstance(value[field], bool):
            raise BackupSnapshotError("sidecar_corrupt", f"tray_config.json {field} is invalid")
    tailnet = value["tailnet_host"]
    if not isinstance(tailnet, str) or len(tailnet) > 255 or any(char.isspace() or char in "/:" for char in tailnet):
        raise BackupSnapshotError("sidecar_corrupt", "tray_config.json tailnet_host is invalid")
    return {"host": host, "port": value["port"], "bridge_log_level": level,
            "allow_loopback_upstream": value["allow_loopback_upstream"],
            "auto_start": value["auto_start"], "tailnet_host": tailnet}

def _read_sidecars(data_dir: Path) -> tuple[dict[str, bytes], dict[str, str]]:
    payloads: dict[str, bytes] = {}
    hashes: dict[str, str] = {}
    for filename in _SIDECARS:
        path = data_dir / filename
        if not path.is_file():
            if path.exists():
                raise BackupSnapshotError("sidecar_corrupt", f"Managed sidecar is not a regular file: {filename}")
            if filename == "ui_users.json":
                clean = _DEFAULT_UI_USERS
            else:
                settings = get_settings()
                clean = json.dumps({
                    "host": settings.host, "port": settings.port,
                    "bridge_log_level": settings.bridge_log_level,
                    "allow_loopback_upstream": settings.allow_loopback_upstream,
                    "auto_start": True, "tailnet_host": "",
                }, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
            payloads[f"sidecars/{filename}"] = clean
            hashes[filename] = "missing"
            continue
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise BackupSnapshotError("sidecar_corrupt", f"Could not read managed sidecar: {filename}") from exc
        parsed = _parse_json(raw, label=filename)
        normalized = _validate_ui_users(parsed) if filename == "ui_users.json" else _validate_tray(parsed)
        try:
            clean = json.dumps(normalized, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise BackupSnapshotError("sidecar_corrupt", f"Could not encode managed sidecar: {filename}") from exc
        payloads[f"sidecars/{filename}"] = clean
        hashes[filename] = hashlib.sha256(raw).hexdigest()
    return payloads, hashes

def _trusted_columns() -> dict[str, frozenset[str]]:
    known: dict[str, frozenset[str]] = {}
    for statement in DDL_STATEMENTS:
        head, sep, body = statement.partition("(")
        if not sep or not head.lstrip().startswith("CREATE TABLE IF NOT EXISTS "):
            continue
        table = head.strip().split()[-1]
        columns = set()
        depth = 0
        start = 0
        segments = []
        for index, char in enumerate(body):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            elif char == "," and depth == 0:
                segments.append(body[start:index])
                start = index + 1
        segments.append(body[start:].rsplit(")", 1)[0])
        for segment in segments:
            bits = segment.strip().split()
            if bits and bits[0].lower() not in {"primary", "foreign", "check", "unique", "constraint"}:
                columns.add(bits[0].strip('"`[]'))
        known[table] = frozenset(columns)
    return known

_TRUSTED_COLUMNS = _trusted_columns()

def _read_db(db_path: DbPath) -> tuple[dict[str, bytes], str]:
    payloads: dict[str, bytes] = {}
    fingerprint_parts: list[str] = []
    with read_transaction(db_path) as conn:
        for table in MANAGED_TABLES:
            table_row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if table_row is None:
                raise BackupSnapshotError("schema_missing", f"Managed table is missing: {table}")
            columns = [str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
            expected = _TRUSTED_COLUMNS.get(table, frozenset())
            if expected and set(columns) != set(expected):
                unknown = sorted(set(columns) - set(expected))
                code = "schema_unknown_column" if unknown else "schema_missing"
                raise BackupSnapshotError(code, f"Managed schema mismatch: {table}")
            fingerprint_parts.append(f"{table}:{','.join(columns)}")
            rows = conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall()
            values = [dict(row) for row in rows]
            try:
                payloads[f"db/{table}.json"] = json.dumps(
                    values, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                ).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise BackupSnapshotError("snapshot_corrupt", f"Could not encode table: {table}") from exc
    fingerprint = "sha256:" + hashlib.sha256("\n".join(fingerprint_parts).encode("utf-8")).hexdigest()
    return payloads, fingerprint

def collect_backup_snapshot(db_path: DbPath | None = None, data_dir: Path | None = None) -> BackupSnapshot:
    """Collect managed rows and sidecars without mutating source state."""
    settings = get_settings()
    target_db = db_path if db_path is not None else settings.db_path
    target_dir = Path(data_dir) if data_dir is not None else settings.data_dir
    before_payloads, before_hashes = _read_sidecars(target_dir)
    db_payloads, fingerprint = _read_db(target_db)
    after_payloads, after_hashes = _read_sidecars(target_dir)
    if before_hashes != after_hashes:
        raise BackupSnapshotError("sidecar_changed", "Managed sidecar changed during snapshot")
    payloads = {**db_payloads, **before_payloads}
    if any(marker.encode("utf-8") in raw for raw in payloads.values() for marker in _LOG_MARKERS):
        raise BackupSnapshotError("snapshot_corrupt", "Log marker found in managed backup payload")
    return BackupSnapshot(payloads, fingerprint, before_hashes, {"server": "complete", "browser": "absent"})

def export_backup(
    db_path: DbPath | None = None, data_dir: Path | None = None, *, producer_version: str | None = None,
    portable: bool = False, key: str | bytes | None = None,
) -> bytes:
    """Return a bounded ZIP JSON archive after the read transaction has closed."""
    snapshot = collect_backup_snapshot(db_path, data_dir)
    payloads = dict(snapshot.payloads)
    if portable:
        rows = {
            table: json.loads(payloads[f"db/{table}.json"])
            for table in ("leg_credentials", "clients")
        }
        payloads["secrets/credentials.json"] = encode_secret_transfer(rows, key=key)
    return encode_archive(
        payloads,
        producer_version=producer_version or app.__version__,
        schema_fingerprint=snapshot.schema_fingerprint,
        coverage=snapshot.coverage,
        requires_same_key=not portable,
    )
