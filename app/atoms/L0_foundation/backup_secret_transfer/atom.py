"""[ATOM] L0_foundation/backup_secret_transfer — Validate and rekey portable backup secrets
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: managed rows, bytes, optional key -> Outputs: JSON bytes or rekeyed rows
"""
from __future__ import annotations

import json
from typing import Any

from app.atoms.L0_foundation.crypto_aead import CryptoError, decrypt_secret, encrypt_secret

_FIELDS = (("leg_credentials", "secret_ciphertext", True),
           ("leg_credentials", "oauth_refresh_ciphertext", False),
           ("clients", "token_ciphertext", True))


class BackupSecretTransferError(ValueError):
    """Safe error for malformed portable secret mappings."""


def _pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for name, value in pairs:
        if name in result:
            raise BackupSecretTransferError("Duplicate JSON object key")
        result[name] = value
    return result


def _locations(rows: dict[str, Any]) -> dict[tuple[str, str, str], str]:
    if not isinstance(rows, dict):
        raise BackupSecretTransferError("Managed rows are invalid")
    locations = {}
    for table, column, required in _FIELDS:
        items = rows.get(table)
        if not isinstance(items, (list, tuple)):
            raise BackupSecretTransferError("Managed rows are invalid")
        seen = set()
        for row in items:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
                raise BackupSecretTransferError("Managed row identity is invalid")
            identity = (table, row["id"], column)
            if identity in seen:
                raise BackupSecretTransferError("Managed row identity is duplicated")
            seen.add(identity)
            value = row.get(column)
            if value is None and not required:
                continue
            if not isinstance(value, str) or (required and not value):
                raise BackupSecretTransferError("Encrypted field is invalid")
            if value:
                locations[identity] = value
    return locations


def encode_secret_transfer(rows: dict, *, key: str | bytes | None = None) -> bytes:
    """Return plaintext allowlisted secrets for immediate archive encoding."""
    locations = _locations(rows)
    entries = []
    try:
        for (table, row_id, column), ciphertext in sorted(locations.items()):
            entries.append({"table": table, "id": row_id, "column": column,
                            "value": decrypt_secret(ciphertext, key=key)})
    except (CryptoError, TypeError, UnicodeError) as exc:
        raise BackupSecretTransferError("Could not decode managed credential") from exc
    return json.dumps({"version": 1, "entries": entries}, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode("utf-8")


def rekey_secret_transfer(rows: dict, payload: bytes, *, key: str | bytes | None = None) -> dict:
    """Verify exact secret locations, then encrypt values under the destination key."""
    locations = _locations(rows)
    try:
        transfer = json.loads(payload.decode("utf-8"), object_pairs_hook=_pairs)
    except BackupSecretTransferError:
        raise
    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise BackupSecretTransferError("Portable credential payload is invalid") from exc
    if not isinstance(transfer, dict) or set(transfer) != {"version", "entries"} or transfer["version"] != 1:
        raise BackupSecretTransferError("Portable credential payload is invalid")
    entries = transfer["entries"]
    if not isinstance(entries, list):
        raise BackupSecretTransferError("Portable credential entries are invalid")
    values = {}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"table", "id", "column", "value"}:
            raise BackupSecretTransferError("Portable credential entry is invalid")
        identity = (entry["table"], entry["id"], entry["column"])
        value = entry["value"]
        if identity not in locations or identity in values or not isinstance(value, str) or not value:
            raise BackupSecretTransferError("Portable credential mapping does not match managed rows")
        values[identity] = value
    if set(values) != set(locations):
        raise BackupSecretTransferError("Portable credential mapping does not match managed rows")
    result = {table: [dict(row) for row in rows[table]] for table, _, _ in _FIELDS}
    try:
        for table, row_id, column in locations:
            target = next(row for row in result[table] if row["id"] == row_id)
            target[column] = encrypt_secret(values[(table, row_id, column)], key=key)
    except (CryptoError, TypeError, StopIteration) as exc:
        raise BackupSecretTransferError("Could not re-encrypt managed credential") from exc
    return {**rows, **result}
