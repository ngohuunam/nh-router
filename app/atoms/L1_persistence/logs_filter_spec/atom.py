"""[ATOM] L1_persistence/logs_filter_spec — Pure SQL filter, sort, HAVING, and SSE metadata builders for logs
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: log filter kwargs -> Outputs: parameterized SQL clauses and normalized metadata dicts
"""
from __future__ import annotations

import math, re
from collections.abc import Mapping, Sequence
from typing import Any
from app.atoms.L0_foundation.log_correlation import parse_time_bound

Q_SEARCH_COLS: tuple[str, ...] = (
    "request_id", "trace_id", "session_id", "turn_id", "client_id", "client_label", "leg_id", "provider_id",
    "model_id", "template_name", "path_summary", "provider_request_id", "client_request_id",
    "route_reason", "final_error_class", "final_error_message",
)
REQUEST_SORT_COLS: dict[str, str] = {
    "timestamp": "r.timestamp", "latency_ms": "r.latency_ms", "cost_vnd": "r.cost_vnd", "total_tokens": "r.total_tokens",
    "input_tokens": "r.input_tokens", "cached_tokens": "r.cached_tokens",
    "warning_count": "r.warning_count", "drift_count": "r.drift_count",
}
TURN_SORT_COLS: dict[str, str] = {
    "timestamp": "last_ts", "latency_ms": "latency_ms", "cost_vnd": "cost_vnd", "total_tokens": "total_tokens",
    "input_tokens": "input_tokens", "cached_tokens": "cached_tokens", "warning_count": "warning_count",
    "drift_count": "drift_count", "request_count": "request_count",
    "cache_pct": "CASE WHEN input_tokens > 0 THEN (cached_tokens * 100.0 / input_tokens) ELSE -1.0 END",
}
SSE_REQUEST_LOGGED_DEFAULTS: tuple[tuple[str, Any], ...] = (
    ("request_id", ""), ("trace_id", ""), ("session_id", ""), ("turn_id", ""), ("client_id", ""), ("provider_id", ""),
    ("leg_id", ""), ("model_id", ""), ("request_type", ""), ("src_proto", ""), ("protocol", ""), ("outcome_category", ""),
    ("status_code", 200), ("final_error_class", ""), ("cost_vnd", 0.0), ("latency_ms", 0.0),
    ("warning_count", 0), ("drift_count", 0), ("config_version", 1),
)
TURN_AGG_SELECT = (
    "SELECT r.session_id,r.turn_id,MIN(r.timestamp) AS started_at,MAX(r.timestamp) AS last_ts,"
    "MAX(r.client_id) AS client_id,MAX(r.client_label) AS client_label,COUNT(*) AS request_count,"
    "GROUP_CONCAT(DISTINCT r.request_type) AS request_types_csv,COALESCE(MAX(NULLIF(r.src_proto,'')),'') AS src_proto,"
    "COALESCE(MAX(NULLIF(r.protocol,'')),'') AS protocol,COALESCE(SUM(r.input_tokens),0) AS input_tokens,"
    "COALESCE(SUM(r.cached_tokens),0) AS cached_tokens,COALESCE(SUM(r.cache_write_tokens),0) AS cache_write_tokens,"
    "COALESCE(SUM(r.reasoning_tokens),0) AS reasoning_tokens,COALESCE(SUM(r.output_tokens),0) AS output_tokens,"
    "COALESCE(SUM(r.total_tokens),0) AS total_tokens,COALESCE(SUM(r.cost_vnd),0.0) AS cost_vnd,"
    "COALESCE(SUM(r.latency_ms),0.0) AS latency_ms,COALESCE(SUM(r.warning_count),0) AS warning_count,"
    "COALESCE(SUM(r.drift_count),0) AS drift_count,GROUP_CONCAT(DISTINCT NULLIF(r.final_error_class,'')) AS error_classes_csv,"
    "SUM(CASE WHEN r.outcome_category='recovered' THEN 1 ELSE 0 END) AS recovered_count,"
    "SUM(CASE WHEN r.outcome_category='gate_blocked_all' THEN 1 ELSE 0 END) AS gate_blocked_count,"
    "SUM(CASE WHEN r.outcome_category='client_4xx' THEN 1 ELSE 0 END) AS client_4xx_count,"
    "SUM(CASE WHEN r.outcome_category='unassigned_type' THEN 1 ELSE 0 END) AS unassigned_count,"
    "SUM(CASE WHEN r.outcome_category='client_disabled' THEN 1 ELSE 0 END) AS client_disabled_count,"
    "SUM(CASE WHEN r.final_error_class='client_disconnected' OR r.status_code=499 THEN 1 ELSE 0 END) AS disconnected_count,"
    "SUM(CASE WHEN r.outcome_category IN ('final_error','gate_blocked_all','client_4xx','client_disabled','unassigned_type') "
    "THEN 1 ELSE 0 END) AS err_cnt"
)
_RE_STATUS_CLASS = re.compile(r"^([1-5])xx$", re.IGNORECASE)
_FAILOVER_EXPR = (
    "(r.outcome_category = 'recovered' OR EXISTS "
    "(SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND a.attempt_no > 1))"
)
_TURN_LIMIT_EXPR = (
    "(r.final_error_class = 'turn_limit' OR EXISTS (SELECT 1 FROM request_attempts a "
    "WHERE a.request_log_id = r.id AND (a.error_code = 'turn_limit_reached' OR a.error_class = 'turn_limit')))"
)
_RC11_EXPR = "EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id=r.id AND (a.recovered=1 OR a.script_action = 'rc11_retry'))"
_BRIDGED_EXPR = "(r.src_proto != '' AND r.protocol != '' AND r.src_proto != r.protocol)"
_DISCONN_EXPR = "(r.final_error_class='client_disconnected' OR r.outcome_category='client_disconnected' OR r.status_code=499)"
def like_pattern(q: str) -> str:
    return f"%{q.replace(chr(92), chr(92) * 2).replace('%', chr(92) + '%').replace('_', chr(92) + '_')}%"
def cache_pct(cached: int, inp: int) -> float | None:
    return None if inp <= 0 else round(min(100.0, max(0.0, cached / inp * 100.0)), 2)
def split_csv(val: Any) -> tuple[str, ...]:
    if val is None or val == "":
        return ()
    raw = [val] if isinstance(val, (str, int, float)) else list(val)
    out, seen = [], set()
    for entry in raw:
        for part in str(entry).split(","):
            if (tok := part.strip()) and tok not in seen:
                seen.add(tok)
                out.append(tok)
    return tuple(out)
def parse_opt_bool(val: Any) -> bool | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return val
    low = str(val).strip().lower()
    if low in ("true", "1", "yes", "on"):
        return True
    if low in ("false", "0", "no", "off"):
        return False
    raise ValueError(f"Invalid boolean filter value: {val!r}")
def parse_int_csv(val: Any, name: str = "value") -> tuple[int, ...]:
    out: list[int] = []
    for tok in split_csv(val):
        try:
            out.append(int(tok))
        except ValueError as exc:
            raise ValueError(f"Invalid integer in {name}: {tok!r}") from exc
    return tuple(out)
def _opt_float(val: Any, name: str) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool) or not math.isfinite(f := float(val)):
        raise ValueError(f"Invalid {name}: {val!r}")
    return f
def _in_sql(col: str, vals: Sequence[Any], args: list[Any], *, negate: bool = False) -> str:
    args.extend(vals)
    return f"{col} {'NOT IN' if negate else 'IN'} ({','.join('?' * len(vals))})"
def _outcome_clause(tokens: tuple[str, ...], args: list[Any], *, negate: bool = False) -> str | None:
    parts: list[str] = []
    for tok in tokens:
        if tok == "all":
            return None
        if tok == "200":
            parts.append("r.status_code = 200")
        elif tok == "gate_blocked_only":
            parts.append("r.outcome_category = 'gate_blocked_all'")
        elif tok == "client_disconnected":
            parts.append(_DISCONN_EXPR)
        else:
            parts.append("r.outcome_category = ?")
            args.append(tok)
    return (f"NOT ({' OR '.join(parts)})" if negate else f"({' OR '.join(parts)})") if parts else None
def _status_clause(tokens: tuple[str, ...], args: list[Any], *, negate: bool = False) -> str | None:
    parts, exact = [], []
    for tok in tokens:
        if (m := _RE_STATUS_CLASS.match(tok)) is not None:
            lo = int(m.group(1)) * 100
            parts.append("(r.status_code >= ? AND r.status_code < ?)")
            args.extend([lo, lo + 100])
        else:
            try:
                exact.append(int(tok))
            except ValueError as exc:
                raise ValueError(f"Invalid status_code token: {tok!r}") from exc
    if exact:
        parts.append(_in_sql("r.status_code", exact, args))
    return (f"NOT ({' OR '.join(parts)})" if negate else f"({' OR '.join(parts)})") if parts else None
def build_request_logged_sse_data(log_data: Mapping[str, Any], *, log_pk: int | None = None) -> dict[str, Any]:
    return {"id": log_pk, **{k: log_data.get(k, default) for k, default in SSE_REQUEST_LOGGED_DEFAULTS}}
def build_order_by(sort_by: str = "timestamp", sort_dir: str = "desc", *, turn_view: bool = False) -> str:
    col_map = TURN_SORT_COLS if turn_view else REQUEST_SORT_COLS
    sb, sd = (sort_by or "timestamp").strip().lower(), (sort_dir or "desc").strip().upper()
    if sb not in col_map or sd not in ("ASC", "DESC"):
        raise ValueError(f"Invalid sort params: {sort_by!r} {sort_dir!r}")
    tie = "last_ts DESC, session_id DESC, turn_id DESC" if turn_view else "r.timestamp DESC, r.id DESC"
    return f"{col_map[sb]} {sd}, {tie}"
def build_turn_having(min_turn_requests: int | None = None, min_turn_cost_vnd: float | None = None) -> tuple[str, list[Any]]:
    clauses, args = [], []
    if min_turn_requests is not None and min_turn_requests != "":
        clauses.append("COUNT(*) >= ?")
        args.append(int(min_turn_requests))
    if (mc := _opt_float(min_turn_cost_vnd, "min_turn_cost_vnd")) is not None:
        clauses.append("COALESCE(SUM(r.cost_vnd), 0.0) >= ?")
        args.append(mc)
    return (f" HAVING {' AND '.join(clauses)}" if clauses else ""), args

def build_request_where(
    *, q: str = "", outcome: str = "", leg_id: str = "", cache_status: str = "", request_type: str = "",
    client_id: str = "", tag: str = "", error_class: str = "", trace_id: str = "",
    since: Any = None, since_ts: Any = None, until: Any = None, until_ts: Any = None, warning_code: str = "",
    provider_id: str = "", model_id: str = "", template_id: str = "", session_id: str = "", turn_id: str = "",
    key_fingerprint: str = "", src_proto: str = "", dst_proto: str = "", protocol: str = "", config_version: Any = "",
    status_code: Any = "", exclude_outcome: str = "", exclude_client_id: str = "", exclude_leg_id: str = "",
    exclude_error_class: str = "", exclude_status_code: Any = "", exclude_tag: str = "",
    has_failover: Any = None, has_drift: Any = None, has_warnings: Any = None, has_turn_limit: Any = None,
    has_rc11_recovery: Any = None, protocol_bridged: Any = None, exclude_disconnected: Any = None,
    attempt_kind: str = "", gate_reason: str = "", script_action: str = "", error_code: str = "",
    min_latency_ms: Any = None, max_latency_ms: Any = None, min_cost_vnd: Any = None, max_cost_vnd: Any = None,
    min_tokens: Any = None, max_tokens: Any = None, turn_view: bool = False, ignore_outcome: bool = False,
    exact_session_id: str | None = None, exact_turn_id: str | None = None,
) -> tuple[str, list[Any]]:
    clauses, args = [], []
    if q_clean := str(q or "").strip():
        clauses.append("(" + " OR ".join(f"r.{c} LIKE ? ESCAPE '\\'" for c in Q_SEARCH_COLS) + ")")
        args.extend([like_pattern(q_clean)] * len(Q_SEARCH_COLS))
    for fn, raw_v, neg in (
        (_outcome_clause, "" if ignore_outcome else outcome, False), (_outcome_clause, exclude_outcome, True),
        (_status_clause, status_code, False), (_status_clause, exclude_status_code, True),
    ):
        if (toks := split_csv(raw_v)) and (cl := fn(toks, args, negate=neg)):
            clauses.append(cl)
    for rcol, acol, raw_v, neg in (
        ("r.leg_id", "a.leg_id", leg_id, False), ("r.leg_id", "a.leg_id", exclude_leg_id, True),
        ("r.final_error_class", "a.error_class", error_class, False),
        ("r.final_error_class", "a.error_class", exclude_error_class, True),
    ):
        if toks := split_csv(raw_v):
            p1, p2 = _in_sql(rcol, toks, args, negate=neg), _in_sql(acol, toks, args)
            op = "AND NOT EXISTS" if neg else "OR EXISTS"
            clauses.append(f"({p1} {op} (SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND {p2}))")
    if (cs := str(cache_status or "").strip().lower()) in ("hit", "miss"):
        clauses.append("r.cached_tokens > 0" if cs == "hit" else "r.cached_tokens = 0")
    for col, vals, neg in (
        ("request_type", split_csv(request_type), False), ("client_id", split_csv(client_id), False),
        ("client_id", split_csv(exclude_client_id), True), ("trace_id", split_csv(trace_id), False),
        ("provider_id", split_csv(provider_id), False), ("model_id", split_csv(model_id), False),
        ("template_id", split_csv(template_id), False), ("session_id", split_csv(session_id), False),
        ("turn_id", split_csv(turn_id), False), ("key_fingerprint", split_csv(key_fingerprint), False),
        ("src_proto", split_csv(src_proto), False), ("protocol", split_csv(dst_proto) or split_csv(protocol), False),
        ("config_version", parse_int_csv(config_version, "config_version"), False),
    ):
        if vals:
            clauses.append(_in_sql(f"r.{col}", vals, args, negate=neg))
    for op, raw_b in ((">=", since if since not in (None, "") else since_ts), ("<=", until if until not in (None, "") else until_ts)):
        if raw_b not in (None, ""):
            clauses.append(f"r.timestamp {op} ?")
            args.append(parse_time_bound(raw_b, allow_negative=False))
    if wtoks := split_csv(warning_code):
        win = _in_sql("d.event_code", wtoks, args)
        clauses.append(
            f"EXISTS (SELECT 1 FROM diagnostic_events d WHERE (d.request_log_id = r.id OR d.request_id = r.request_id "
            f"OR (r.trace_id != '' AND d.trace_id = r.trace_id)) AND {win})"
        )
    t_sub, t_type = ("(r.session_id || '::' || r.turn_id)", "turn") if turn_view else ("r.request_id", "request")
    for neg, raw_t in ((False, tag), (True, exclude_tag)):
        if ttoks := split_csv(raw_t):
            args.append(t_type)
            tin = _in_sql("t.tag", ttoks, args)
            op = "NOT EXISTS" if neg else "EXISTS"
            clauses.append(f"{op} (SELECT 1 FROM log_tags t WHERE t.target_type=? AND t.target_id={t_sub} AND {tin})")
    for bval, expr in (
        (parse_opt_bool(has_failover), _FAILOVER_EXPR), (parse_opt_bool(has_drift), "(r.drift_count > 0)"),
        (parse_opt_bool(has_warnings), "(r.warning_count > 0)"), (parse_opt_bool(has_turn_limit), _TURN_LIMIT_EXPR),
        (parse_opt_bool(has_rc11_recovery), _RC11_EXPR), (parse_opt_bool(protocol_bridged), _BRIDGED_EXPR),
    ):
        if bval is not None:
            clauses.append(expr if bval else f"NOT {expr}")
    if parse_opt_bool(exclude_disconnected) is True:
        clauses.append(f"NOT {_DISCONN_EXPR}")
    att_parts = [_in_sql(f"a.{c}", v, args) for c, v in (
        ("attempt_kind", split_csv(attempt_kind)), ("gate_reason", split_csv(gate_reason)),
        ("script_action", split_csv(script_action)), ("error_code", split_csv(error_code)),
    ) if v]
    if att_parts:
        clauses.append(f"EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND {' AND '.join(att_parts)})")
    for op, col, raw_v, nm in (
        (">=", "r.latency_ms", min_latency_ms, "min_latency_ms"), ("<=", "r.latency_ms", max_latency_ms, "max_latency_ms"),
        (">=", "r.cost_vnd", min_cost_vnd, "min_cost_vnd"), ("<=", "r.cost_vnd", max_cost_vnd, "max_cost_vnd"),
        (">=", "r.total_tokens", min_tokens, "min_tokens"), ("<=", "r.total_tokens", max_tokens, "max_tokens"),
    ):
        if (num := _opt_float(raw_v, nm)) is not None:
            clauses.append(f"{col} {op} ?")
            args.append(int(num) if "tokens" in nm else num)
    for col, value in (("session_id", exact_session_id), ("turn_id", exact_turn_id)):
        if value is not None:
            clauses.append(f"r.{col} = ?")
            args.append(value)
    return (f" WHERE {' AND '.join(clauses)}" if clauses else ""), args
