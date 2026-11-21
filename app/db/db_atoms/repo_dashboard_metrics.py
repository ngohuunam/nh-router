"""[ATOM] db/db_atoms/repo_dashboard_metrics — Truy vấn 4 thẻ KPI, Top Leg, Theo Client/Provider & Live Activity.
CLI: internal (via nhctl dashboard summary) | Tool: none | Spec: DESIGN.md §5, UI-SPEC.md §17
Tx: participant | Inputs: (conn: sqlite3.Connection, window_seconds: int) -> Outputs: dict"""
from __future__ import annotations

import sqlite3
import time
from typing import Any


def query_dashboard_summary(conn: sqlite3.Connection, window_seconds: int = 86400) -> dict[str, Any]:
    now = time.time()
    cutoff = now - window_seconds
    live_cutoff = now - 60.0

    agg = conn.execute(
        """SELECT COUNT(*) AS reqs,
            COALESCE(SUM(input_tokens), 0) AS sum_in,
            COALESCE(SUM(cached_tokens), 0) AS sum_cached,
            COALESCE(SUM(output_tokens), 0) AS sum_out,
            COALESCE(SUM(total_tokens), 0) AS sum_tokens,
            COALESCE(SUM(cost_vnd), 0.0) AS actual_cost,
            COALESCE(SUM(official_cost_vnd), 0.0) AS official_cost,
            COALESCE(SUM(saved_vnd), 0.0) AS saved_vnd,
            SUM(CASE WHEN outcome_category='final_error' THEN 1 ELSE 0 END) AS err_total,
            SUM(CASE WHEN outcome_category='final_error' AND final_error_class='5xx' THEN 1 ELSE 0 END) AS err_5xx,
            SUM(CASE WHEN outcome_category='final_error' AND final_error_class='timeout' THEN 1 ELSE 0 END) AS err_timeout,
            SUM(CASE WHEN outcome_category='client_4xx' THEN 1 ELSE 0 END) AS client_4xx
        FROM request_logs WHERE timestamp >= ?""",
        (cutoff,),
    ).fetchone()

    live = conn.execute(
        "SELECT COUNT(*) AS rpm, COALESCE(SUM(total_tokens), 0) AS tpm FROM request_logs WHERE timestamp >= ?",
        (live_cutoff,),
    ).fetchone()

    turn_rows = conn.execute(
        "SELECT SUM(cost_vnd) AS turn_cost FROM request_logs WHERE timestamp >= ? GROUP BY session_id, turn_id",
        (cutoff,),
    ).fetchall()
    turn_costs = [float(r["turn_cost"] or 0.0) for r in turn_rows]

    reqs = int(agg["reqs"] or 0)
    sum_in = int(agg["sum_in"] or 0)
    sum_cached = int(agg["sum_cached"] or 0)
    sum_tokens = int(agg["sum_tokens"] or 0)
    actual_cost = float(agg["actual_cost"] or 0.0)
    hit_pct = round(sum_cached * 100.0 / (sum_in + sum_cached), 1) if (sum_in + sum_cached) > 0 else 0.0

    recent_requests = [
        dict(r)
        for r in conn.execute(
            "SELECT request_id, timestamp, request_type, client_label, path_summary, outcome_category, "
            "status_code, latency_ms, input_tokens, cached_tokens, output_tokens, cost_vnd "
            "FROM request_logs ORDER BY timestamp DESC LIMIT 8"
        ).fetchall()
    ]
    recent_turns = [
        dict(r)
        for r in conn.execute(
            """WITH recent_keys AS (
                SELECT DISTINCT session_id, turn_id
                FROM request_logs
                ORDER BY timestamp DESC
                LIMIT 200
            )
            SELECT r.session_id, r.turn_id, MIN(r.timestamp) AS started_at, MAX(r.client_label) AS client_label,
                COUNT(*) AS request_count, SUM(r.total_tokens) AS total_tokens, SUM(r.cost_vnd) AS cost_vnd,
                SUM(CASE WHEN r.outcome_category='final_error' THEN 1 ELSE 0 END) AS error_count
            FROM request_logs r
            JOIN recent_keys k ON r.session_id = k.session_id AND r.turn_id = k.turn_id
            GROUP BY r.session_id, r.turn_id
            ORDER BY MAX(r.timestamp) DESC
            LIMIT 5"""
        ).fetchall()
    ]

    return {
        "kpis": {
            "cache_hit": {
                "hit_rate_pct": hit_pct, "cached_tokens": sum_cached,
                "saved_vnd": round(float(agg["saved_vnd"] or 0.0), 2),
                "total_requests": reqs, "total_tokens": sum_tokens,
                "live_rpm": int(live["rpm"] or 0), "live_tpm": int(live["tpm"] or 0),
            },
            "cost_today": {
                "actual_cost_vnd": round(actual_cost, 2),
                "no_cache_cost_vnd": round(float(agg["official_cost"] or 0.0), 2),
                "cost_per_1m_tokens_vnd": round(actual_cost * 1_000_000 / sum_tokens, 2) if sum_tokens else 0.0,
                "cost_per_req_vnd": round(actual_cost / reqs, 2) if reqs else 0.0,
            },
            "errors_24h": {
                "total_router_errors": int(agg["err_total"] or 0),
                "errors_5xx": int(agg["err_5xx"] or 0),
                "errors_timeout": int(agg["err_timeout"] or 0),
                "client_4xx": int(agg["client_4xx"] or 0),
                "error_rate_pct": round(int(agg["err_total"] or 0) * 100.0 / reqs, 2) if reqs else 0.0,
            },
            "cost_per_turn": {
                "avg_cost_per_turn_vnd": round(sum(turn_costs) / len(turn_costs), 2) if turn_costs else 0.0,
                "total_turns": len(turn_costs),
                "max_turn_cost_vnd": round(max(turn_costs, default=0.0), 2),
            },
        },
        "live_activity": {"requests": recent_requests, "turns": recent_turns},
    }
