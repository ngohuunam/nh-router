"""[ATOM] L1_persistence/repo_antigravity_settings — Singleton Antigravity sync settings CRUD and leg antigravity_config validation
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping -> Outputs: dict
"""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import time
from collections.abc import Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.crypto_aead import decrypt_secret, encrypt_secret, hash_token, mask_secret
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogNotFoundError, CatalogValidationError, bump_catalog_revision, one_row, parse_catalog_bool, req_str_field,
)

DEFAULT_AGY_CLIENT_ID = "cli-antigravity-byom"
DEFAULT_AGY_CLIENT_NAME = "Antigravity BYOM"
DEFAULT_PREFERRED_CLOUDCODE_URL = "https://daily-cloudcode-pa.googleapis.com"
_VALID_ROLES = frozenset({"orchestrator", "executor"})
_VALID_EFFORTS = frozenset({"minimal", "low", "medium", "high", "xhigh"})
_RE_AGY_ALIAS = re.compile(r"^[a-z0-9][a-z0-9._-]{0,95}$")
_ALLOWED_CLOUDCODE_URLS = frozenset({"https://daily-cloudcode-pa.googleapis.com", "https://cloudcode-pa.googleapis.com"})
_SETTINGS_COLS = (
    "id, enabled, client_id, unlock_orchestrator, model_prefix, cli_settings_path, "
    "ide_settings_path, preferred_cloudcode_url, updated_at"
)


def _ts(now: float | None) -> float:
    return time.time() if now is None else float(now)


def slugify_antigravity_alias(raw: str) -> str:
    txt = re.sub(r"[^a-z0-9._-]+", "-", str(raw or "").strip().lower()).strip("._-")
    if not txt or not txt[0].isalnum():
        return f"model-{abs(hash(raw)) % 100000}"
    return txt[:96]


def normalize_antigravity_config(raw: Any, *, fallback_model_id: str = "") -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CatalogValidationError(f"Invalid antigravity_config JSON: {exc}") from exc
    if not isinstance(raw, Mapping):
        raise CatalogValidationError("antigravity_config must be an object")
    if not raw:
        return {}
    enabled = parse_catalog_bool(raw.get("enabled", False), "antigravity_config.enabled")
    raw_alias = raw.get("alias")
    if raw_alias is None or str(raw_alias).strip() == "":
        alias = slugify_antigravity_alias(fallback_model_id) if (enabled and fallback_model_id) else ""
    else:
        if isinstance(raw_alias, bool) or not isinstance(raw_alias, str):
            raise CatalogValidationError("antigravity_config.alias must be a string")
        alias = raw_alias.strip().lower()
        if not _RE_AGY_ALIAS.fullmatch(alias):
            raise CatalogValidationError("antigravity_config.alias must match ^[a-z0-9][a-z0-9._-]{0,95}$")
    if enabled and not alias:
        raise CatalogValidationError("antigravity_config.alias is required when Antigravity export is enabled")
    disp = str(raw.get("display_name") or "").strip()
    raw_roles = raw.get("roles", ["orchestrator", "executor"])
    if isinstance(raw_roles, (str, bytes)) or not isinstance(raw_roles, Sequence):
        raise CatalogValidationError("antigravity_config.roles must be a list")
    roles: list[str] = []
    for r in raw_roles:
        rs = str(r or "").strip().lower()
        if rs not in _VALID_ROLES:
            raise CatalogValidationError(f"Invalid antigravity_config.roles item: {r!r}")
        if rs not in roles:
            roles.append(rs)
    raw_efforts = raw.get("thinking_efforts", [])
    if isinstance(raw_efforts, (str, bytes)) or not isinstance(raw_efforts, Sequence):
        raise CatalogValidationError("antigravity_config.thinking_efforts must be a list")
    efforts: list[str] = []
    for e in raw_efforts:
        es = str(e or "").strip().lower()
        if es not in _VALID_EFFORTS:
            raise CatalogValidationError(f"Invalid antigravity_config.thinking_efforts item: {e!r}")
        if es not in efforts:
            efforts.append(es)
    def_th = str(raw.get("default_thinking") or "").strip().lower()
    if def_th and def_th not in _VALID_EFFORTS:
        raise CatalogValidationError(f"Invalid antigravity_config.default_thinking: {def_th!r}")
    out: dict[str, Any] = {
        "enabled": enabled, "alias": alias, "display_name": disp, "roles": roles or ["orchestrator", "executor"],
        "thinking_efforts": efforts, "default_thinking": def_th,
    }
    for bk in ("supports_images", "supports_video"):
        if bk in raw and raw[bk] is not None:
            out[bk] = parse_catalog_bool(raw[bk], f"antigravity_config.{bk}")
    return out


def validate_leg_antigravity_config(
    conn: sqlite3.Connection, leg_id: str | None, cfg: Any, model_id: str,
) -> dict[str, Any]:
    norm = normalize_antigravity_config(cfg, fallback_model_id=model_id)
    if not norm.get("enabled"):
        return norm
    alias = str(norm["alias"])
    rows = conn.execute("SELECT id, model_id, antigravity_config_json FROM legs").fetchall()
    for r_id, r_mid, r_raw in rows:
        if leg_id and str(r_id) == str(leg_id):
            continue
        try:
            other = json.loads(r_raw) if isinstance(r_raw, str) and r_raw.strip() else {}
        except json.JSONDecodeError:
            continue
        if isinstance(other, Mapping) and other.get("enabled") is True:
            o_alias = str(other.get("alias") or "").strip().lower() or slugify_antigravity_alias(str(r_mid or ""))
            if o_alias == alias:
                raise CatalogValidationError(f"Antigravity alias {alias!r} is already used by leg {r_id}")
    return norm


def get_antigravity_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute(f"SELECT {_SETTINGS_COLS} FROM antigravity_settings WHERE id = 1").fetchone()
    if row is None:
        return {
            "enabled": False, "client_id": "", "unlock_orchestrator": False, "model_prefix": "",
            "cli_settings_path": "", "ide_settings_path": "",
            "preferred_cloudcode_url": DEFAULT_PREFERRED_CLOUDCODE_URL, "updated_at": 0.0,
        }
    return {
        "enabled": bool(row[1]), "client_id": str(row[2] or ""), "unlock_orchestrator": bool(row[3]),
        "model_prefix": str(row[4] or ""), "cli_settings_path": str(row[5] or ""),
        "ide_settings_path": str(row[6] or ""),
        "preferred_cloudcode_url": str(row[7] or DEFAULT_PREFERRED_CLOUDCODE_URL),
        "updated_at": float(row[8] or 0.0),
    }


def update_antigravity_settings(
    conn: sqlite3.Connection, patch: Mapping[str, Any], *, now: float | None = None,
) -> dict[str, Any]:
    ts = _ts(now)
    conn.execute("INSERT OR IGNORE INTO antigravity_settings (id, updated_at) VALUES (1, ?)", (ts,))
    sets: list[str] = []
    args: list[Any] = []
    for bk in ("enabled", "unlock_orchestrator"):
        if bk in patch:
            sets.append(f"{bk} = ?")
            args.append(1 if parse_catalog_bool(patch[bk], bk) else 0)
    for sk in ("client_id", "model_prefix", "cli_settings_path", "ide_settings_path"):
        if sk in patch:
            raw_v = patch[sk]
            val = "" if raw_v is None else req_str_field(raw_v, sk) if str(raw_v).strip() else ""
            if sk == "client_id" and val == DEFAULT_AGY_CLIENT_ID:
                ensure_antigravity_client(conn, client_id=val, now=ts)
            elif sk == "client_id" and val and not conn.execute("SELECT 1 FROM clients WHERE id = ?", (val,)).fetchone():
                raise CatalogNotFoundError(f"Client not found: {val}")
            sets.append(f"{sk} = ?")
            args.append(val)
    if "preferred_cloudcode_url" in patch:
        u = str(patch["preferred_cloudcode_url"] or "").strip().rstrip("/")
        if u not in _ALLOWED_CLOUDCODE_URLS:
            raise CatalogValidationError(f"Unsupported preferred_cloudcode_url: {u!r}")
        sets.append("preferred_cloudcode_url = ?")
        args.append(u)
    if sets:
        sets.append("updated_at = ?")
        args.append(ts)
        conn.execute(f"UPDATE antigravity_settings SET {', '.join(sets)} WHERE id = 1", args)
        bump_catalog_revision(conn, ts)
    return get_antigravity_settings(conn)


def ensure_antigravity_client(conn: sqlite3.Connection, *, client_id: str | None = None, now: float | None = None) -> dict[str, Any]:
    ts = _ts(now)
    st = get_antigravity_settings(conn)
    cid = str(client_id or st.get("client_id") or DEFAULT_AGY_CLIENT_ID).strip() or DEFAULT_AGY_CLIENT_ID
    row = conn.execute("SELECT id, name, token_ciphertext, token_masked, enabled, is_internal FROM clients WHERE id = ?", (cid,)).fetchone()
    if row is None and cid != DEFAULT_AGY_CLIENT_ID:
        raise CatalogNotFoundError(f"Client not found: {cid}")
    if row is None:
        raw_tok = f"sk-client-{secrets.token_urlsafe(24)}"
        conn.execute(
            "INSERT INTO clients (id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?)",
            (cid, DEFAULT_AGY_CLIENT_NAME, hash_token(raw_tok), encrypt_secret(raw_tok), mask_secret(raw_tok), ts, ts),
        )
        tpl = conn.execute("SELECT id FROM templates ORDER BY sort_order ASC, id ASC LIMIT 1").fetchone()
        if tpl is not None:
            for rt in ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO"):
                conn.execute(
                    "INSERT OR IGNORE INTO client_assignments (client_id, request_type, template_id) VALUES (?, ?, ?)",
                    (cid, rt, tpl[0]),
                )
        bump_catalog_revision(conn, ts)
    if not str(st.get("client_id") or "").strip():
        conn.execute("UPDATE antigravity_settings SET client_id = ?, updated_at = ? WHERE id = 1", (cid, ts))
        bump_catalog_revision(conn, ts)
    if row is None:
        return {"id": cid, "name": DEFAULT_AGY_CLIENT_NAME, "token": raw_tok, "enabled": True}
    cli_row = one_row(
        conn,
        "SELECT id, name, token_masked, enabled, is_internal FROM clients WHERE id = ?",
        (cid,),
        f"Client not found: {cid}",
        bools=("enabled", "is_internal"),
    )
    return {**cli_row, "token": decrypt_secret(row[2])}
