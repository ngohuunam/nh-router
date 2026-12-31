"""[ATOM] L1_persistence/repo_catalog_creds — Leg credentials CRUD, AEAD sealing, reveal audit, and cooldown reset
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, leg_id, cred_id, InvocationContext -> Outputs: dict, str, bool, int
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.crypto_aead import (
    decrypt_secret, encrypt_secret, fingerprint_secret, mask_secret, redact_secrets,
)
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_catalog_legs import _CRED_COLS, get_leg
from app.atoms.L1_persistence.repo_catalog_cred_order import next_credential_sort_order
from app.atoms.L1_persistence.repo_catalog_policy import validate_cred_turn_limit_ceiling_removal
from app.atoms.L1_persistence.repo_catalog_providers import _enum, _ts
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogNotFoundError, CatalogValidationError, bump_catalog_revision, insert_catalog_row,
    one_row, parse_catalog_float, parse_catalog_int, pick_json_field, req_str_field, rows_to_dicts, validate_entity_id,
)
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair, normalize_turn_limit_scope


_CRED_JSON = {"oauth_meta_json": ("oauth_meta", {})}


def _insert_cred_row(conn: sqlite3.Connection, leg_id: str, row: Mapping[str, Any], new_gen: int, ts: float) -> dict[str, Any]:
    insert_catalog_row(conn, "leg_credentials", row, "Credential")
    sql_u = "UPDATE legs SET key_generation = ?, entity_revision = entity_revision + 1, updated_at = ? WHERE id = ?"
    conn.execute(sql_u, (new_gen, ts, leg_id))
    bump_catalog_revision(conn, ts)
    sql = f"SELECT {_CRED_COLS} FROM leg_credentials WHERE id = ?"
    return rows_to_dicts(conn.execute(sql, (row["id"],)), _CRED_JSON)[0]

def _opt_oauth_str(v: Any, k: str) -> str:
    if v is None:
        return ""
    if isinstance(v, bool) or not isinstance(v, str):
        raise CatalogValidationError(f"{k} must be a string")
    return v.strip()

def add_leg_credential(conn: sqlite3.Connection, leg_id: str, data: Mapping[str, Any], *, now: float | None = None) -> dict[str, Any]:
    leg, ts = get_leg(conn, leg_id, include_credentials=False), _ts(now)
    ctype = _enum(data.get("cred_type", "api_key"), "cred_type")
    label, secret = req_str_field(data.get("label"), "label"), req_str_field(data.get("secret"), "secret")
    cid = validate_entity_id(data.get("id"), "id") or f"cred-{secrets.token_hex(6)}"
    new_gen = int(leg["key_generation"]) + 1
    refresh = _opt_oauth_str(data.get("oauth_refresh_token"), "oauth_refresh_token")
    mt, at = normalize_turn_limit_pair(
        data.get("max_requests_per_turn"), data.get("allow_requests_per_turn"),
        has_max="max_requests_per_turn" in data, has_allow="allow_requests_per_turn" in data,
    )
    row = {
        "id": cid, "leg_id": leg_id, "cred_type": ctype, "label": label,
        "secret_ciphertext": encrypt_secret(secret),
        "masked_value": mask_secret(secret) if ctype == "api_key" else "",
        "key_fingerprint": fingerprint_secret(secret), "key_generation": new_gen,
        "oauth_email": _opt_oauth_str(data.get("oauth_email"), "oauth_email"),
        "oauth_refresh_ciphertext": encrypt_secret(refresh) if refresh else "",
        "oauth_expires_at": parse_catalog_float(data.get("oauth_expires_at", 0.0), "oauth_expires_at"),
        "oauth_meta_json": json.dumps(pick_json_field(data, "oauth_meta", {}, dict)),
        "status": _enum(data.get("status", "active"), "status", "cred_status"),
        "cooldown_until": parse_catalog_float(data.get("cooldown_until", 0.0), "cooldown_until"),
        "sort_order": parse_catalog_int(data["sort_order"], "sort_order") if "sort_order" in data
        else next_credential_sort_order(conn, leg_id),
        "max_requests_per_turn": mt, "allow_requests_per_turn": at,
        "turn_limit_scope": normalize_turn_limit_scope(data.get("turn_limit_scope")),
        "created_at": ts,
    }
    return _insert_cred_row(conn, leg_id, row, new_gen, ts)


def clone_leg_credential(
    conn: sqlite3.Connection, leg_id: str, source_cred_id: str, *, label: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    target_leg, ts = get_leg(conn, leg_id, include_credentials=False), _ts(now)
    src = one_row(
        conn,
        "SELECT leg_id, cred_type, label, secret_ciphertext, masked_value, key_fingerprint, "
        "oauth_email, oauth_refresh_ciphertext, oauth_expires_at, oauth_meta_json, sort_order, "
        "max_requests_per_turn, allow_requests_per_turn, turn_limit_scope FROM leg_credentials WHERE id = ?",
        (source_cred_id,),
        f"Credential not found: {source_cred_id}",
    )
    src_leg = get_leg(conn, src["leg_id"], include_credentials=False)
    if src_leg["provider_id"] != target_leg["provider_id"]:
        raise CatalogValidationError("Source credential must belong to the same provider")
    new_gen = int(target_leg["key_generation"]) + 1
    row = {
        "id": f"cred-{secrets.token_hex(6)}", "leg_id": leg_id, "cred_type": src["cred_type"],
        "label": req_str_field(label, "label") if label is not None else src["label"],
        "secret_ciphertext": src["secret_ciphertext"], "masked_value": src["masked_value"],
        "key_fingerprint": src["key_fingerprint"], "key_generation": new_gen,
        "oauth_email": src["oauth_email"], "oauth_refresh_ciphertext": src["oauth_refresh_ciphertext"],
        "oauth_expires_at": src["oauth_expires_at"], "oauth_meta_json": src.get("oauth_meta_json") or "{}",
        "status": "active", "cooldown_until": 0.0,
        "sort_order": next_credential_sort_order(conn, leg_id), "max_requests_per_turn": src["max_requests_per_turn"],
        "allow_requests_per_turn": src["allow_requests_per_turn"],
        "turn_limit_scope": src.get("turn_limit_scope") or "turn", "created_at": ts,
    }
    return _insert_cred_row(conn, leg_id, row, new_gen, ts)


def update_leg_credential(
    conn: sqlite3.Connection, cred_id: str, patch: Mapping[str, Any], *, now: float | None = None,
) -> dict[str, Any]:
    cur = one_row(
        conn,
        "SELECT id, leg_id, label, status, sort_order, max_requests_per_turn, allow_requests_per_turn, "
        "turn_limit_scope FROM leg_credentials WHERE id = ?",
        (cred_id,), f"Credential not found: {cred_id}",
    )
    sets: list[str] = []
    args: list[Any] = []
    if "label" in patch:
        sets.append("label = ?")
        args.append(req_str_field(patch["label"], "label"))
    if "status" in patch:
        st = _enum(patch["status"], "status", "cred_status")
        sets.append("status = ?")
        args.append(st)
        if st == "active":
            sets.extend(["last_error = ?", "cooldown_until = ?"])
            args.extend(["", 0.0])
    if "sort_order" in patch:
        sets.append("sort_order = ?")
        args.append(parse_catalog_int(patch["sort_order"], "sort_order"))
    if "oauth_meta" in patch or "oauth_meta_json" in patch:
        sets.append("oauth_meta_json = ?")
        args.append(json.dumps(pick_json_field(patch, "oauth_meta", {}, dict)))
    if "turn_limit_scope" in patch:
        sets.append("turn_limit_scope = ?")
        args.append(normalize_turn_limit_scope(patch["turn_limit_scope"], default=None))
    if "max_requests_per_turn" in patch or "allow_requests_per_turn" in patch:
        mt, at = normalize_turn_limit_pair(
            patch.get("max_requests_per_turn"), patch.get("allow_requests_per_turn"),
            has_max="max_requests_per_turn" in patch, has_allow="allow_requests_per_turn" in patch,
            cur_max=cur.get("max_requests_per_turn"), cur_allow=cur.get("allow_requests_per_turn"),
        )
        if mt is None or mt <= 0:
            validate_cred_turn_limit_ceiling_removal(conn, str(cur["leg_id"]), cred_id)
        sets.extend(["max_requests_per_turn = ?", "allow_requests_per_turn = ?"])
        args.extend([mt, at])
    if patch and not sets:
        raise CatalogValidationError("No supported updatable fields provided")
    if sets:
        ts = _ts(now)
        conn.execute(f"UPDATE leg_credentials SET {', '.join(sets)} WHERE id = ?", [*args, cred_id])
        conn.execute("UPDATE legs SET entity_revision = entity_revision + 1, updated_at = ? WHERE id = ?", (ts, cur["leg_id"]))
        bump_catalog_revision(conn, ts)
    return rows_to_dicts(conn.execute(f"SELECT {_CRED_COLS} FROM leg_credentials WHERE id = ?", (cred_id,)), _CRED_JSON)[0]

def clone_leg_credentials_from_leg(
    conn: sqlite3.Connection, target_leg_id: str, source_leg_id: str, *, now: float | None = None,
) -> list[dict[str, Any]]:
    tgt, src = get_leg(conn, target_leg_id, include_credentials=False), get_leg(conn, source_leg_id, include_credentials=False)
    if src["provider_id"] != tgt["provider_id"]:
        raise CatalogValidationError("Source leg must belong to the same provider")
    sql = "SELECT id FROM leg_credentials WHERE leg_id = ? ORDER BY sort_order ASC, created_at ASC, rowid ASC, id ASC"
    return [clone_leg_credential(conn, target_leg_id, str(r[0]), now=now) for r in conn.execute(sql, (source_leg_id,)).fetchall()]

def get_credential_secret_for_runtime(conn: sqlite3.Connection, cred_id: str) -> tuple[dict[str, Any], str]:
    sql = f"SELECT {_CRED_COLS}, secret_ciphertext FROM leg_credentials WHERE id = ?"
    row = one_row(conn, sql, (cred_id,), f"Credential not found: {cred_id}", _CRED_JSON)
    return row, decrypt_secret(row.pop("secret_ciphertext"))


def update_credential_status(
    conn: sqlite3.Connection, cred_id: str, *, status: str | None = None, cooldown_until: float | None = None,
    last_error: str | None = None, expected_key_generation: int | None = None, last_used_at: float | None = None,
    inc_requests: int = 0, now: float | None = None,
) -> bool:
    r = conn.execute("SELECT key_generation FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
    if r is None:
        raise CatalogNotFoundError(f"Credential not found: {cred_id}")
    if expected_key_generation is not None and int(r[0]) != int(expected_key_generation):
        return False
    sets, args = [], []
    updates = (
        ("status", _enum(status, "status", "cred_status") if status is not None else None),
        ("cooldown_until", parse_catalog_float(cooldown_until, "cooldown_until") if cooldown_until is not None else None),
        ("last_error", redact_secrets(str(last_error)) if last_error is not None else None),
        ("last_used_at", parse_catalog_float(last_used_at, "last_used_at") if last_used_at is not None else None),
    )
    for col, val in updates:
        if val is not None:
            sets.append(f"{col} = ?")
            args.append(val)
    if inc_requests:
        sets.append("total_requests = total_requests + ?")
        args.append(int(inc_requests))
    if sets:
        conn.execute(f"UPDATE leg_credentials SET {', '.join(sets)} WHERE id = ?", [*args, cred_id])
        if status is not None or cooldown_until is not None:
            bump_catalog_revision(conn, _ts(now))
    return True


def delete_leg_credential(conn: sqlite3.Connection, cred_id: str, *, now: float | None = None) -> None:
    r = conn.execute("SELECT leg_id FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
    if r is None:
        raise CatalogNotFoundError(f"Credential not found: {cred_id}")
    validate_cred_turn_limit_ceiling_removal(conn, str(r[0]), cred_id)
    ts = _ts(now)
    conn.execute("DELETE FROM leg_credentials WHERE id = ?", (cred_id,))
    conn.execute(
        "UPDATE legs SET key_generation = key_generation + 1, entity_revision = entity_revision + 1, updated_at = ? WHERE id = ?",
        (ts, r[0]),
    )
    bump_catalog_revision(conn, ts)


def reveal_api_key(
    conn: sqlite3.Connection, ctx: InvocationContext, cred_id: str, *, confirmed: bool = False, now: float | None = None,
) -> str:
    require_permission(ctx, Permission.KEY_REVEAL)
    if confirmed is not True:
        raise CatalogValidationError("Reveal confirmation required")
    r = conn.execute("SELECT leg_id, cred_type, secret_ciphertext FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
    if r is None:
        raise CatalogNotFoundError(f"Credential not found: {cred_id}")
    if r[1] != "api_key":
        raise CatalogValidationError("Only api_key credentials can be revealed")
    secret = decrypt_secret(r[2])
    conn.execute(
        "INSERT INTO key_reveal_logs (cred_id, leg_id, actor, confirmed, revealed_at) VALUES (?, ?, ?, 1, ?)",
        (cred_id, r[0], ctx.actor_id, _ts(now)),
    )
    return secret


def clean_expired_cooldowns(conn: sqlite3.Connection, now: float | None = None) -> int:
    ts = _ts(now)
    c1 = conn.execute(
        "UPDATE leg_credentials SET status = 'active', cooldown_until = 0.0, last_error = '' "
        "WHERE status = 'cooldown' AND cooldown_until > 0 AND cooldown_until <= ?", (ts,),
    ).rowcount
    c2 = conn.execute(
        "UPDATE providers SET quota_exhausted_until = 0.0, updated_at = ? "
        "WHERE quota_exhausted_until > 0 AND quota_exhausted_until <= ?", (ts, ts),
    ).rowcount
    total = int(c1 or 0) + int(c2 or 0)
    if total > 0:
        bump_catalog_revision(conn, ts)
    return total
