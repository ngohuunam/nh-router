"""[ATOM] L1_persistence/repo_catalog_legs — Catalog listing and Leg CRUD with bounds & revision guards
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping -> Outputs: dict | None
"""
from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from app.atoms.L1_persistence.repo_antigravity_settings import validate_leg_antigravity_config
from app.atoms.L1_persistence.repo_catalog_policy import validate_leg_error_script_turn_limit
from app.atoms.L1_persistence.repo_catalog_providers import _PROV_JSON, _chk_pcaps, _enum, _ts, get_provider
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError, CatalogValidationError, apply_catalog_patch, bump_catalog_revision,
    insert_catalog_row, next_leg_id, one_row, parse_catalog_bool, parse_catalog_int,
    pick_json_field, req_str_field, rows_to_dicts, validate_entity_id,
)
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair, normalize_turn_limit_scope

DEFAULT_LEG_CAPABILITIES: dict[str, dict[str, Any]] = {
    "TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"},
    "VISION": {"supported": True, "mode": "block"}, "IMAGE": {"supported": True, "mode": "block"},
    "VIDEO": {"supported": True, "mode": "block"},
}
DEFAULT_ERROR_SCRIPT: dict[str, list[dict[str, Any]]] = {
    "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
    "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
    "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}],
    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
    "turn_limit": [{"action": "next_leg"}], "4xx": [{"action": "stop"}],
}
_CRED_COLS = (
    "id, leg_id, cred_type, label, masked_value, key_fingerprint, key_generation, "
    "oauth_email, oauth_expires_at, oauth_meta_json, status, cooldown_until, last_used_at, total_requests, "
    "last_error, sort_order, max_requests_per_turn, allow_requests_per_turn, turn_limit_scope, created_at"
)
_LEG_JSON = {
    "catalog_capabilities_json": ("catalog_capabilities", {}), "capabilities_json": ("capabilities", {}),
    "protocol_capabilities_json": ("protocol_capabilities", {}), "time_windows_json": ("time_windows", []),
    "error_script_json": ("error_script", {}), "pricing_json": ("pricing", {}),
    "antigravity_config_json": ("antigravity_config", {}),
}
_LEG_BOUNDS = ("max_context", "allow_context_up_to", "max_output", "allow_output_up_to")
_LEG_SCALAR = {"name", "model_id", "enabled", *_LEG_BOUNDS, "error_script_preset", "turn_limit_scope"}


def list_catalog(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    provs = rows_to_dicts(conn.execute("SELECT * FROM providers ORDER BY name ASC, id ASC"), _PROV_JSON)
    cmap: dict[str, list[dict[str, Any]]] = {}
    cred_sql = f"SELECT {_CRED_COLS} FROM leg_credentials ORDER BY sort_order ASC, created_at ASC, rowid ASC, id ASC"
    for cr in rows_to_dicts(conn.execute(cred_sql), {"oauth_meta_json": ("oauth_meta", {})}):
        cmap.setdefault(cr["leg_id"], []).append(cr)
    legs = rows_to_dicts(conn.execute("SELECT * FROM legs ORDER BY provider_id ASC, id ASC"), _LEG_JSON, ("enabled",))
    for lg in legs:
        lg["credentials"] = cmap.get(lg["id"], [])
    return {"providers": provs, "legs": legs}

def get_leg(conn: sqlite3.Connection, leg_id: str, *, include_credentials: bool = True) -> dict[str, Any]:
    leg = one_row(conn, "SELECT * FROM legs WHERE id = ?", (leg_id,), f"Leg not found: {leg_id}", _LEG_JSON, ("enabled",))
    if include_credentials:
        sql = f"SELECT {_CRED_COLS} FROM leg_credentials WHERE leg_id = ? ORDER BY sort_order ASC, created_at ASC, rowid ASC, id ASC"
        leg["credentials"] = rows_to_dicts(conn.execute(sql, (leg_id,)), {"oauth_meta_json": ("oauth_meta", {})})
    return leg

def _chk_bounds(mc: int, ac: int, mo: int, ao: int) -> None:
    if mc <= 0 or ac <= 0 or ac > mc or mo <= 0 or ao <= 0 or ao > mo:
        raise CatalogValidationError("Invalid context/output bounds")


def _chk_tw(tw: list[Any], cb: Callable[[Sequence[Mapping[str, Any]]], Sequence[str]] | None) -> list[Any]:
    if cb is not None:
        if errs := list(cb(tw)):
            raise CatalogValidationError("; ".join(errs))
        return tw
    for idx, win in enumerate(tw):
        if not isinstance(win, Mapping):
            raise CatalogValidationError(f"time_windows[{idx}] must be an object")
        sh, eh = win.get("start_hour"), win.get("end_hour")
        if (
            isinstance(sh, bool) or isinstance(eh, bool)
            or not isinstance(sh, (int, float)) or not isinstance(eh, (int, float))
            or not math.isfinite(sh) or not math.isfinite(eh)
            or not (0.0 <= float(sh) < 24.0) or not (0.0 <= float(eh) <= 24.0) or float(sh) == float(eh)
        ):
            raise CatalogValidationError(f"time_windows[{idx}] invalid hour range")
    return tw


def _chk_es(es: dict[str, Any], cb: Callable[[Mapping[str, Any]], None] | None) -> dict[str, Any]:
    if cb is not None:
        try:
            cb(es)
        except Exception as exc:
            raise CatalogValidationError(str(exc)) from exc
        return es
    bad = set(es.keys()) - (set(DEFAULT_ERROR_SCRIPT.keys()) | {"custom_rules", "auto_lock_keys"})
    if bad:
        raise CatalogValidationError(f"Unknown error_script class(es): {sorted(bad)}")
    for cls, steps in es.items():
        if cls == "auto_lock_keys":
            if not isinstance(steps, bool):
                raise CatalogValidationError("error_script['auto_lock_keys'] must be a boolean")
        elif not isinstance(steps, list) or not all(isinstance(s, Mapping) for s in steps):
            raise CatalogValidationError(f"error_script[{cls!r}] must be a list of rule objects")
    return es


def _chk_gate_caps(caps: dict[str, Any], field: str) -> dict[str, Any]:
    for ck, cv in caps.items():
        if ck not in DEFAULT_LEG_CAPABILITIES or not isinstance(cv, Mapping):
            raise CatalogValidationError(f"{field}.{ck} is invalid")
        if "supported" in cv and not isinstance(cv["supported"], bool):
            raise CatalogValidationError(f"{field}.{ck}.supported must be a boolean")
        if "mode" in cv and (not isinstance(cv["mode"], str) or cv["mode"] not in {"allow", "block"}):
            raise CatalogValidationError(f"{field}.{ck}.mode must be 'allow' or 'block'")
    return caps


def create_leg(
    conn: sqlite3.Connection, data: Mapping[str, Any], *, now: float | None = None,
    caps_validator: Callable[[Mapping[str, Any], str], None] | None = None,
    time_windows_validator: Callable[[Sequence[Mapping[str, Any]]], Sequence[str]] | None = None,
    error_script_validator: Callable[[Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    ts = _ts(now)
    prov = get_provider(conn, req_str_field(data.get("provider_id"), "provider_id"))
    lid = validate_entity_id(data.get("id"), "id") or next_leg_id(conn, prov["prefix"])
    mc = parse_catalog_int(data.get("max_context", 128000), "max_context")
    mo = parse_catalog_int(data.get("max_output", 8192), "max_output")
    ac = parse_catalog_int(data.get("allow_context_up_to", min(128000, mc)), "allow_context_up_to")
    ao = parse_catalog_int(data.get("allow_output_up_to", min(8192, mo)), "allow_output_up_to")
    _chk_bounds(mc, ac, mo, ao)
    mt, at = normalize_turn_limit_pair(
        data.get("max_requests_per_turn"), data.get("allow_requests_per_turn"),
        has_max="max_requests_per_turn" in data, has_allow="allow_requests_per_turn" in data,
    )
    caps = _chk_gate_caps(pick_json_field(data, "capabilities", DEFAULT_LEG_CAPABILITIES, dict), "capabilities")
    cat_caps = _chk_gate_caps(pick_json_field(data, "catalog_capabilities", caps, dict), "catalog_capabilities")
    pcaps = _chk_pcaps(pick_json_field(data, "protocol_capabilities", {}, dict), prov["protocol"], caps_validator)
    tw = _chk_tw(pick_json_field(data, "time_windows", [], list), time_windows_validator)
    es = _chk_es(pick_json_field(data, "error_script", DEFAULT_ERROR_SCRIPT, dict), error_script_validator)
    mid = req_str_field(data.get("model_id"), "model_id")
    agy = validate_leg_antigravity_config(conn, None, pick_json_field(data, "antigravity_config", {}, dict), mid)
    validate_leg_error_script_turn_limit(conn, None, mt, prov, es)
    row = {
        "id": lid, "provider_id": prov["id"],
        "name": req_str_field(data.get("name"), "name"), "model_id": mid,
        "enabled": 1 if parse_catalog_bool(data.get("enabled", True), "enabled") else 0,
        "entity_revision": 1, "key_generation": 1,
        "max_context": mc, "allow_context_up_to": ac, "max_output": mo, "allow_output_up_to": ao,
        "max_requests_per_turn": mt, "allow_requests_per_turn": at,
        "turn_limit_scope": normalize_turn_limit_scope(data.get("turn_limit_scope")),
        "catalog_capabilities_json": json.dumps(cat_caps), "capabilities_json": json.dumps(caps),
        "protocol_capabilities_json": json.dumps(pcaps), "time_windows_json": json.dumps(tw),
        "error_script_preset": _enum(data.get("error_script_preset", "standard"), "error_script_preset"),
        "error_script_json": json.dumps(es), "pricing_json": json.dumps(pick_json_field(data, "pricing", {}, dict)),
        "antigravity_config_json": json.dumps(agy), "created_at": ts, "updated_at": ts,
    }
    insert_catalog_row(conn, "legs", row, "Leg", ts)
    return get_leg(conn, lid)


def update_leg(
    conn: sqlite3.Connection, leg_id: str, patch: Mapping[str, Any], *, now: float | None = None,
    caps_validator: Callable[[Mapping[str, Any], str], None] | None = None,
    time_windows_validator: Callable[[Sequence[Mapping[str, Any]]], Sequence[str]] | None = None,
    error_script_validator: Callable[[Mapping[str, Any]], None] | None = None,
) -> dict[str, Any]:
    cur, ts = get_leg(conn, leg_id, include_credentials=False), _ts(now)
    prov = get_provider(conn, cur["provider_id"])
    _chk_bounds(*(parse_catalog_int(patch[k], k) if k in patch else cur[k] for k in _LEG_BOUNDS))
    sets: list[str] = []
    args: list[Any] = []
    has_tl = "max_requests_per_turn" in patch or "allow_requests_per_turn" in patch
    mt, at = (
        normalize_turn_limit_pair(
            patch.get("max_requests_per_turn"), patch.get("allow_requests_per_turn"),
            has_max="max_requests_per_turn" in patch, has_allow="allow_requests_per_turn" in patch,
            cur_max=cur.get("max_requests_per_turn"), cur_allow=cur.get("allow_requests_per_turn"),
        )
        if has_tl else (cur.get("max_requests_per_turn"), cur.get("allow_requests_per_turn"))
    )
    eff_es: dict[str, Any] = cur.get("error_script") or {}
    has_es = False
    json_bases = {j[:-5] for j in _LEG_JSON}
    for k, v in patch.items():
        if k in _LEG_SCALAR:
            sets.append(f"{k} = ?")
            if k == "enabled":
                args.append(1 if parse_catalog_bool(v, k) else 0)
            elif k == "error_script_preset":
                args.append(_enum(v, k))
            elif k == "turn_limit_scope":
                args.append(normalize_turn_limit_scope(v, default=None))
            elif k in {"name", "model_id"}:
                args.append(req_str_field(v, k))
            elif k in _LEG_BOUNDS:
                args.append(parse_catalog_int(v, k))
            else:
                args.append(v)
            continue
        b = k[:-5] if k.endswith("_json") else k
        if b in json_bases:
            def_val: Any = [] if b == "time_windows" else {}
            exp_t = list if b == "time_windows" else dict
            obj = pick_json_field({k: v}, b, def_val, exp_t)
            if b == "protocol_capabilities":
                val: Any = _chk_pcaps(obj, prov["protocol"], caps_validator)
            elif b in {"capabilities", "catalog_capabilities"}:
                val = _chk_gate_caps(obj, b)
            elif b == "time_windows":
                val = _chk_tw(obj, time_windows_validator)
            elif b == "error_script":
                val = _chk_es(obj, error_script_validator)
                eff_es, has_es = val, True
            elif b == "antigravity_config":
                val = validate_leg_antigravity_config(conn, leg_id, obj, str(patch.get("model_id") or cur["model_id"]))
            else:
                val = obj
            sets.append(f"{b}_json = ?")
            args.append(json.dumps(val))
    if has_tl:
        sets.extend(["max_requests_per_turn = ?", "allow_requests_per_turn = ?"])
        args.extend([mt, at])
    if has_tl or has_es:
        validate_leg_error_script_turn_limit(conn, leg_id, mt, prov, eff_es)
    if patch and not sets:
        raise CatalogValidationError("No supported updatable fields provided")
    if sets:
        sets.append("entity_revision = entity_revision + 1")
    apply_catalog_patch(conn, "legs", sets, args, leg_id, ts, "Leg")
    return get_leg(conn, leg_id)


def delete_leg(conn: sqlite3.Connection, leg_id: str, *, now: float | None = None) -> None:
    get_leg(conn, leg_id, include_credentials=False)
    if conn.execute("SELECT 1 FROM template_legs WHERE leg_id = ? LIMIT 1", (leg_id,)).fetchone():
        raise CatalogConflictError(f"Leg {leg_id} is referenced by template_legs")
    if conn.execute("SELECT 1 FROM template_items WHERE leg_id = ? LIMIT 1", (leg_id,)).fetchone():
        raise CatalogConflictError(f"Leg {leg_id} is referenced by template_items")
    conn.execute("DELETE FROM legs WHERE id = ?", (leg_id,))
    bump_catalog_revision(conn, _ts(now))
