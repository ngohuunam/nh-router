"""[ATOM] L1_persistence/repo_catalog_policy — Catalog enums, provider extra/UA/header merge, and turn-limit policy guards
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, Mapping, error_script -> Outputs: merged extra dict, validated enum/policy
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.prompt_text_replace import normalize_prompt_replacements
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, jdec_field, pick_json_field

_ENUMS: dict[str, tuple[str, ...]] = {
    "protocol": ("openai", "anthropic", "openai_responses", "gemini", "gemini_v1beta", "other"),
    "auth_mode": ("api_key", "oauth", "both"),
    "billing_mode": ("topup", "subscription"),
    "status": ("active", "paused"),
    "quota_unit": ("requests", "tokens"),
    "error_script_preset": ("standard", "persistent", "fail_fast", "custom"),
    "cred_type": ("api_key", "oauth"),
    "cred_status": ("active", "cooldown", "dead", "reauth_required", "disabled"),
    "turn_limit_scope": ("turn", "session"),
    "ua_mode": ("passthrough", "fallback", "override"),
}

_HDR_TOKEN_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_STRIP_PROV_HDRS = frozenset({
    "authorization", "x-api-key", "x-goog-api-key",
    "host", "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "content-length",
    "x-auth-token", "anthropic-api-key", "openai-api-key",
})


def _enum(v: Any, k: str, ek: str | None = None) -> str:
    s = "" if (v is None or isinstance(v, bool)) else str(v).strip()
    if s not in _ENUMS[ek or k]:
        raise CatalogValidationError(f"Invalid {k}: {s!r}")
    return s


def _is_clean_ascii(val: str) -> bool:
    return not any(ord(c) < 32 or ord(c) >= 127 for c in val)

def _norm_ua_mode(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, str):
        raise CatalogValidationError("ua_mode must be a string")
    s = raw.strip().lower()
    if not s:
        return None
    if s not in _ENUMS["ua_mode"]:
        raise CatalogValidationError(f"Invalid ua_mode: {raw!r}")
    return s


def _norm_user_agent(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, str):
        raise CatalogValidationError("user_agent must be a string")
    s = raw.strip()
    if not s:
        return None
    if not _is_clean_ascii(s):
        raise CatalogValidationError("user_agent contains invalid control or non-ASCII characters")
    return s


def _norm_headers_map(
    raw: Any,
    field: str,
    out: dict[str, str] | None = None,
    ci_keys: dict[str, str] | None = None,
) -> dict[str, str]:
    res = {} if out is None else out
    seen = {} if ci_keys is None else ci_keys
    if raw is None:
        return res
    obj = pick_json_field({field: raw}, field, {}, dict) if isinstance(raw, str) else raw
    if not isinstance(obj, Mapping):
        raise CatalogValidationError(f"{field} must be an object")
    for rk, rv in obj.items():
        if isinstance(rk, bool) or not isinstance(rk, str):
            raise CatalogValidationError(f"{field} header name must be a string")
        sk = rk.strip()
        if not sk or not _HDR_TOKEN_RE.fullmatch(sk):
            raise CatalogValidationError(f"Invalid header name in {field}: {sk!r}")
        if rv is None:
            continue
        if isinstance(rv, bool) or not isinstance(rv, str):
            raise CatalogValidationError(f"{field}[{sk!r}] must be a string")
        if not _is_clean_ascii(rv):
            raise CatalogValidationError(f"{field}[{sk!r}] contains invalid control or non-ASCII characters")
        lk = sk.lower()
        if lk in _STRIP_PROV_HDRS:
            continue
        if (prev := seen.get(lk)) is not None and prev != sk:
            res.pop(prev, None)
        seen[lk] = sk
        res[sk] = rv
    return res


def _apply_ua_header_fields(merged: dict[str, Any], src: Mapping[str, Any]) -> None:
    if "ua_mode" in src:
        mode = _norm_ua_mode(src["ua_mode"])
        if mode is None:
            merged.pop("ua_mode", None)
        else:
            merged["ua_mode"] = mode
    if "user_agent" in src:
        ua = _norm_user_agent(src["user_agent"])
        if ua is None:
            merged.pop("user_agent", None)
        else:
            merged["user_agent"] = ua
    if "headers" in src or "extra_headers" in src:
        hdrs: dict[str, str] = {}
        ci_keys: dict[str, str] = {}
        if "headers" in src:
            _norm_headers_map(src["headers"], "headers", hdrs, ci_keys)
        if "extra_headers" in src:
            _norm_headers_map(src["extra_headers"], "extra_headers", hdrs, ci_keys)
        merged.pop("headers", None)
        if hdrs:
            merged["extra_headers"] = hdrs
        else:
            merged.pop("extra_headers", None)


def merge_provider_extra(
    cur_extra: Mapping[str, Any] | None, payload: Mapping[str, Any], *, is_update: bool,
) -> tuple[dict[str, Any], bool]:
    has_extra_key = "extra" in payload or "extra_json" in payload
    has_top_keys = any(k in payload for k in ("ua_mode", "user_agent", "extra_headers", "headers"))
    merged = dict(cur_extra) if (is_update and isinstance(cur_extra, Mapping)) else {}
    if has_extra_key:
        sub = pick_json_field(payload, "extra", {}, dict)
        if "buffered_stream_recovery" in sub and type(sub["buffered_stream_recovery"]) is not bool:
            raise CatalogValidationError("extra.buffered_stream_recovery must be a bool")
        if "buffered_stream_max_duration_s" in sub:
            seconds = sub["buffered_stream_max_duration_s"]
            if type(seconds) is not int or not 1 <= seconds <= 3600:
                raise CatalogValidationError("extra.buffered_stream_max_duration_s must be an integer in 1..3600")
        for k, v in sub.items():
            if k not in {"ua_mode", "user_agent", "extra_headers", "headers"}:
                merged[k] = v
        if "prompt_replacements" in sub:
            try:
                rules = normalize_prompt_replacements(sub["prompt_replacements"])
            except ValueError as exc:
                raise CatalogValidationError(f"extra.{exc}") from exc
            merged["prompt_replacements"] = rules
            if not rules:
                del merged["prompt_replacements"]
        _apply_ua_header_fields(merged, sub)
    if has_top_keys:
        _apply_ua_header_fields(merged, payload)
    return merged, (has_extra_key or has_top_keys)


def has_active_turn_limit_ceiling(
    conn: sqlite3.Connection, leg_id: str | None, leg_max: int | None, provider: Mapping[str, Any],
) -> bool:
    if leg_max is not None and int(leg_max) > 0:
        return True
    p_max = provider.get("max_requests_per_turn")
    if p_max is not None and int(p_max) > 0:
        return True
    if not leg_id:
        return False
    return conn.execute(
        "SELECT 1 FROM leg_credentials WHERE leg_id = ? AND max_requests_per_turn > 0 LIMIT 1", (leg_id,),
    ).fetchone() is not None


def _error_script_wants_stop(error_script: Any) -> bool:
    if not isinstance(error_script, Mapping):
        return False
    steps = error_script.get("turn_limit")
    if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
        return False
    return any(
        (isinstance(s, Mapping) and str(s.get("action") or "").strip().lower() in {"stop", "return_400"})
        or (isinstance(s, str) and s.strip().lower() in {"stop", "return_400"})
        for s in steps
    )


def validate_leg_error_script_turn_limit(
    conn: sqlite3.Connection, leg_id: str | None, leg_max: int | None,
    provider: Mapping[str, Any], error_script: Mapping[str, Any],
) -> None:
    if _error_script_wants_stop(error_script) and not has_active_turn_limit_ceiling(conn, leg_id, leg_max, provider):
        raise CatalogValidationError(
            "Không thể bật chặn hết lượt (stop/400) khi leg, provider và key chưa cấu hình giới hạn lượt (> 0)"
        )


def validate_provider_turn_limit_ceiling_update(
    conn: sqlite3.Connection, provider_id: str, new_provider_max: int | None,
) -> None:
    if new_provider_max is not None and int(new_provider_max) > 0:
        return
    rows = conn.execute(
        "SELECT id, max_requests_per_turn, error_script_json FROM legs WHERE provider_id = ?", (provider_id,),
    ).fetchall()
    for lid, leg_max, es_raw in rows:
        es = jdec_field(es_raw, {}) if isinstance(es_raw, str) else {}
        if _error_script_wants_stop(es) and not has_active_turn_limit_ceiling(
            conn, str(lid), leg_max, {"max_requests_per_turn": new_provider_max},
        ):
            raise CatalogValidationError(
                f"Không thể xóa giới hạn lượt (> 0) của provider khi leg {lid!r} đang bật chặn hết lượt (stop/400)"
            )


def validate_cred_turn_limit_ceiling_removal(
    conn: sqlite3.Connection, leg_id: str, removed_or_cleared_cred_id: str,
) -> None:
    leg_row = conn.execute(
        "SELECT provider_id, max_requests_per_turn, error_script_json FROM legs WHERE id = ?", (leg_id,),
    ).fetchone()
    if leg_row is None:
        return
    prov_id, leg_max, es_raw = leg_row[0], leg_row[1], leg_row[2]
    es = jdec_field(es_raw, {}) if isinstance(es_raw, str) else {}
    if not _error_script_wants_stop(es):
        return
    if leg_max is not None and int(leg_max) > 0:
        return
    prov_row = conn.execute("SELECT max_requests_per_turn FROM providers WHERE id = ?", (prov_id,)).fetchone()
    if prov_row is not None and prov_row[0] is not None and int(prov_row[0]) > 0:
        return
    other = conn.execute(
        "SELECT 1 FROM leg_credentials WHERE leg_id = ? AND id != ? AND max_requests_per_turn > 0 LIMIT 1",
        (leg_id, removed_or_cleared_cred_id),
    ).fetchone()
    if other is not None:
        return
    raise CatalogValidationError(
        f"Không thể xóa giới hạn lượt (> 0) của key khi leg {leg_id!r} đang bật chặn hết lượt (stop/400)"
    )
