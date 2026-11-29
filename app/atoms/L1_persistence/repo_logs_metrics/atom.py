"""[ATOM] L1_persistence/repo_logs_metrics — Dashboard KPI metrics, time-series, and leg stats queries
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, window_seconds, leg_id -> Outputs: dict
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.atoms.L1_persistence.logs_filter_spec import split_csv
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_request_limit_usage
from app.atoms.L1_persistence.repo_logs_query import _cache_pct, query_turn_logs
from app.atoms.L1_persistence.repo_logs_sessions import query_session_logs
from app.atoms.L1_persistence.repo_logs_write import _rows, _ts


def query_dashboard_metrics(
    conn: sqlite3.Connection,
    window_seconds: int = 86400,
    *,
    now: float | None = None,
    client_id: str = "",
) -> dict[str, Any]:
    ts, win = _ts(now), max(60, int(window_seconds))
    cut, cids = ts - win, split_csv(client_id)
    cf = f" AND client_id IN ({','.join('?' * len(cids))})" if cids else ""
    cfr = f" AND r.client_id IN ({','.join('?' * len(cids))})" if cids else ""
    ca = tuple(cids)
    w = _rows(
        conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(input_tokens),0) AS inp, "
            "COALESCE(SUM(cached_tokens),0) AS cached, COALESCE(SUM(output_tokens),0) AS out, "
            "COALESCE(SUM(total_tokens),0) AS tot, COALESCE(SUM(cost_vnd),0.0) AS cost, "
            "COALESCE(SUM(saved_vnd),0.0) AS saved, "
            "COALESCE(SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
            "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END),0) AS r_err, "
            "COALESCE(SUM(CASE WHEN final_error_class='5xx' THEN 1 ELSE 0 END),0) AS e5, "
            "COALESCE(SUM(CASE WHEN final_error_class='timeout' THEN 1 ELSE 0 END),0) AS eto, "
            "COALESCE(SUM(CASE WHEN outcome_category='client_4xx' THEN 1 ELSE 0 END),0) AS c4, "
            "COALESCE(SUM(CASE WHEN final_error_class='4xx' THEN 1 ELSE 0 END),0) AS e4, "
            "COALESCE(SUM(CASE WHEN outcome_category='gate_blocked_all' THEN 1 ELSE 0 END),0) AS gb "
            f"FROM request_logs WHERE timestamp >= ?{cf}",
            (cut, *ca),
        )
    )[0]
    cnt, inp, cached, out, tot = int(w["cnt"]), int(w["inp"]), int(w["cached"]), int(w["out"]), int(w["tot"])
    cost, saved = float(w["cost"]), float(w["saved"])
    live = conn.execute(
        f"SELECT COUNT(*), COALESCE(SUM(total_tokens),0) FROM request_logs WHERE timestamp >= ?{cf}",
        (ts - 60.0, *ca),
    ).fetchone()
    turns_agg = conn.execute(
        "SELECT COUNT(*), COALESCE(AVG(tc),0.0), COALESCE(MAX(tc),0.0) FROM "
        f"(SELECT SUM(cost_vnd) AS tc FROM request_logs WHERE timestamp >= ?{cf} GROUP BY session_id, turn_id)",
        (cut, *ca),
    ).fetchone()
    by_cli = _rows(
        conn.execute(
            "SELECT client_id, MAX(client_label) AS client_label, COUNT(*) AS requests, "
            "COALESCE(SUM(cost_vnd),0.0) AS cost_vnd FROM request_logs "
            f"WHERE timestamp >= ?{cf} GROUP BY client_id ORDER BY requests DESC",
            (cut, *ca),
        )
    )
    for c in by_cli:
        c["share_pct"] = round(c["requests"] / cnt * 100.0, 2) if cnt else 0.0
    by_type = _rows(
        conn.execute(
            "SELECT request_type, COUNT(*) AS requests, "
            "SUM(CASE WHEN outcome_category IN ('success','recovered') THEN 1 ELSE 0 END) AS ok_cnt, "
            "COALESCE(SUM(cached_tokens),0) AS cached, COALESCE(SUM(input_tokens),0) AS inp "
            f"FROM request_logs WHERE timestamp >= ?{cf} GROUP BY request_type",
            (cut, *ca),
        )
    )
    for t in by_type:
        t["share_pct"] = round(t["requests"] / cnt * 100.0, 2) if cnt else 0.0
        t["success_rate_pct"] = round(t.pop("ok_cnt") / t["requests"] * 100.0, 2) if t["requests"] else 0.0
        t["cache_hit_pct"] = _cache_pct(t.pop("cached"), t.pop("inp"))
    by_prov = _rows(
        conn.execute(
            "SELECT p.id, p.name, p.status, p.billing_mode, COALESCE(SUM(r.cost_vnd),0.0) AS cost_vnd, "
            "p.last_balance_vnd, p.quota_limit, p.quota_used_api, p.plan_name FROM providers p "
            f"LEFT JOIN request_logs r ON r.provider_id = p.id AND r.timestamp >= ?{cfr} "
            "GROUP BY p.id ORDER BY cost_vnd DESC, p.name ASC",
            (cut, *ca),
        )
    )
    top_legs = _rows(
        conn.execute(
            "SELECT leg_id, COUNT(*) AS requests, "
            "SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
            "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END) AS errs, "
            "COALESCE(SUM(cached_tokens),0) AS cached, COALESCE(SUM(input_tokens),0) AS inp, "
            "COALESCE(SUM(cost_vnd),0.0) AS cost_vnd FROM request_logs "
            f"WHERE timestamp >= ? AND leg_id != ''{cf} GROUP BY leg_id ORDER BY requests DESC LIMIT 10",
            (cut, *ca),
        )
    )
    for lg in top_legs:
        err_cnt = int(lg.pop("errs") or 0)
        lg["errors"] = err_cnt
        lg["error_rate_pct"] = round(err_cnt / lg["requests"] * 100.0, 2) if lg["requests"] else 0.0
        lg["cache_hit_pct"] = _cache_pct(lg.pop("cached"), lg.pop("inp")) or 0.0
    series: list[dict[str, Any]] = []
    if cnt > 0:
        step = win / 24.0
        bucket_rows = _rows(
            conn.execute(
                "SELECT MIN(23, MAX(0, CAST((timestamp - ?) / ? AS INTEGER))) AS b, "
                "COUNT(*) AS cnt, SUM(CASE WHEN final_error_class='5xx' THEN 1 ELSE 0 END) AS e5, "
                "SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
                "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END) AS errs, "
                "COALESCE(SUM(input_tokens),0) AS inp, COALESCE(SUM(cached_tokens),0) AS cached, "
                f"COALESCE(SUM(output_tokens),0) AS out FROM request_logs WHERE timestamp >= ?{cf} GROUP BY b",
                (cut, step, cut, *ca),
            )
        )
        bmap = {int(b["b"]): b for b in bucket_rows}
        for i in range(24):
            b = bmap.get(i, {"cnt": 0, "e5": 0, "errs": 0, "inp": 0, "cached": 0, "out": 0})
            series.append({
                "bucket_ts": cut + i * step, "rpm": round(b["cnt"] / (step / 60.0), 2),
                "error_pct": round(b["errs"] / b["cnt"] * 100.0, 2) if b["cnt"] else 0.0,
                "errors_5xx": b["e5"], "cache_hit_pct": _cache_pct(b["cached"], b["inp"]) or 0.0,
                "input_tokens": b["inp"], "cached_tokens": b["cached"], "output_tokens": b["out"],
            })
    live_reqs = _rows(
        conn.execute(
            "SELECT id, request_id, timestamp, session_id, session_source, turn_id, turn_source, "
            "client_id, client_label, provider_id, leg_id, key_fingerprint, path_summary, "
            "request_type, src_proto, protocol, outcome_category, status_code, final_error_class, "
            f"cost_vnd, latency_ms, input_tokens, cached_tokens, output_tokens FROM request_logs WHERE 1=1{cf} "
            "ORDER BY timestamp DESC, id DESC LIMIT 8",
            ca,
        )
    )
    enrich_request_limit_usage(conn, live_reqs)
    return {
        "kpis": {
            "cache_hit": {
                "hit_rate_pct": _cache_pct(cached, inp) or 0.0, "cached_tokens": cached, "saved_vnd": round(saved, 4),
                "total_requests": cnt, "total_tokens": tot, "live_rpm": int(live[0]), "live_tpm": int(live[1]),
            },
            "cost_today": {
                "actual_cost_vnd": round(cost, 4), "no_cache_cost_vnd": round(cost + saved, 4),
                "cost_per_1m_tokens_vnd": round(cost / tot * 1_000_000.0, 2) if tot else 0.0,
                "cost_per_req_vnd": round(cost / cnt, 4) if cnt else 0.0,
            },
            "errors_24h": {
                "total_router_errors": int(w["r_err"]), "errors_5xx": int(w["e5"]), "errors_timeout": int(w["eto"]),
                "client_4xx": int(w["c4"]), "errors_4xx": int(w["e4"]), "gate_blocked": int(w["gb"]),
                "error_rate_pct": round(int(w["r_err"]) / cnt * 100.0, 2) if cnt else 0.0,
            },
            "cost_per_turn": {
                "avg_cost_per_turn_vnd": round(float(turns_agg[1]), 4),
                "total_turns": int(turns_agg[0]), "max_turn_cost_vnd": round(float(turns_agg[2]), 4),
            },
        },
        "token_summary": {"input": inp, "output": out, "cache_read": cached},
        "live_activity": {
            "requests": live_reqs,
            "turns": query_turn_logs(conn, page=1, page_size=5, client_id=client_id)["items"],
            "sessions": query_session_logs(conn, page=1, page_size=5, include_summary=False, client_id=client_id)["items"],
        },
        "by_client": by_cli, "by_type": by_type, "by_provider": by_prov, "top_legs": top_legs,
        "recent_versions": _rows(
            conn.execute("SELECT version, diff_summary, committed_by, committed_at FROM routing_versions ORDER BY version DESC LIMIT 5")
        ),
        "chart_series": series,
    }


def get_leg_stats(
    conn: sqlite3.Connection,
    leg_id: str,
    *,
    window_seconds: int = 86400,
    now: float | None = None,
) -> dict[str, Any] | None:
    if not conn.execute("SELECT 1 FROM legs WHERE id = ?", (leg_id,)).fetchone():
        return None
    ts, win = _ts(now), max(60, int(window_seconds))
    r = conn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN outcome_category IN ('success','recovered') THEN 1 ELSE 0 END), "
        "SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
        "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END), "
        "COALESCE(SUM(cached_tokens),0), COALESCE(SUM(input_tokens),0), COALESCE(SUM(cost_vnd),0.0) "
        "FROM request_logs WHERE leg_id = ? AND timestamp >= ?",
        (leg_id, ts - win),
    ).fetchone()
    cnt = int(r[0])
    if cnt:
        p95 = float(
            conn.execute(
                "SELECT latency_ms FROM request_logs WHERE leg_id = ? AND timestamp >= ? "
                "ORDER BY latency_ms ASC LIMIT 1 OFFSET ?",
                (leg_id, ts - win, int(0.95 * (cnt - 1))),
            ).fetchone()[0]
        )
    else:
        p95 = 0.0
    fo = int(
        conn.execute(
            "SELECT COUNT(*) FROM request_logs r WHERE r.leg_id = ? AND r.timestamp >= ? "
            "AND EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND a.leg_id != ?)",
            (leg_id, ts - win, leg_id),
        ).fetchone()[0]
    )
    r15 = conn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
        "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END) "
        "FROM request_logs WHERE leg_id = ? AND timestamp >= ?",
        (leg_id, ts - 900.0),
    ).fetchone()
    return {
        "leg_id": leg_id,
        "window_seconds": win,
        "requests": cnt,
        "success_rate": round(int(r[1] or 0) / cnt * 100.0, 2) if cnt else 0.0,
        "error_rate": round(int(r[2] or 0) / cnt * 100.0, 2) if cnt else 0.0,
        "cache_hit_pct": _cache_pct(int(r[3]), int(r[4])) or 0.0,
        "cost_vnd": round(float(r[5]), 4),
        "p95_latency_ms": round(p95, 2),
        "failover_in_count": fo,
        "recent_error_15m_pct": round(int(r15[1] or 0) / int(r15[0]) * 100.0, 2) if int(r15[0]) else 0.0,
    }
