"""[ATOM] L1_persistence/repo_catalog_providers — Provider CRUD, SSRF URL checks, and protocol capability validation
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping -> Outputs: dict | None
"""
from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable, Mapping
from typing import Any

from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError, validate_provider_base_url
from app.atoms.L1_persistence.repo_catalog_policy import (
    _ENUMS, _enum, merge_provider_extra, validate_provider_turn_limit_ceiling_update,
)
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogConflictError, CatalogValidationError, apply_catalog_patch, bump_catalog_revision,
    insert_catalog_row, next_slug, one_row, opt_http_url, parse_catalog_float,
    parse_catalog_int, pick_json_field, req_str_field, validate_entity_id,
)
from app.atoms.L1_persistence.turn_usage_tracker import (
    normalize_turn_limit_pair, normalize_turn_limit_patterns, normalize_turn_limit_scope,
)

_UI_GATE = frozenset({"TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"})
_PROV_EMPTY_STR = ("balance_api_path", "topup_url", "last_balance_raw", "plan_name", "quota_source_note", "manage_url", "last_ping_status")
_PROV_NONE_FIELDS = ("last_balance_vnd", "last_balance_at", "quota_used_api", "quota_used_at", "last_ping_ms", "last_ping_at")
_PROV_DEFAULTS: dict[str, Any] = {
    **dict.fromkeys(_PROV_EMPTY_STR, ""), **dict.fromkeys(_PROV_NONE_FIELDS, None),
    "status": "active", "poll_interval_sec": 300, "quota_unit": "tokens",
    "quota_limit": 0.0, "reset_day": 1, "quota_exhausted_until": 0.0, "turn_limit_scope": "turn",
}
_PROV_SCALAR = set(_PROV_DEFAULTS) | {"name", "prefix", "base_url", "protocol", "auth_mode", "billing_mode"}
_PROV_EXTRA_TOP = frozenset({"ua_mode", "user_agent", "extra_headers", "headers"})
_PROV_JSON = {
    "protocol_capabilities_json": ("protocol_capabilities", {}),
    "extra_json": ("extra", {}),
    "turn_limit_error_patterns_json": ("turn_limit_error_patterns", []),
}
_PROV_REQ = frozenset({"name", "prefix"})
_PROV_ENUMS = frozenset({"protocol", "auth_mode", "billing_mode", "status", "quota_unit", "turn_limit_scope"})
_PROV_INT = frozenset({"poll_interval_sec", "reset_day"})
_PROV_FLT = frozenset({
    "quota_limit", "quota_exhausted_until", "last_balance_vnd", "last_balance_at",
    "quota_used_api", "quota_used_at", "last_ping_ms", "last_ping_at",
})


def _ts(now: float | None) -> float:
    return time.time() if now is None else float(now)


def _chk_url(url: str) -> str:
    try:
        return validate_provider_base_url(url, resolve_dns=False)
    except SsrfBlockedError as exc:
        raise CatalogValidationError(str(exc)) from exc


def _chk_balance_path(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool) or not isinstance(v, str):
        raise CatalogValidationError("balance_api_path must be a string")
    bp = v.strip()
    if not bp:
        return ""
    if bp.startswith("//") or any(ord(c) < 0x20 or ord(c) == 0x7F for c in bp):
        raise CatalogValidationError("Invalid balance_api_path")
    return _chk_url(bp) if "://" in bp else bp


def _chk_pcaps(caps: Any, proto: str, cb: Callable[[Mapping[str, Any], str], None] | None) -> dict[str, Any]:
    if not isinstance(caps, Mapping):
        raise CatalogValidationError("protocol_capabilities must be an object")
    if bad := _UI_GATE & set(caps.keys()):
        raise CatalogValidationError(f"UI gate keys forbidden in protocol_capabilities: {sorted(bad)}")
    out = dict(caps)
    if cb is not None and out:
        try:
            cb(out, proto)
        except Exception as exc:
            raise CatalogValidationError(str(exc)) from exc
    return out


def get_provider(conn: sqlite3.Connection, provider_id: str) -> dict[str, Any]:
    return one_row(
        conn,
        "SELECT * FROM providers WHERE id = ?",
        (provider_id,),
        f"Provider not found: {provider_id}",
        _PROV_JSON,
    )


def create_provider(
    conn: sqlite3.Connection,
    data: Mapping[str, Any],
    *,
    now: float | None = None,
    caps_validator: Callable[[Mapping[str, Any], str], None] | None = None,
) -> dict[str, Any]:
    ts = _ts(now)
    name = req_str_field(data.get("name"), "name")
    prefix = req_str_field(data.get("prefix"), "prefix")
    pid = validate_entity_id(data.get("id"), "id") or next_slug(conn, "providers", "prov", name)
    proto = _enum(data.get("protocol"), "protocol")
    pcaps = _chk_pcaps(pick_json_field(data, "protocol_capabilities", {}, dict), proto, caps_validator)
    mt, at = normalize_turn_limit_pair(
        data.get("max_requests_per_turn"), data.get("allow_requests_per_turn"),
        has_max="max_requests_per_turn" in data, has_allow="allow_requests_per_turn" in data,
    )
    tpats = normalize_turn_limit_patterns(
        data["turn_limit_error_patterns"] if "turn_limit_error_patterns" in data
        else data.get("turn_limit_error_patterns_json")
    )
    extra_obj, _ = merge_provider_extra({}, data, is_update=False)
    row = {
        "id": pid,
        "name": name,
        "prefix": prefix,
        "base_url": _chk_url(req_str_field(data.get("base_url"), "base_url")),
        "protocol": proto,
        "auth_mode": _enum(data.get("auth_mode"), "auth_mode"),
        "billing_mode": _enum(data.get("billing_mode"), "billing_mode"),
        **{k: data.get(k, v) for k, v in _PROV_DEFAULTS.items()},
        "turn_limit_scope": normalize_turn_limit_scope(data.get("turn_limit_scope")),
        "max_requests_per_turn": mt,
        "allow_requests_per_turn": at,
        "turn_limit_error_patterns_json": json.dumps(tpats),
        "extra_json": json.dumps(extra_obj),
        "protocol_capabilities_json": json.dumps(pcaps),
        "created_at": ts,
        "updated_at": ts,
    }
    for k in ("status", "quota_unit", *_PROV_INT, *_PROV_FLT, *_PROV_EMPTY_STR):
        row[k] = _coerce_prov_scalar(k, row[k])
    insert_catalog_row(conn, "providers", row, "Provider", ts)
    return get_provider(conn, pid)


def _coerce_prov_scalar(k: str, v: Any) -> Any:
    if k == "base_url":
        return _chk_url(req_str_field(v, "base_url"))
    if k in {"topup_url", "manage_url"}:
        return opt_http_url(v, k)
    if k == "balance_api_path":
        return _chk_balance_path(v)
    if k in _PROV_EMPTY_STR:
        if v is None:
            return ""
        if isinstance(v, bool) or not isinstance(v, str):
            raise CatalogValidationError(f"{k} must be a string")
        return v.strip()
    if k in _PROV_REQ:
        return req_str_field(v, k)
    if k in _PROV_ENUMS:
        return normalize_turn_limit_scope(v, default=None) if k == "turn_limit_scope" else _enum(v, k)
    if k in _PROV_INT:
        n = parse_catalog_int(v, k)
        if k == "poll_interval_sec" and n < 1:
            raise CatalogValidationError("poll_interval_sec must be >= 1")
        if k == "reset_day" and not (1 <= n <= 31):
            raise CatalogValidationError("reset_day must be in 1..31")
        return n
    if k in _PROV_FLT:
        if v is None and k not in {"quota_limit", "quota_exhausted_until"}:
            return None
        return parse_catalog_float(v, k)
    return v


def update_provider(
    conn: sqlite3.Connection,
    provider_id: str,
    patch: Mapping[str, Any],
    *,
    now: float | None = None,
    caps_validator: Callable[[Mapping[str, Any], str], None] | None = None,
) -> dict[str, Any]:
    cur, ts = get_provider(conn, provider_id), _ts(now)
    proto = _enum(patch["protocol"], "protocol") if "protocol" in patch else cur["protocol"]
    sets: list[str] = []
    args: list[Any] = []
    has_pcaps = "protocol_capabilities" in patch or "protocol_capabilities_json" in patch
    for k, v in patch.items():
        if k in _PROV_EXTRA_TOP:
            continue
        if k in _PROV_SCALAR:
            sets.append(f"{k} = ?")
            args.append(_coerce_prov_scalar(k, v))
            continue
        base_k = k[:-5] if k.endswith("_json") else k
        if base_k == "protocol_capabilities":
            obj = pick_json_field({k: v}, base_k, {}, dict)
            sets.append("protocol_capabilities_json = ?")
            args.append(json.dumps(_chk_pcaps(obj, proto, caps_validator)))
        elif base_k == "turn_limit_error_patterns":
            sets.append("turn_limit_error_patterns_json = ?")
            args.append(json.dumps(normalize_turn_limit_patterns(v)))
    extra_obj, extra_changed = merge_provider_extra(cur.get("extra") or {}, patch, is_update=True)
    if extra_changed:
        sets.append("extra_json = ?")
        args.append(json.dumps(extra_obj))
    if "max_requests_per_turn" in patch or "allow_requests_per_turn" in patch:
        mt, at = normalize_turn_limit_pair(
            patch.get("max_requests_per_turn"), patch.get("allow_requests_per_turn"),
            has_max="max_requests_per_turn" in patch, has_allow="allow_requests_per_turn" in patch,
            cur_max=cur.get("max_requests_per_turn"), cur_allow=cur.get("allow_requests_per_turn"),
        )
        if mt is None or mt <= 0:
            validate_provider_turn_limit_ceiling_update(conn, provider_id, mt)
        sets.extend(["max_requests_per_turn = ?", "allow_requests_per_turn = ?"])
        args.extend([mt, at])
    cur_pcaps = cur.get("protocol_capabilities")
    if "protocol" in patch and proto != cur["protocol"] and not has_pcaps and isinstance(cur_pcaps, Mapping) and cur_pcaps:
        ccaps = dict(cur_pcaps)
        eff = "gemini_v1beta" if proto == "gemini" else proto
        changed_caps = False
        if proto != "other":
            for pk in ("origin_protocol", "default_protocol"):
                if str(ccaps.get(pk) or "").strip() not in ("", eff):
                    ccaps.pop(pk, None)
                    changed_caps = True
        if ccaps:
            _chk_pcaps(ccaps, proto, caps_validator)
        if changed_caps:
            sets.append("protocol_capabilities_json = ?")
            args.append(json.dumps(ccaps))
    if patch and not sets:
        raise CatalogValidationError("No supported updatable fields provided")
    apply_catalog_patch(conn, "providers", sets, args, provider_id, ts, "Provider")
    return get_provider(conn, provider_id)


def delete_provider(conn: sqlite3.Connection, provider_id: str, *, now: float | None = None) -> None:
    get_provider(conn, provider_id)
    if conn.execute("SELECT 1 FROM legs WHERE provider_id = ? LIMIT 1", (provider_id,)).fetchone():
        raise CatalogConflictError(f"Provider {provider_id} still has legs")
    conn.execute("DELETE FROM providers WHERE id = ?", (provider_id,))
    bump_catalog_revision(conn, _ts(now))
