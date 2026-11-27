"""[ATOM] L4b_http/http_logs_filter_params — FastAPI Depends() parsers and validators for all log filter query params
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: HTTP query parameters -> Outputs: validated filter dicts or HTTP 400
"""
from __future__ import annotations

from typing import Any
from app.atoms.L0_foundation.log_correlation import parse_time_bound
from app.atoms.L1_persistence.logs_filter_spec import build_order_by, build_request_where, build_turn_having, parse_opt_bool
from app.atoms.L4b_http.http_control_support import to_http_error

_SEVS = frozenset(("", "DEBUG", "INFO", "WARNING", "ERROR"))

def parse_sev_param(raw: str | None, name: str = "min_severity") -> str:
    s = str(raw or "").strip().upper()
    if s not in _SEVS:
        raise to_http_error(ValueError(f"Invalid {name} '{raw}'"))
    return s
def parse_time_param(primary: Any, alias: Any = None, name: str = "since") -> float | None:
    raw = primary if primary not in (None, "") else alias
    if raw in (None, ""):
        return None
    try:
        return parse_time_bound(raw, allow_negative=False)
    except (TypeError, ValueError) as exc:
        raise to_http_error(ValueError(f"Invalid {name}: {raw!r}")) from exc
def parse_opt_int_param(raw: Any, name: str, *, min_val: int = 0) -> int | None:
    if raw in (None, ""):
        return None
    try:
        if isinstance(raw, bool):
            raise ValueError(f"Invalid {name}: {raw!r}")
        val = int(str(raw).strip())
        if val < min_val:
            raise ValueError(f"{name} must be >= {min_val}")
        return val
    except (TypeError, ValueError) as exc:
        raise to_http_error(exc) from exc
def parse_opt_bool_param(raw: Any, default: bool | None = None) -> bool | None:
    if raw in (None, ""):
        return default
    try:
        return parse_opt_bool(raw)
    except (TypeError, ValueError) as exc:
        raise to_http_error(exc) from exc
def build_log_filters(
    q: str = "", outcome: str = "", leg_id: str = "", cache_status: str = "", request_type: str = "",
    client_id: str = "", tag: str = "", error_class: str = "", warning_code: str = "", trace_id: str = "",
    since_ts: Any = None, *, since: Any = None, until: Any = None, until_ts: Any = None, **extra: Any,
) -> dict[str, Any]:
    cs = str(cache_status or "").strip().lower()
    if cs not in ("", "hit", "miss"):
        raise to_http_error(ValueError(f"Invalid cache_status: {cache_status!r}"))
    out: dict[str, Any] = {
        "q": q, "outcome": outcome, "leg_id": leg_id, "cache_status": cs, "request_type": request_type,
        "client_id": client_id, "tag": tag, "error_class": error_class, "warning_code": warning_code, "trace_id": trace_id,
        "since_ts": parse_time_param(since, since_ts, "since"), "until_ts": parse_time_param(until, until_ts, "until"), **extra,
    }
    try:
        build_request_where(**out)
    except (TypeError, ValueError) as exc:
        raise to_http_error(exc) from exc
    return out

def parse_request_log_filters(
    q: str = "", outcome: str = "", leg_id: str = "", cache_status: str = "", request_type: str = "", client_id: str = "",
    tag: str = "", error_class: str = "", warning_code: str = "", trace_id: str = "", since: str | None = None,
    since_ts: str | None = None, until: str | None = None, until_ts: str | None = None, provider_id: str = "",
    model_id: str = "", template_id: str = "", session_id: str = "", turn_id: str = "", key_fingerprint: str = "",
    src_proto: str = "", dst_proto: str = "", protocol: str = "", config_version: str = "", status_code: str = "",
    exclude_outcome: str = "", exclude_client_id: str = "", exclude_leg_id: str = "", exclude_error_class: str = "",
    exclude_status_code: str = "", exclude_tag: str = "", has_failover: str | None = None, has_drift: str | None = None,
    has_warnings: str | None = None, has_turn_limit: str | None = None, has_rc11_recovery: str | None = None,
    protocol_bridged: str | None = None, exclude_disconnected: str | None = None, attempt_kind: str = "",
    gate_reason: str = "", script_action: str = "", error_code: str = "", min_latency_ms: str | None = None,
    max_latency_ms: str | None = None, min_cost_vnd: str | None = None, max_cost_vnd: str | None = None,
    min_tokens: str | None = None, max_tokens: str | None = None,
) -> dict[str, Any]:
    return build_log_filters(**locals())

def parse_turn_extras(
    sort_by: str = "timestamp", sort_dir: str = "desc", include_summary: str | None = None,
    turn_scope: str = "requests", min_turn_requests: str | None = None, min_turn_cost_vnd: str | None = None,
) -> dict[str, Any]:
    if turn_scope not in ("requests", "turns"):
        raise to_http_error(ValueError(f"Invalid turn_scope: {turn_scope!r}"))
    min_req = parse_opt_int_param(min_turn_requests, "min_turn_requests", min_val=1)
    inc = bool(parse_opt_bool_param(include_summary, default=True))
    try:
        build_order_by(sort_by, sort_dir, turn_view=True)
        build_turn_having(min_req, min_turn_cost_vnd)
    except (TypeError, ValueError) as exc:
        raise to_http_error(exc) from exc
    return {
        "sort_by": sort_by, "sort_dir": sort_dir, "include_summary": inc, "turn_scope": turn_scope,
        "min_turn_requests": min_req, "min_turn_cost_vnd": None if min_turn_cost_vnd in (None, "") else float(min_turn_cost_vnd),
    }

def _event_filters(raw: dict[str, Any]) -> dict[str, Any]:
    s, st, u, ut = raw.pop("since", None), raw.pop("since_ts", None), raw.pop("until", None), raw.pop("until_ts", None)
    raw["severity"] = parse_sev_param(raw.get("severity"), "severity")
    raw["min_severity"] = parse_sev_param(raw.get("min_severity"), "min_severity")
    raw["since_ts"], raw["until_ts"] = parse_time_param(s, st, "since"), parse_time_param(u, ut, "until")
    return raw

def parse_diagnostic_filters(
    q: str = "", severity: str = "", min_severity: str = "", category: str = "", event_code: str = "", source: str = "",
    request_id: str = "", trace_id: str = "", leg_id: str = "", provider_id: str = "", client_id: str = "", session_id: str = "",
    turn_id: str = "", since: str | None = None, since_ts: str | None = None, until: str | None = None, until_ts: str | None = None,
) -> dict[str, Any]:
    return _event_filters(locals())

def parse_system_filters(
    q: str = "", severity: str = "", min_severity: str = "", category: str = "", event_code: str = "", component: str = "",
    since: str | None = None, since_ts: str | None = None, until: str | None = None, until_ts: str | None = None,
) -> dict[str, Any]:
    return _event_filters(locals())
