"""[ATOM] L1_persistence/repo_logs_query — Paginated request/turn log queries, details, and export re-export
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, filter params -> Outputs: dict, str
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.atoms.L1_persistence.logs_filter_spec import (
    TURN_AGG_SELECT,
    build_order_by,
    build_request_where,
    build_turn_having,
    cache_pct,
)
from app.atoms.L1_persistence.repo_logs_export_facets import (
    _csv_cell,
    export_logs,
    fetch_tags_map,
    format_turn_row,
    query_turn_requests,
)
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_request_limit_usage, enrich_turn_limit_usage
from app.atoms.L1_persistence.repo_logs_write import _rows

_cache_pct = cache_pct
_build_where = build_request_where
_tags_map = fetch_tags_map


def query_request_logs(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50,
    sort_by: str = "timestamp", sort_dir: str = "desc", include_summary: bool = True, **filters: Any,
) -> dict[str, Any]:
    pg, ps = max(1, int(page)), min(200, max(1, int(page_size)))
    where, args = build_request_where(**filters)
    order_sql = build_order_by(sort_by, sort_dir, turn_view=False)
    summary: dict[str, Any] | None = None
    if include_summary:
        agg = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
            "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END), 0), "
            f"COALESCE(SUM(cost_vnd), 0.0), COALESCE(SUM(cached_tokens), 0), COALESCE(SUM(input_tokens), 0) FROM request_logs r{where}",
            args,
        ).fetchone()
        total, errs, tot_cost, s_cached, s_inp = int(agg[0]), int(agg[1]), float(agg[2]), int(agg[3]), int(agg[4])
        p95 = 0.0
        if total > 0:
            p95 = float(conn.execute(
                f"SELECT latency_ms FROM request_logs r{where} ORDER BY latency_ms ASC LIMIT 1 OFFSET ?",
                [*args, int(0.95 * (total - 1))],
            ).fetchone()[0])
        summary = {
            "total_requests": total,
            "error_rate_pct": round(errs / total * 100.0, 2) if total else 0.0,
            "p95_latency_ms": round(p95, 2),
            "total_cost_vnd": round(tot_cost, 4),
            "cache_hit_pct": cache_pct(s_cached, s_inp) or 0.0,
        }
    else:
        total = int(conn.execute(f"SELECT COUNT(*) FROM request_logs r{where}", args).fetchone()[0])
    items = _rows(conn.execute(
        f"SELECT r.* FROM request_logs r{where} ORDER BY {order_sql} LIMIT ? OFFSET ?",
        [*args, ps, (pg - 1) * ps],
    ))
    tmap = fetch_tags_map(conn, "request", [it["request_id"] for it in items])
    for it in items:
        it["cache_pct"], it["tags"] = cache_pct(it["cached_tokens"], it["input_tokens"]), tmap.get(it["request_id"], [])
    enrich_request_limit_usage(conn, items)
    return {"total": total, "summary": summary, "items": items}


def query_turn_logs(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50,
    sort_by: str = "timestamp", sort_dir: str = "desc", include_summary: bool = True,
    turn_scope: str = "requests", min_turn_requests: int | None = None, min_turn_cost_vnd: float | None = None,
    **filters: Any,
) -> dict[str, Any]:
    if turn_scope not in ("requests", "turns"):
        raise ValueError(f"Invalid turn_scope: {turn_scope!r}")
    pg, ps = max(1, int(page)), min(200, max(1, int(page_size)))
    where, args = build_request_where(**filters, turn_view=True)
    having, h_args = build_turn_having(min_turn_requests, min_turn_cost_vnd)
    order_sql = build_order_by(sort_by, sort_dir, turn_view=True)
    q_args = [*args, *h_args]
    if turn_scope == "turns" and where:
        cte = f"WITH matched_turns AS (SELECT DISTINCT r.session_id, r.turn_id FROM request_logs r{where}) "
        base = (
            f"{TURN_AGG_SELECT} FROM request_logs r "
            f"JOIN matched_turns mt ON mt.session_id = r.session_id AND mt.turn_id = r.turn_id "
            f"GROUP BY r.session_id, r.turn_id{having}"
        )
    else:
        cte = ""
        base = f"{TURN_AGG_SELECT} FROM request_logs r{where} GROUP BY r.session_id, r.turn_id{having}"
    summary: dict[str, Any] | None = None
    if include_summary:
        agg = conn.execute(
            f"{cte}SELECT COUNT(*), COALESCE(SUM(cost_vnd), 0.0), COALESCE(SUM(cached_tokens), 0), "
            f"COALESCE(SUM(input_tokens), 0) FROM ({base})",
            q_args,
        ).fetchone()
        total, sum_cost, sum_cached, sum_inp = int(agg[0]), float(agg[1]), int(agg[2]), int(agg[3])
        summary = {
            "total_turns": total,
            "avg_cache_pct": cache_pct(sum_cached, sum_inp) or 0.0,
            "avg_cost_per_turn_vnd": round(sum_cost / total, 4) if total else 0.0,
        }
    else:
        total = int(conn.execute(f"{cte}SELECT COUNT(*) FROM ({base})", q_args).fetchone()[0])
    items = _rows(conn.execute(
        f"{cte}SELECT * FROM ({base}) ORDER BY {order_sql} LIMIT ? OFFSET ?",
        [*q_args, ps, (pg - 1) * ps],
    ))
    tmap = fetch_tags_map(conn, "turn", [f"{it['session_id']}::{it['turn_id']}" for it in items])
    for it in items:
        format_turn_row(it, tmap)
    enrich_turn_limit_usage(conn, items)
    return {"total": total, "summary": summary, "items": items}


def get_request_detail(conn: sqlite3.Connection, request_id: str) -> dict[str, Any] | None:
    rows = _rows(conn.execute("SELECT * FROM request_logs WHERE request_id = ?", (request_id,)))
    if not rows:
        return None
    d = rows[0]
    d["cache_pct"] = cache_pct(d["cached_tokens"], d["input_tokens"])
    d["attempts"] = _rows(
        conn.execute("SELECT * FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no ASC, id ASC", (d["id"],))
    )
    d["tags"] = fetch_tags_map(conn, "request", [request_id]).get(request_id, [])
    enrich_request_limit_usage(conn, [d])
    return d


def get_turn_requests(
    conn: sqlite3.Connection, session_id: str, turn_id: str, *, offset: int = 0, limit: int = 10,
    q: str = "", outcome: str = "", error_class: str = "", leg_id: str = "", **extra_filters: Any,
) -> dict[str, Any]:
    return query_turn_requests(
        conn, session_id, turn_id, offset=offset, limit=limit,
        q=q, outcome=outcome, error_class=error_class, leg_id=leg_id, **extra_filters,
    )
