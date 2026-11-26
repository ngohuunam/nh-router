"""[ATOM] L2_domain/turn_limit_validator — Cross-entity active ceiling guard for per-leg turn_limit stop/return_400 scripts
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: leg, provider, credentials, error_script -> Outputs: bool, list[str]
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any


def _val(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _pos_int(raw: Any) -> int:
    if raw is None or isinstance(raw, bool):
        return 0
    try:
        v = int(raw)
    except (TypeError, ValueError):
        return 0
    return v if v > 0 else 0


def error_script_stops_on_turn_limit(error_script: Any) -> bool:
    es = error_script
    if isinstance(es, str):
        if not es.strip():
            return False
        try:
            es = json.loads(es)
        except json.JSONDecodeError:
            return False
    if not isinstance(es, Mapping):
        return False
    steps = es.get("turn_limit")
    if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
        return False
    return any(
        (isinstance(s, Mapping) and str(s.get("action") or "").strip().lower() in {"stop", "return_400"})
        or (isinstance(s, str) and s.strip().lower() in {"stop", "return_400"})
        for s in steps
    )


def has_active_turn_limit_ceiling(
    leg: Any,
    provider: Any = None,
    credentials: Sequence[Any] | None = None,
) -> bool:
    if _pos_int(_val(leg, "max_requests_per_turn")) > 0:
        return True
    if _pos_int(_val(provider, "max_requests_per_turn")) > 0:
        return True
    creds = credentials if credentials is not None else (_val(leg, "credentials") or ())
    return any(_pos_int(_val(c, "max_requests_per_turn")) > 0 for c in creds)


def validate_leg_turn_limit_script(
    leg: Any,
    provider: Any = None,
    error_script: Any = None,
    *,
    credentials: Sequence[Any] | None = None,
    leg_id: str = "",
) -> list[str]:
    es = error_script if error_script is not None else _val(leg, "error_script")
    if not error_script_stops_on_turn_limit(es):
        return []
    if has_active_turn_limit_ceiling(leg, provider, credentials):
        return []
    lid = leg_id or str(_val(leg, "id") or "")
    prefix = f"Leg {lid}: " if lid else ""
    return [
        f"{prefix}Không thể bật chặn hết lượt (stop/400) khi leg, provider và key chưa cấu hình giới hạn lượt (> 0)."
    ]


def require_leg_turn_limit_script_valid(
    leg: Any,
    provider: Any = None,
    error_script: Any = None,
    *,
    credentials: Sequence[Any] | None = None,
    leg_id: str = "",
) -> None:
    if errs := validate_leg_turn_limit_script(leg, provider, error_script, credentials=credentials, leg_id=leg_id):
        raise ValueError(errs[0])
