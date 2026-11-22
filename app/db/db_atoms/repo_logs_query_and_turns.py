"""[ATOM] db/db_atoms/repo_logs_query_and_turns — Phân trang lazy Request & Lượt prompt (đợt 10).
CLI: internal (via nhctl logs requests|turns|show) | Tool: none | Spec: UI-SPEC.md §14, COMPONENTS.md §W & §AD
Tx: participant | Inputs: (conn: sqlite3.Connection, filters, page, page_size) -> Outputs: dict"""
from __future__ import annotations

import sqlite3
from typing import Any


def build_logs_where_clause(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    """Dựng WHERE SQL thống nhất cho cả Requests, Turns và Export (14 tiêu chí UI-SPEC §14)."""
    clauses = ["1=1"]
    params: list[Any] = []
    if filters.get("from_ts") is not None:
        clauses.append("r.timestamp >= ?")
        params.append(float(filters["from_ts"]))
    if filters.get("to_ts") is not None:
        clauses.append("r.timestamp <= ?")
        params.append(float(filters["to_ts"]))
    for col, key in (
        ("r.client_id", "client_id"), ("r.provider_id", "provider_id"),
        ("r.leg_id", "leg_id"), ("r.model_id", "model_id"),
        ("r.key_fingerprint", "key_fingerprint"), ("r.request_type", "request_type"),
        ("r.final_error_class", "error_class"), ("r.verification_status", "verification_status"),
    ):
        if filters.get(key):
            clauses.append(f"{col} = ?")
            params.append(filters[key])
    if filters.get("q"):
        like = f"%{filters['q']}%"
        clauses.append("(r.request_id LIKE ? OR r.session_id LIKE ? OR r.turn_id LIKE ? OR r.user_prompt LIKE ? OR r.route_reason LIKE ?)")
        params.extend([like, like, like, like, like])
    res_filter = filters.get("result_filter")
    if res_filter == "200":
        clauses.append("r.outcome_category IN ('success', 'recovered')")
    elif res_filter == "final_error":
        clauses.append("r.outcome_category = 'final_error'")
    elif res_filter == "recovered":
        clauses.append("r.outcome_category = 'recovered'")
    elif res_filter == "client_4xx":
        clauses.append("r.outcome_category = 'client_4xx'")
    elif res_filter == "gate_blocked_only":
        clauses.append("(r.outcome_category = 'gate_blocked_all' OR EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND a.attempt_kind = 'gate_blocked'))")
    if filters.get("cache_status") == "hit":
        clauses.append("r.cached_tokens > 0")
    elif filters.get("cache_status") == "miss":
        clauses.append("r.cached_tokens = 0")
    tags = filters.get("tags") or []
    if tags:
        ph = ",".join("?" for _ in tags)
        clauses.append(
            f"(EXISTS (SELECT 1 FROM log_tags lt WHERE lt.target_type='request' AND lt.target_id=r.request_id AND lt.tag IN ({ph})) "
            f"OR EXISTS (SELECT 1 FROM log_tags lt2 WHERE lt2.target_type='turn' AND lt2.target_id=(r.session_id || '::' || r.turn_id) AND lt2.tag IN ({ph})))"
        )
        params.extend(tags)
        params.extend(tags)
    return " AND ".join(clauses), params


def query_requests_paginated(
    conn: sqlite3.Connection, filters: dict[str, Any], page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    page = max(1, page)
    page_size = min(200, max(1, page_size))
    where_sql, params = build_logs_where_clause(filters)

    agg = conn.execute(
        f"SELECT COUNT(*) AS total, SUM(CASE WHEN r.outcome_category='final_error' THEN 1 ELSE 0 END) AS router_errors, "
        f"COALESCE(SUM(r.cost_vnd), 0) AS total_cost_vnd, COALESCE(SUM(r.input_tokens), 0) AS sum_in, "
        f"COALESCE(SUM(r.cached_tokens), 0) AS sum_cached FROM request_logs r WHERE {where_sql}",
        params,
    ).fetchone()
    total = int(agg["total"] or 0)
    sum_in = int(agg["sum_in"] or 0)
    sum_cached = int(agg["sum_cached"] or 0)
    cache_hit_pct = round(sum_cached * 100.0 / (sum_in + sum_cached), 1) if (sum_in + sum_cached) > 0 else 0.0

    # p95 latency
    lat_rows = conn.execute(
        f"SELECT r.latency_ms FROM request_logs r WHERE {where_sql} ORDER BY r.latency_ms ASC", params
    ).fetchall()
    p95 = float(lat_rows[int(0.95 * (len(lat_rows) - 1))]["latency_ms"]) if lat_rows else 0.0

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"SELECT r.* FROM request_logs r WHERE {where_sql} ORDER BY r.timestamp DESC LIMIT ? OFFSET ?",
        (*params, page_size, offset),
    ).fetchall()
    items = [dict(r) for r in rows]
    for it in items:
        denom = it["input_tokens"] + it["cached_tokens"]
        it["cache_pct"] = round(it["cached_tokens"] * 100 / denom) if denom > 0 else None
        it["tags"] = []
    if items:
        req_ids = [it["request_id"] for it in items]
        ph = ",".join("?" for _ in req_ids)
        tag_rows = conn.execute(
            f"SELECT target_id, tag, color_index FROM log_tags WHERE target_type='request' AND target_id IN ({ph}) ORDER BY created_at ASC",
            req_ids,
        ).fetchall()
        tags_map: dict[str, list[dict[str, Any]]] = {}
        for tr in tag_rows:
            tags_map.setdefault(tr["target_id"], []).append({"tag": tr["tag"], "color_index": int(tr["color_index"])})
        for it in items:
            it["tags"] = tags_map.get(it["request_id"], [])
    return {
        "total": total, "page": page, "page_size": page_size,
        "summary": {
            "total_requests": total,
            "error_rate_pct": round((int(agg["router_errors"] or 0) * 100.0 / total), 2) if total else 0.0,
            "p95_latency_ms": round(p95, 1), "total_cost_vnd": round(float(agg["total_cost_vnd"] or 0.0), 2),
            "cache_hit_pct": cache_hit_pct,
        },
        "items": items,
    }


def get_request_detail_with_attempts(conn: sqlite3.Connection, request_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM request_logs WHERE request_id = ?", (request_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    atts = conn.execute(
        "SELECT * FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no ASC", (item["id"],)
    ).fetchall()
    item["attempts"] = [dict(a) for a in atts]
    tags = conn.execute(
        "SELECT id, tag, color_index, created_at FROM log_tags WHERE target_type='request' AND target_id = ? ORDER BY created_at ASC",
        (request_id,),
    ).fetchall()
    item["tags"] = [dict(t) for t in tags]
    return item


def query_turns_paginated(
    conn: sqlite3.Connection, filters: dict[str, Any], page: int = 1, page_size: int = 50
) -> dict[str, Any]:
    page = max(1, page)
    page_size = min(200, max(1, page_size))
    where_sql, params = build_logs_where_clause(filters)
    grouped_sql = (
        f"SELECT r.session_id, r.turn_id, MIN(r.timestamp) AS started_at, MAX(r.client_label) AS client_label, "
        f"MAX(r.client_id) AS client_id, COUNT(*) AS request_count, "
        f"SUM(r.input_tokens) AS input_tokens, SUM(r.cached_tokens) AS cached_tokens, SUM(r.output_tokens) AS output_tokens, "
        f"SUM(r.cost_vnd) AS cost_vnd, SUM(r.official_cost_vnd) AS official_cost_vnd, "
        f"SUM(CASE WHEN r.outcome_category='final_error' THEN 1 ELSE 0 END) AS error_count, "
        f"SUM(CASE WHEN r.outcome_category='recovered' THEN 1 ELSE 0 END) AS recovered_count "
        f"FROM request_logs r WHERE {where_sql} GROUP BY r.session_id, r.turn_id"
    )
    all_turns = [dict(x) for x in conn.execute(f"{grouped_sql} ORDER BY started_at DESC", params).fetchall()]
    total = len(all_turns)
    offset = (page - 1) * page_size
    items = all_turns[offset : offset + page_size]
    for it in items:
        denom = int(it["input_tokens"] or 0) + int(it["cached_tokens"] or 0)
        it["cache_pct"] = round(int(it["cached_tokens"] or 0) * 100 / denom) if denom > 0 else None
        it["turn_status"] = "error" if it["error_count"] == it["request_count"] else "ok"
        it["saved_pct"] = round(max(0.0, (it["official_cost_vnd"] - it["cost_vnd"]) * 100 / it["official_cost_vnd"]), 1) if it["official_cost_vnd"] > 0 else 0.0
        it["tags"] = []
    if items:
        turn_ids = [f"{it['session_id']}::{it['turn_id']}" for it in items]
        ph = ",".join("?" for _ in turn_ids)
        tag_rows = conn.execute(
            f"SELECT target_id, tag, color_index FROM log_tags WHERE target_type='turn' AND target_id IN ({ph}) ORDER BY created_at ASC",
            turn_ids,
        ).fetchall()
        tags_map: dict[str, list[dict[str, Any]]] = {}
        for tr in tag_rows:
            tags_map.setdefault(tr["target_id"], []).append({"tag": tr["tag"], "color_index": int(tr["color_index"])})
        for it in items:
            it["tags"] = tags_map.get(f"{it['session_id']}::{it['turn_id']}", [])
    avg_cost = round(sum(t["cost_vnd"] for t in all_turns) / total, 2) if total else 0.0
    max_cost = round(max((t["cost_vnd"] for t in all_turns), default=0.0), 2)
    avg_reqs = round(sum(int(t["request_count"] or 0) for t in all_turns) / total, 1) if total else 0.0
    sum_in_all = sum(int(t["input_tokens"] or 0) for t in all_turns)
    sum_cac_all = sum(int(t["cached_tokens"] or 0) for t in all_turns)
    avg_cache = round(sum_cac_all * 100.0 / (sum_in_all + sum_cac_all), 1) if (sum_in_all + sum_cac_all) > 0 else 0.0
    return {
        "total": total, "page": page, "page_size": page_size,
        "summary": {
            "total_turns": total, "avg_cost_per_turn_vnd": avg_cost,
            "max_turn_cost_vnd": max_cost, "avg_requests_per_turn": avg_reqs, "avg_cache_pct": avg_cache,
        },
        "items": items,
    }


def query_turn_children_batch(
    conn: sqlite3.Connection, session_id: str, turn_id: str, offset: int = 0, limit: int = 10
) -> dict[str, Any]:
    """Nạp danh sách request con trong 1 lượt theo đợt 10 (COMPONENTS §W)."""
    tot = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(input_tokens),0) AS inp, COALESCE(SUM(cached_tokens),0) AS cac, "
        "COALESCE(SUM(output_tokens),0) AS outp, COALESCE(SUM(cost_vnd),0) AS cost "
        "FROM request_logs WHERE session_id = ? AND turn_id = ?",
        (session_id, turn_id),
    ).fetchone()
    total = int(tot["cnt"] or 0)
    rows = conn.execute(
        "SELECT * FROM request_logs WHERE session_id = ? AND turn_id = ? ORDER BY timestamp ASC LIMIT ? OFFSET ?",
        (session_id, turn_id, limit, offset),
    ).fetchall()
    items = [dict(r) for r in rows]
    for it in items:
        denom = int(it["input_tokens"] or 0) + int(it["cached_tokens"] or 0)
        it["cache_pct"] = round(int(it["cached_tokens"] or 0) * 100 / denom) if denom > 0 else None
    remaining = max(0, total - (offset + len(items)))
    return {
        "turn_totals": dict(tot) if tot else {},
        "items": items,
        "offset": offset,
        "limit": limit,
        "has_more": remaining > 0,
        "remaining_count": remaining,
    }


def list_all_distinct_tags(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Liệt kê tất cả tag đã gắn kèm số lần dùng (phục vụ bộ lọc & bộ chọn Tag Logs)."""
    rows = conn.execute(
        "SELECT tag, MIN(color_index) AS color_index, COUNT(*) AS usage_count "
        "FROM log_tags GROUP BY tag ORDER BY usage_count DESC, tag ASC"
    ).fetchall()
    return [dict(r) for r in rows]
