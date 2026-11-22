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
            SUM(CASE WHEN outcome_category='client_4xx' THEN 1 ELSE 0 END) AS client_4xx,
            SUM(CASE WHEN outcome_category='gate_blocked_all' THEN 1 ELSE 0 END) AS gate_blocked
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
    sum_out = int(agg["sum_out"] or 0)
    sum_tokens = int(agg["sum_tokens"] or 0)
    actual_cost = float(agg["actual_cost"] or 0.0)
    hit_pct = round(sum_cached * 100.0 / (sum_in + sum_cached), 1) if (sum_in + sum_cached) > 0 else 0.0

    recent_requests = [
        dict(r)
        for r in conn.execute(
            "SELECT request_id, timestamp, request_type, client_id, client_label, path_summary, outcome_category, "
            "status_code, latency_ms, input_tokens, cached_tokens, output_tokens, cost_vnd, final_error_message "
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
                SUM(CASE WHEN r.outcome_category='final_error' THEN 1 ELSE 0 END) AS error_count,
                SUM(CASE WHEN r.outcome_category='recovered' THEN 1 ELSE 0 END) AS recovered_count
            FROM request_logs r
            JOIN recent_keys k ON r.session_id = k.session_id AND r.turn_id = k.turn_id
            GROUP BY r.session_id, r.turn_id
            ORDER BY MAX(r.timestamp) DESC
            LIMIT 5"""
        ).fetchall()
    ]

    by_client = [
        {
            "client_id": r["client_id"], "client_label": r["client_label"] or r["client_id"],
            "requests": int(r["requests"] or 0), "cost_vnd": round(float(r["cost_vnd"] or 0.0), 2),
            "share_pct": round(int(r["requests"] or 0) * 100.0 / reqs, 1) if reqs else 0.0,
        }
        for r in conn.execute(
            "SELECT client_id, MAX(client_label) AS client_label, COUNT(*) AS requests, COALESCE(SUM(cost_vnd), 0.0) AS cost_vnd "
            "FROM request_logs WHERE timestamp >= ? GROUP BY client_id ORDER BY requests DESC LIMIT 6",
            (cutoff,),
        ).fetchall()
    ]
    by_type = []
    for r in conn.execute(
        "SELECT request_type, COUNT(*) AS requests, "
        "SUM(CASE WHEN outcome_category IN ('success','recovered') THEN 1 ELSE 0 END) AS ok_cnt, "
        "COALESCE(SUM(input_tokens), 0) AS s_in, COALESCE(SUM(cached_tokens), 0) AS s_cac "
        "FROM request_logs WHERE timestamp >= ? GROUP BY request_type ORDER BY requests DESC",
        (cutoff,),
    ).fetchall():
        cnt = int(r["requests"] or 0)
        denom = int(r["s_in"] or 0) + int(r["s_cac"] or 0)
        by_type.append({
            "request_type": r["request_type"], "requests": cnt,
            "share_pct": round(cnt * 100.0 / reqs, 1) if reqs else 0.0,
            "success_rate_pct": round(int(r["ok_cnt"] or 0) * 100.0 / cnt, 1) if cnt else 100.0,
            "cache_hit_pct": round(int(r["s_cac"] or 0) * 100.0 / denom, 1) if denom > 0 else None,
        })

    prov_spend = {
        r["provider_id"]: float(r["cost_vnd"] or 0.0)
        for r in conn.execute(
            "SELECT provider_id, COALESCE(SUM(cost_vnd), 0.0) AS cost_vnd "
            "FROM request_logs WHERE timestamp >= ? AND provider_id != '' GROUP BY provider_id",
            (cutoff,),
        ).fetchall()
    }
    by_provider = [
        {
            "id": p["id"], "name": p["name"], "status": p["status"], "billing_mode": p["billing_mode"],
            "cost_vnd": round(prov_spend.get(p["id"], 0.0), 2),
            "last_balance_vnd": p["last_balance_vnd"], "last_balance_at": p["last_balance_at"],
            "quota_limit": float(p["quota_limit"] or 0.0), "quota_used_api": p["quota_used_api"],
            "plan_name": p["plan_name"],
        }
        for p in conn.execute(
            "SELECT id, name, status, billing_mode, last_balance_vnd, last_balance_at, quota_limit, quota_used_api, plan_name "
            "FROM providers ORDER BY created_at ASC"
        ).fetchall()
    ]
    top_legs = []
    for r in conn.execute(
        "SELECT leg_id, COUNT(*) AS requests, SUM(CASE WHEN outcome_category='final_error' THEN 1 ELSE 0 END) AS errs, "
        "COALESCE(SUM(input_tokens), 0) AS s_in, COALESCE(SUM(cached_tokens), 0) AS s_cac, COALESCE(SUM(cost_vnd), 0.0) AS cost_vnd "
        "FROM request_logs WHERE timestamp >= ? AND leg_id != '' GROUP BY leg_id ORDER BY requests DESC LIMIT 5",
        (cutoff,),
    ).fetchall():
        cnt = int(r["requests"] or 0)
        denom = int(r["s_in"] or 0) + int(r["s_cac"] or 0)
        top_legs.append({
            "leg_id": r["leg_id"], "requests": cnt,
            "error_rate_pct": round(int(r["errs"] or 0) * 100.0 / cnt, 1) if cnt else 0.0,
            "cache_hit_pct": round(int(r["s_cac"] or 0) * 100.0 / denom, 1) if denom > 0 else 0.0,
            "cost_vnd": round(float(r["cost_vnd"] or 0.0), 2),
        })

    bucket_sec = max(1.0, window_seconds / 24.0)
    bucket_rows = {
        int(r["b"]): r
        for r in conn.execute(
            "SELECT MIN(23, MAX(0, CAST((timestamp - ?) / ? AS INTEGER))) AS b, COUNT(*) AS reqs, "
            "SUM(CASE WHEN outcome_category='final_error' THEN 1 ELSE 0 END) AS errs, "
            "SUM(CASE WHEN outcome_category='final_error' AND final_error_class='5xx' THEN 1 ELSE 0 END) AS err_5xx, "
            "COALESCE(SUM(cost_vnd), 0.0) AS actual_cost, COALESCE(SUM(official_cost_vnd), 0.0) AS no_cache_cost, "
            "COALESCE(SUM(input_tokens), 0) AS s_in, COALESCE(SUM(cached_tokens), 0) AS s_cac, COALESCE(SUM(output_tokens), 0) AS s_out "
            "FROM request_logs WHERE timestamp >= ? GROUP BY b ORDER BY b ASC",
            (cutoff, bucket_sec, cutoff),
        ).fetchall()
    }
    bucket_mins = max(1.0, bucket_sec / 60.0)
    chart_series = []
    for idx in range(24):
        br = bucket_rows.get(idx)
        c_req = int(br["reqs"] or 0) if br else 0
        c_err = int(br["errs"] or 0) if br else 0
        c_in = int(br["s_in"] or 0) if br else 0
        c_cac = int(br["s_cac"] or 0) if br else 0
        denom = c_in + c_cac
        chart_series.append({
            "bucket_ts": cutoff + idx * bucket_sec,
            "rpm": round(c_req / bucket_mins, 2),
            "error_pct": round(c_err * 100.0 / c_req, 1) if c_req else 0.0,
            "errors_5xx": int(br["err_5xx"] or 0) if br else 0,
            "actual_cost_vnd": round(float(br["actual_cost"] or 0.0), 2) if br else 0.0,
            "no_cache_cost_vnd": round(float(br["no_cache_cost"] or 0.0), 2) if br else 0.0,
            "cache_hit_pct": round(c_cac * 100.0 / denom, 1) if denom > 0 else 0.0,
            "input_tokens": c_in, "cached_tokens": c_cac, "output_tokens": int(br["s_out"] or 0) if br else 0,
        })
    recent_versions = [
        dict(v)
        for v in conn.execute(
            "SELECT version, diff_summary, committed_by, committed_at FROM routing_versions ORDER BY version DESC LIMIT 3"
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
                "errors_4xx": int(agg["client_4xx"] or 0),
                "gate_blocked": int(agg["gate_blocked"] or 0),
                "error_rate_pct": round(int(agg["err_total"] or 0) * 100.0 / reqs, 2) if reqs else 0.0,
            },
            "cost_per_turn": {
                "avg_cost_per_turn_vnd": round(sum(turn_costs) / len(turn_costs), 2) if turn_costs else 0.0,
                "total_turns": len(turn_costs),
                "max_turn_cost_vnd": round(max(turn_costs, default=0.0), 2),
            },
        },
        "token_summary": {"input": sum_in, "output": sum_out, "cache_read": sum_cached, "cache_write": 0},
        "live_activity": {"requests": recent_requests, "turns": recent_turns},
        "by_client": by_client, "by_type": by_type, "by_provider": by_provider,
        "top_legs": top_legs, "chart_series": chart_series, "recent_versions": recent_versions,
    }
