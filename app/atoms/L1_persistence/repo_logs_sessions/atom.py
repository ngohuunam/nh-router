"""[ATOM] L1_persistence/repo_logs_sessions — Session-level log aggregation, turn drill-down, and export batches
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, filter params -> Outputs: session log dicts and export batches
"""
from __future__ import annotations

import math
import sqlite3
from collections.abc import Iterator, Sequence
from typing import Any

from app.atoms.L1_persistence.logs_filter_spec import TURN_AGG_SELECT, build_request_where, cache_pct
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_session_limit_usage, enrich_turn_limit_usage
from app.atoms.L1_persistence.repo_logs_write import _rows

SESSION_SORT_COLS: dict[str, str] = {
    "timestamp": "last_at",
    "latency_ms": "latency_ms",
    "cost_vnd": "cost_vnd",
    "total_tokens": "total_tokens",
    "input_tokens": "input_tokens",
    "cached_tokens": "cached_tokens",
    "warning_count": "warning_count",
    "drift_count": "drift_count",
    "request_count": "request_count",
    "turn_count": "turn_count",
    "cache_pct": "CASE WHEN input_tokens > 0 THEN (cached_tokens * 100.0 / input_tokens) ELSE -1.0 END",
}

SESSION_AGG_SELECT = (
    "SELECT r.session_id,"
    "COALESCE(MAX(NULLIF(r.session_source,'')),'') AS session_source,"
    "MIN(r.timestamp) AS started_at,MAX(r.timestamp) AS last_at,"
    "MAX(r.client_id) AS client_id,MAX(r.client_label) AS client_label,"
    "COUNT(DISTINCT r.turn_id) AS turn_count,COUNT(*) AS request_count,"
    "SUM(CASE WHEN r.status_code BETWEEN 200 AND 299 THEN 1 ELSE 0 END) AS ok_request_count,"
    "GROUP_CONCAT(DISTINCT r.request_type) AS request_types_csv,"
    "GROUP_CONCAT(DISTINCT NULLIF(r.provider_id,'')) AS providers_csv,"
    "GROUP_CONCAT(DISTINCT NULLIF(r.leg_id,'')) AS legs_csv,"
    "COALESCE(MAX(NULLIF(r.src_proto,'')),'') AS src_proto,"
    "COALESCE(MAX(NULLIF(r.protocol,'')),'') AS protocol,"
    "COALESCE(SUM(r.input_tokens),0) AS input_tokens,"
    "COALESCE(SUM(r.cached_tokens),0) AS cached_tokens,"
    "COALESCE(SUM(r.cache_write_tokens),0) AS cache_write_tokens,"
    "COALESCE(SUM(r.reasoning_tokens),0) AS reasoning_tokens,"
    "COALESCE(SUM(r.output_tokens),0) AS output_tokens,"
    "COALESCE(SUM(r.total_tokens),0) AS total_tokens,"
    "COALESCE(SUM(r.cost_vnd),0.0) AS cost_vnd,"
    "COALESCE(SUM(r.latency_ms),0.0) AS latency_ms,"
    "COALESCE(SUM(r.warning_count),0) AS warning_count,"
    "COALESCE(SUM(r.drift_count),0) AS drift_count,"
    "GROUP_CONCAT(DISTINCT NULLIF(r.final_error_class,'')) AS error_classes_csv,"
    "SUM(CASE WHEN r.outcome_category='recovered' THEN 1 ELSE 0 END) AS recovered_count,"
    "SUM(CASE WHEN r.outcome_category='gate_blocked_all' THEN 1 ELSE 0 END) AS gate_blocked_count,"
    "SUM(CASE WHEN r.outcome_category='client_4xx' THEN 1 ELSE 0 END) AS client_4xx_count,"
    "SUM(CASE WHEN r.outcome_category='unassigned_type' THEN 1 ELSE 0 END) AS unassigned_count,"
    "SUM(CASE WHEN r.outcome_category='client_disabled' THEN 1 ELSE 0 END) AS client_disabled_count,"
    "SUM(CASE WHEN r.final_error_class='client_disconnected' OR r.status_code=499 THEN 1 ELSE 0 END) AS disconnected_count,"
    "SUM(CASE WHEN r.outcome_category IN ('final_error','gate_blocked_all','client_4xx','client_disabled','unassigned_type') "
    "THEN 1 ELSE 0 END) AS err_cnt"
)


def _opt_float(val: Any, name: str) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool) or not math.isfinite(f := float(val)):
        raise ValueError(f"Invalid {name}: {val!r}")
    return f


def build_session_order_by(sort_by: str = "timestamp", sort_dir: str = "desc") -> str:
    sb, sd = (sort_by or "timestamp").strip().lower(), (sort_dir or "desc").strip().upper()
    if sb not in SESSION_SORT_COLS or sd not in ("ASC", "DESC"):
        raise ValueError(f"Invalid session sort params: {sort_by!r} {sort_dir!r}")
    return f"{SESSION_SORT_COLS[sb]} {sd}, last_at DESC, session_id DESC"


def build_session_having(
    min_session_requests: int | None = None,
    min_session_cost_vnd: float | None = None,
) -> tuple[str, list[Any]]:
    clauses, args = [], []
    if min_session_requests is not None and min_session_requests != "":
        val = int(min_session_requests)
        if val < 1:
            raise ValueError("min_session_requests must be >= 1")
        clauses.append("COUNT(*) >= ?")
        args.append(val)
    if (mc := _opt_float(min_session_cost_vnd, "min_session_cost_vnd")) is not None:
        clauses.append("COALESCE(SUM(r.cost_vnd), 0.0) >= ?")
        args.append(mc)
    return (f" HAVING {' AND '.join(clauses)}" if clauses else ""), args


def _with_non_empty_sid(where: str) -> str:
    return f"{where} AND r.session_id != ''" if where else " WHERE r.session_id != ''"


def _split_non_empty(raw: Any) -> list[str]:
    return [x for x in str(raw or "").split(",") if x]


def _format_session_row(it: dict[str, Any]) -> dict[str, Any]:
    it["cache_pct"] = cache_pct(it["cached_tokens"], it["input_tokens"])
    it["session_status"] = "error" if it.pop("err_cnt", 0) > 0 else "ok"
    it["request_types"] = _split_non_empty(it.pop("request_types_csv", "")) or ["TEXT_TOOL"]
    it["providers"] = _split_non_empty(it.pop("providers_csv", ""))
    it["legs"] = _split_non_empty(it.pop("legs_csv", ""))
    it["error_classes"] = _split_non_empty(it.pop("error_classes_csv", ""))
    return it


def _build_session_query(
    *, session_scope: str, min_session_requests: int | None, min_session_cost_vnd: float | None,
    sort_by: str, sort_dir: str, filters: dict[str, Any],
) -> tuple[str, str, str, list[Any]]:
    if session_scope not in ("requests", "sessions"):
        raise ValueError(f"Invalid session_scope: {session_scope!r}")
    where, args = build_request_where(**filters)
    eff_where = _with_non_empty_sid(where)
    having, h_args = build_session_having(min_session_requests, min_session_cost_vnd)
    order_sql = build_session_order_by(sort_by, sort_dir)
    q_args = [*args, *h_args]
    if session_scope == "sessions" and where:
        cte = f"WITH matched_sessions AS (SELECT DISTINCT r.session_id FROM request_logs r{eff_where}) "
        base = (
            f"{SESSION_AGG_SELECT} FROM request_logs r "
            f"JOIN matched_sessions ms ON ms.session_id = r.session_id "
            f"GROUP BY r.session_id{having}"
        )
    else:
        cte = ""
        base = f"{SESSION_AGG_SELECT} FROM request_logs r{eff_where} GROUP BY r.session_id{having}"
    return cte, base, order_sql, q_args


def query_session_logs(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50,
    sort_by: str = "timestamp", sort_dir: str = "desc", include_summary: bool = True,
    session_scope: str = "requests", min_session_requests: int | None = None,
    min_session_cost_vnd: float | None = None, **filters: Any,
) -> dict[str, Any]:
    pg, ps = max(1, int(page)), min(200, max(1, int(page_size)))
    cte, base, order_sql, q_args = _build_session_query(
        session_scope=session_scope, min_session_requests=min_session_requests,
        min_session_cost_vnd=min_session_cost_vnd, sort_by=sort_by, sort_dir=sort_dir, filters=filters,
    )
    summary: dict[str, Any] | None = None
    if include_summary:
        agg = conn.execute(
            f"{cte}SELECT COUNT(*), COALESCE(SUM(turn_count), 0), COALESCE(SUM(request_count), 0), "
            f"COALESCE(SUM(cost_vnd), 0.0), COALESCE(SUM(cached_tokens), 0), COALESCE(SUM(input_tokens), 0) "
            f"FROM ({base})",
            q_args,
        ).fetchone()
        total, sum_turns, sum_reqs = int(agg[0]), int(agg[1]), int(agg[2])
        sum_cost, sum_cached, sum_inp = float(agg[3]), int(agg[4]), int(agg[5])
        summary = {
            "total_sessions": total,
            "total_turns": sum_turns,
            "total_requests": sum_reqs,
            "total_cost_vnd": round(sum_cost, 4),
            "avg_cache_pct": cache_pct(sum_cached, sum_inp) or 0.0,
            "avg_cost_per_session_vnd": round(sum_cost / total, 4) if total else 0.0,
        }
    else:
        total = int(conn.execute(f"{cte}SELECT COUNT(*) FROM ({base})", q_args).fetchone()[0])
    items = _rows(conn.execute(
        f"{cte}SELECT * FROM ({base}) ORDER BY {order_sql} LIMIT ? OFFSET ?",
        [*q_args, ps, (pg - 1) * ps],
    ))
    for it in items:
        _format_session_row(it)
    enrich_session_limit_usage(conn, items)
    return {"total": total, "summary": summary, "items": items}


def _turn_tags(conn: sqlite3.Connection, ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    if not ids:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    ph = ",".join("?" * len(ids))
    sql = f"SELECT target_id, tag, color_index FROM log_tags WHERE target_type='turn' AND target_id IN ({ph}) ORDER BY id ASC"
    for tid, tg, col in conn.execute(sql, list(ids)).fetchall():
        out.setdefault(str(tid), []).append({"tag": str(tg), "color_index": int(col)})
    return out


def query_session_turns(
    conn: sqlite3.Connection, session_id: str, *, offset: int = 0, limit: int = 20, **extra_filters: Any,
) -> dict[str, Any]:
    off, lim = max(0, int(offset)), min(200, max(1, int(limit)))
    clean_extra = {k: v for k, v in extra_filters.items() if k != "session_id"}
    where, args = build_request_where(session_id=session_id, turn_view=True, **clean_extra)
    tot = _rows(conn.execute(
        "SELECT COUNT(DISTINCT r.turn_id) AS turn_count, COUNT(*) AS request_count, "
        "COALESCE(SUM(r.input_tokens),0) AS input_tokens, COALESCE(SUM(r.cached_tokens),0) AS cached_tokens, "
        "COALESCE(SUM(r.cache_write_tokens),0) AS cache_write_tokens, COALESCE(SUM(r.reasoning_tokens),0) AS reasoning_tokens, "
        "COALESCE(SUM(r.output_tokens),0) AS output_tokens, COALESCE(SUM(r.total_tokens),0) AS total_tokens, "
        f"COALESCE(SUM(r.cost_vnd),0.0) AS cost_vnd, COALESCE(SUM(r.latency_ms),0.0) AS latency_ms FROM request_logs r{where}",
        args,
    ))[0]
    base = f"{TURN_AGG_SELECT} FROM request_logs r{where} GROUP BY r.session_id, r.turn_id"
    items = _rows(conn.execute(
        f"SELECT * FROM ({base}) ORDER BY last_ts DESC, session_id DESC, turn_id DESC LIMIT ? OFFSET ?",
        [*args, lim, off],
    ))
    tmap = _turn_tags(conn, [f"{it['session_id']}::{it['turn_id']}" for it in items])
    for it in items:
        it["cache_pct"] = cache_pct(it["cached_tokens"], it["input_tokens"])
        it["turn_status"] = "error" if it.pop("err_cnt", 0) > 0 else "ok"
        it["request_types"] = _split_non_empty(it.pop("request_types_csv", "")) or ["TEXT_TOOL"]
        it["error_classes"] = _split_non_empty(it.pop("error_classes_csv", ""))
        it.pop("last_ts", None)
        it["tags"] = tmap.get(f"{it['session_id']}::{it['turn_id']}", [])
    enrich_turn_limit_usage(conn, items)
    return {"items": items, "session_totals": tot}


def iter_export_session_batches(
    conn: sqlite3.Connection, lim: int, bs: int, sort_by: str, sort_dir: str,
    session_scope: str, min_session_requests: int | None, min_session_cost_vnd: float | None,
    filters: dict[str, Any],
) -> Iterator[list[dict[str, Any]]]:
    cte, base, order_sql, q_args = _build_session_query(
        session_scope=session_scope, min_session_requests=min_session_requests,
        min_session_cost_vnd=min_session_cost_vnd, sort_by=sort_by, sort_dir=sort_dir, filters=filters,
    )
    cur = conn.execute(f"{cte}SELECT * FROM ({base}) ORDER BY {order_sql} LIMIT ?", [*q_args, lim])
    cols = [d[0] for d in cur.description]
    while raw := cur.fetchmany(bs):
        batch = [_format_session_row(dict(zip(cols, r))) for r in raw]
        yield enrich_session_limit_usage(conn, batch)
