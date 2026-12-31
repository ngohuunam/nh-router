"""[ATOM] L1_persistence/repo_catalog_clients — Client CRUD, RBAC token decryption, rotation, and catalog facade
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping, InvocationContext -> Outputs: dict, list | None
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.crypto_aead import (
    CryptoError,
    decrypt_secret,
    encrypt_secret,
    hash_token,
    mask_secret,
)
from app.atoms.L0_foundation.principal_auth import (
    InvocationContext,
    Permission,
    has_permission,
    require_permission,
)
from app.atoms.L1_persistence.repo_catalog_providers import _ts
from app.atoms.L1_persistence.repo_routing_snapshot import get_route_policies, replace_route_policies
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError,
    CatalogNotFoundError,
    CatalogRepoError,
    CatalogValidationError,
    apply_catalog_patch,
    bump_catalog_revision,
    insert_catalog_row,
    next_slug,
    one_row,
    parse_catalog_bool,
    req_str_field,
    rows_to_dicts,
    validate_entity_id,
)

_REQ_TYPES = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")
_UNUSED_ALLOWED = ("VISION", "IMAGE", "VIDEO")
_CLIENT_COLUMNS = (
    "id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, "
    "unused_capabilities_json, created_at, updated_at"
)


def _normalize_unused(raw: Any) -> list[str]:
    """Validate the explicit "client does not use this type" waiver."""
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise CatalogValidationError("unused_capabilities must be a list")
    out: list[str] = []
    for value in raw:
        if not isinstance(value, str) or value not in _UNUSED_ALLOWED:
            raise CatalogValidationError("unused_capabilities must contain only VISION, IMAGE, VIDEO")
        if value not in out:
            out.append(value)
    return out


def _client_assigns(conn: sqlite3.Connection, cid: str | None = None) -> dict[str, dict[str, str | None]]:
    out: dict[str, dict[str, str | None]] = {}
    sql = "SELECT client_id, request_type, template_id FROM client_assignments"
    if cid:
        sql += " WHERE client_id = ?"
    rows = conn.execute(sql, (cid,) if cid else ()).fetchall()
    for clid, rt, tid in rows:
        out.setdefault(clid, {k: None for k in _REQ_TYPES})[rt] = tid
    return out


def _can_read_tokens(ctx: InvocationContext | None) -> bool:
    if ctx is None:
        return False
    if has_permission(ctx, Permission.CLIENTS_READ_TOKENS):
        return True
    if has_permission(ctx, Permission.CLIENTS_READ_MASKED):
        return False
    require_permission(ctx, Permission.CLIENTS_READ_TOKENS)
    return False


def _fmt_client(r: dict[str, Any], assigns: dict[str, str | None], dec: bool) -> dict[str, Any]:
    ct = r.pop("token_ciphertext", "")
    r.pop("token_hash", None)
    try:
        r["token"] = decrypt_secret(ct) if (dec and ct) else ""
    except CryptoError as exc:
        raise CatalogRepoError(str(exc)) from exc
    r["assignments"] = assigns
    r["unused_capabilities"] = _normalize_unused(json.loads(r.pop("unused_capabilities_json", "[]") or "[]"))
    return r


def list_clients(conn: sqlite3.Connection, ctx: InvocationContext | None = None) -> list[dict[str, Any]]:
    dec = _can_read_tokens(ctx)
    amap = _client_assigns(conn)
    rows = rows_to_dicts(
        conn.execute(f"SELECT {_CLIENT_COLUMNS} FROM clients ORDER BY is_internal DESC, name ASC, id ASC"),
        bools=("enabled", "is_internal"),
    )
    return [_fmt_client(r, amap.get(r["id"], {k: None for k in _REQ_TYPES}), dec) for r in rows]


def get_client(conn: sqlite3.Connection, client_id: str, ctx: InvocationContext | None = None) -> dict[str, Any]:
    row = one_row(
        conn,
        f"SELECT {_CLIENT_COLUMNS} FROM clients WHERE id = ?",
        (client_id,),
        f"Client not found: {client_id}",
        bools=("enabled", "is_internal"),
    )
    assigns = _client_assigns(conn, client_id).get(client_id, {k: None for k in _REQ_TYPES})
    return _fmt_client(row, assigns, _can_read_tokens(ctx))


def create_client(conn: sqlite3.Connection, data: Mapping[str, Any], *, now: float | None = None) -> dict[str, Any]:
    ts = _ts(now)
    name = req_str_field(data.get("name"), "name")
    tpl_id = req_str_field(data.get("text_tool_template") or data.get("template_id"), "text_tool_template")
    if not conn.execute("SELECT 1 FROM templates WHERE id = ?", (tpl_id,)).fetchone():
        raise CatalogNotFoundError(f"Template not found: {tpl_id}")
    cid = validate_entity_id(data.get("id"), "id") or next_slug(conn, "clients", "cli", name)
    raw_tok = f"sk-client-{secrets.token_urlsafe(24)}"
    row = {
        "id": cid,
        "name": name,
        "token_hash": hash_token(raw_tok),
        "token_ciphertext": encrypt_secret(raw_tok),
        "token_masked": mask_secret(raw_tok),
        "enabled": 1 if parse_catalog_bool(data.get("enabled", True), "enabled") else 0,
        "is_internal": 0,
        "unused_capabilities_json": json.dumps(_normalize_unused(data.get("unused_capabilities"))),
        "created_at": ts,
        "updated_at": ts,
    }
    insert_catalog_row(conn, "clients", row, "Client")
    conn.execute(
        "INSERT INTO client_assignments (client_id, request_type, template_id) VALUES (?, 'TEXT_TOOL', ?)",
        (cid, tpl_id),
    )
    bump_catalog_revision(conn, ts)
    return {**get_client(conn, cid), "token": raw_tok}


def update_client(
    conn: sqlite3.Connection,
    client_id: str,
    patch: Mapping[str, Any],
    *,
    now: float | None = None,
) -> dict[str, Any]:
    cur, ts = get_client(conn, client_id), _ts(now)
    sets: list[str] = []
    args: list[Any] = []
    if "enabled" in patch:
        en = parse_catalog_bool(patch["enabled"], "enabled")
        if cur["is_internal"] and not en:
            raise CatalogConflictError("Cannot disable internal client")
        sets.append("enabled = ?")
        args.append(1 if en else 0)
    if "name" in patch:
        new_name = req_str_field(patch["name"], "name")
        if cur["is_internal"] and new_name != cur["name"]:
            raise CatalogConflictError("Cannot rename internal client")
        sets.append("name = ?")
        args.append(new_name)
    if "unused_capabilities" in patch:
        sets.append("unused_capabilities_json = ?")
        args.append(json.dumps(_normalize_unused(patch["unused_capabilities"])))
    apply_catalog_patch(conn, "clients", sets, args, client_id, ts, "Client")
    return get_client(conn, client_id)


def rotate_client_token(
    conn: sqlite3.Connection,
    client_id: str,
    *,
    new_token: str | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    cur, ts = get_client(conn, client_id), _ts(now)
    if not cur["enabled"]:
        raise CatalogConflictError(f"Cannot rotate token for disabled client {client_id}")
    if new_token is not None:
        if not isinstance(new_token, str):
            raise CatalogValidationError("new_token must be a string")
        tok = new_token.strip()
        if len(tok) < 16 or any(ord(c) <= 0x20 or ord(c) >= 0x7F for c in tok):
            raise CatalogValidationError("new_token must be at least 16 printable non-whitespace ASCII characters")
        raw_tok = tok
    else:
        raw_tok = f"sk-client-{secrets.token_urlsafe(24)}"
    try:
        conn.execute(
            "UPDATE clients SET token_hash = ?, token_ciphertext = ?, token_masked = ?, updated_at = ? WHERE id = ?",
            (hash_token(raw_tok), encrypt_secret(raw_tok), mask_secret(raw_tok), ts, client_id),
        )
    except sqlite3.IntegrityError as exc:
        raise CatalogConflictError(f"Client token conflict: {exc}") from exc
    bump_catalog_revision(conn, ts)
    return {**get_client(conn, client_id), "token": raw_tok}


def delete_client(conn: sqlite3.Connection, client_id: str, *, now: float | None = None) -> None:
    cur = get_client(conn, client_id)
    if cur["is_internal"] or cur["enabled"]:
        raise CatalogConflictError(f"Cannot delete active or internal client {client_id}")
    policies = get_route_policies(conn)
    if client_id in policies:
        del policies[client_id]
        replace_route_policies(conn, policies)
    conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    bump_catalog_revision(conn, _ts(now))
