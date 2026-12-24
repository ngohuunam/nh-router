"""[ATOM] L1_persistence/backup_journal — Persist bounded restore lifecycle markers atomically
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: Path, journal metadata -> Outputs: validated journal record
"""
from __future__ import annotations

import json
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any

MAX_JOURNAL_BYTES = 65536
JOURNAL_STATES = frozenset({"prepared", "applying", "committed", "recovery_required"})


class JournalError(ValueError):
    """Journal is malformed, unsafe, or could not be persisted."""


def _validate(record: object) -> dict[str, Any]:
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise JournalError("Backup journal format is invalid")
    required = {"version", "operation_id", "archive_sha256", "target_revision", "principal_id", "updated_at", "state"}
    allowed = required | {"recovery_reason", "recovery_archive"}
    if not required.issubset(record) or not set(record).issubset(allowed):
        raise JournalError("Backup journal fields or state are invalid")
    if not isinstance(record["state"], str) or record["state"] not in JOURNAL_STATES:
        raise JournalError("Backup journal fields or state are invalid")
    for field in ("operation_id", "archive_sha256", "target_revision", "principal_id"):
        value = record[field]
        if not isinstance(value, str) or not value or len(value) > 256 or any(ord(c) < 32 for c in value):
            raise JournalError("Backup journal metadata is invalid")
    if "recovery_archive" in record:
        name = record["recovery_archive"]
        if (not isinstance(name, str) or not name.startswith("backup-recovery-")
                or Path(name).name != name or len(name) > 240):
            raise JournalError("Backup journal recovery reference is invalid")
    if (not isinstance(record["updated_at"], (int, float)) or isinstance(record["updated_at"], bool)
            or not math.isfinite(record["updated_at"])):
        raise JournalError("Backup journal timestamp is invalid")
    return dict(record)


def read_journal(path: Path) -> dict[str, Any] | None:
    try:
        if not path.exists():
            return None
        if path.stat().st_size > MAX_JOURNAL_BYTES:
            raise JournalError("Backup journal exceeds size limit")
        return _validate(json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs))
    except JournalError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise JournalError("Backup journal cannot be read") from exc


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate journal key")
        result[key] = value
    return result


def write_journal(path: Path, record: dict[str, Any]) -> None:
    checked = _validate(record)
    raw = json.dumps(checked, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_JOURNAL_BYTES:
        raise JournalError("Backup journal exceeds size limit")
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
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise JournalError("Backup journal could not be persisted") from exc


def mark_recovery_required(path: Path, reason: str) -> None:
    current = read_journal(path)
    if current is None:
        raise JournalError("Cannot mark missing backup journal for recovery")
    safe_reason = reason if reason in {"db_commit_uncertain", "sidecar_replace_uncertain", "startup_recovery"} else "startup_recovery"
    write_journal(path, {**current, "state": "recovery_required", "updated_at": time.time(),
                         "recovery_reason": safe_reason})
