"""[ATOM] L1_persistence/repo_logs_query — Paginated request/turn log queries, details, and export
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, filter params -> Outputs: dict, str
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from collections.abc import Sequence
from typing import Any

from app.atoms.L1_persistence.repo_logs_write import _rows


def _like_pat(q: str) -> str:
    esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{esc}%"


def _cache_pct(cached: int, inp: int) -> float | None:
    return None if inp <= 0 else round(min(100.0, max(0.0, cached / inp * 100.0)), 2)


def _build_where(
    *, q: str = "", outcome: str = "", leg_id: str = "", cache_status: str = "",
    request_type: str = "", client_id: str = "", tag: str = "", error_class: str = "",
    trace_id: str = "", since_ts: float | None = None, warning_code: str = "", turn_view: bool = False,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if q_clean := q.strip():
        pat = _like_pat(q_clean)
        clauses.append(
            "(r.request_id LIKE ? ESCAPE '\\' OR r.trace_id LIKE ? ESCAPE '\\' OR r.session_id LIKE ? ESCAPE '\\' "
            "OR r.turn_id LIKE ? ESCAPE '\\' OR r.client_label LIKE ? ESCAPE '\\' OR r.leg_id LIKE ? ESCAPE '\\' "
            "OR r.user_prompt LIKE ? ESCAPE '\\' OR r.final_error_message LIKE ? ESCAPE '\\')"
        )
        args.extend([pat] * 8)
    if outcome and outcome != "all":
        if outcome == "200":
            clauses.append("r.status_code = 200")
        elif outcome == "gate_blocked_only":
            clauses.append("r.outcome_category = 'gate_blocked_all'")
        else:
            clauses.append("r.outcome_category = ?")
            args.append(outcome)
    if leg_id:
        clauses.append("(r.leg_id = ? OR EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND a.leg_id = ?))")
        args.extend([leg_id, leg_id])
    if cache_status in ("hit", "miss"):
        clauses.append("r.cached_tokens > 0" if cache_status == "hit" else "r.cached_tokens = 0")
    for col, val in (("request_type", request_type), ("client_id", client_id), ("trace_id", trace_id)):
        if val:
            clauses.append(f"r.{col} = ?")
            args.append(val)
    if error_class:
        clauses.append(
            "(r.final_error_class = ? OR EXISTS "
            "(SELECT 1 FROM request_attempts a WHERE a.request_log_id = r.id AND a.error_class = ?))"
        )
        args.extend([error_class, error_class])
    if since_ts is not None:
        clauses.append("r.timestamp >= ?")
        args.append(float(since_ts))
    if warning_code:
        clauses.append(
            "EXISTS (SELECT 1 FROM diagnostic_events d WHERE (d.request_log_id = r.id OR d.request_id = r.request_id OR "
            "(r.trace_id != '' AND d.trace_id = r.trace_id)) AND d.event_code = ?)"
        )
        args.append(warning_code)
    if tag:
        sub = "(r.session_id || '::' || r.turn_id)" if turn_view else "r.request_id"
        clauses.append(f"EXISTS (SELECT 1 FROM log_tags t WHERE t.target_type = ? AND t.target_id = {sub} AND t.tag = ?)")
        args.extend(["turn" if turn_view else "request", tag])
    return (f" WHERE {' AND '.join(clauses)}" if clauses else ""), args


def _tags_map(conn: sqlite3.Connection, target_type: str, ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    if not ids:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    placeholders = ",".join("?" * len(ids))
    sql = f"SELECT target_id, tag, color_index FROM log_tags WHERE target_type = ? AND target_id IN ({placeholders}) ORDER BY id ASC"
    for tid, tg, col in conn.execute(sql, [target_type, *ids]).fetchall():
        out.setdefault(tid, []).append({"tag": tg, "color_index": int(col)})
    return out


def query_request_logs(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50, q: str = "",
    outcome: str = "", leg_id: str = "", cache_status: str = "", request_type: str = "",
    client_id: str = "", tag: str = "", error_class: str = "", trace_id: str = "",
    since_ts: float | None = None, warning_code: str = "",
) -> dict[str, Any]:
    pg, ps = max(1, int(page)), min(200, max(1, int(page_size)))
    where, args = _build_where(
        q=q, outcome=outcome, leg_id=leg_id, cache_status=cache_status, request_type=request_type,
        client_id=client_id, tag=tag, error_class=error_class, trace_id=trace_id, since_ts=since_ts, warning_code=warning_code,
    )
    agg = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(CASE WHEN outcome_category='gate_blocked_all' OR "
        "(outcome_category='final_error' AND final_error_class!='client_disconnected') THEN 1 ELSE 0 END), 0), "
        f"COALESCE(SUM(cost_vnd), 0.0), COALESCE(SUM(cached_tokens), 0), COALESCE(SUM(input_tokens), 0) FROM request_logs r{where}",
        args,
    ).fetchone()
    total, errs, tot_cost, s_cached, s_inp = int(agg[0]), int(agg[1]), float(agg[2]), int(agg[3]), int(agg[4])
    p95 = 0.0
    if total > 0:
        p95 = float(conn.execute(f"SELECT latency_ms FROM request_logs r{where} ORDER BY latency_ms ASC LIMIT 1 OFFSET ?",
                                 [*args, int(0.95 * (total - 1))]).fetchone()[0])
    items = _rows(conn.execute(f"SELECT r.* FROM request_logs r{where} ORDER BY r.timestamp DESC, r.id DESC LIMIT ? OFFSET ?",
                               [*args, ps, (pg - 1) * ps]))
    tmap = _tags_map(conn, "request", [it["request_id"] for it in items])
    for it in items:
        it["cache_pct"], it["tags"] = _cache_pct(it["cached_tokens"], it["input_tokens"]), tmap.get(it["request_id"], [])
    summary = {"total_requests": total, "error_rate_pct": round(errs / total * 100.0, 2) if total else 0.0,
               "p95_latency_ms": round(p95, 2), "total_cost_vnd": round(tot_cost, 4), "cache_hit_pct": _cache_pct(s_cached, s_inp) or 0.0}
    return {"total": total, "summary": summary, "items": items}


def query_turn_logs(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50, q: str = "",
    outcome: str = "", leg_id: str = "", cache_status: str = "", request_type: str = "",
    client_id: str = "", tag: str = "", error_class: str = "", trace_id: str = "",
    since_ts: float | None = None, warning_code: str = "",
) -> dict[str, Any]:
    pg, ps = max(1, int(page)), min(200, max(1, int(page_size)))
    where, args = _build_where(
        q=q, outcome=outcome, leg_id=leg_id, cache_status=cache_status, request_type=request_type,
        client_id=client_id, tag=tag, error_class=error_class, trace_id=trace_id,
        since_ts=since_ts, warning_code=warning_code, turn_view=True,
    )
    base = (
        "SELECT r.session_id, r.turn_id, MIN(r.timestamp) AS started_at, MAX(r.timestamp) AS last_ts, "
        "MAX(r.client_id) AS client_id, MAX(r.client_label) AS client_label, COUNT(*) AS request_count, "
        "GROUP_CONCAT(DISTINCT r.request_type) AS request_types_csv, COALESCE(MAX(NULLIF(r.src_proto, '')), '') AS src_proto, "
        "COALESCE(MAX(NULLIF(r.protocol, '')), '') AS protocol, COALESCE(SUM(r.input_tokens), 0) AS input_tokens, "
        "COALESCE(SUM(r.cached_tokens), 0) AS cached_tokens, COALESCE(SUM(r.cache_write_tokens), 0) AS cache_write_tokens, "
        "COALESCE(SUM(r.reasoning_tokens), 0) AS reasoning_tokens, COALESCE(SUM(r.output_tokens), 0) AS output_tokens, "
        "COALESCE(SUM(r.total_tokens), 0) AS total_tokens, COALESCE(SUM(r.cost_vnd), 0.0) AS cost_vnd, "
        "COALESCE(SUM(r.latency_ms), 0.0) AS latency_ms, COALESCE(SUM(r.warning_count), 0) AS warning_count, "
        "COALESCE(SUM(r.drift_count), 0) AS drift_count, "
        "GROUP_CONCAT(DISTINCT NULLIF(r.final_error_class, '')) AS error_classes_csv, "
        "SUM(CASE WHEN r.outcome_category = 'recovered' THEN 1 ELSE 0 END) AS recovered_count, "
        "SUM(CASE WHEN r.outcome_category = 'gate_blocked_all' THEN 1 ELSE 0 END) AS gate_blocked_count, "
        "SUM(CASE WHEN r.outcome_category = 'client_4xx' THEN 1 ELSE 0 END) AS client_4xx_count, "
        "SUM(CASE WHEN r.outcome_category = 'unassigned_type' THEN 1 ELSE 0 END) AS unassigned_count, "
        "SUM(CASE WHEN r.outcome_category = 'client_disabled' THEN 1 ELSE 0 END) AS client_disabled_count, "
        "SUM(CASE WHEN r.final_error_class = 'client_disconnected' OR r.status_code = 499 THEN 1 ELSE 0 END) AS disconnected_count, "
        "SUM(CASE WHEN r.outcome_category IN ('final_error','gate_blocked_all','client_4xx','client_disabled','unassigned_type') "
        f"THEN 1 ELSE 0 END) AS err_cnt FROM request_logs r{where} GROUP BY r.session_id, r.turn_id"
    )
    agg = conn.execute(
        f"SELECT COUNT(*), COALESCE(SUM(cost_vnd), 0.0), COALESCE(SUM(cached_tokens), 0), COALESCE(SUM(input_tokens), 0) FROM ({base})",
        args,
    ).fetchone()
    total, sum_cost, sum_cached, sum_inp = int(agg[0]), float(agg[1]), int(agg[2]), int(agg[3])
    items = _rows(conn.execute(
        f"SELECT * FROM ({base}) ORDER BY last_ts DESC, session_id DESC, turn_id DESC LIMIT ? OFFSET ?",
        [*args, ps, (pg - 1) * ps],
    ))
    tmap = _tags_map(conn, "turn", [f"{it['session_id']}::{it['turn_id']}" for it in items])
    for it in items:
        it["cache_pct"] = _cache_pct(it["cached_tokens"], it["input_tokens"])
        it["turn_status"] = "error" if it.pop("err_cnt", 0) > 0 else "ok"
        it["request_types"] = [x for x in str(it.pop("request_types_csv", "") or "").split(",") if x] or ["TEXT_TOOL"]
        it["error_classes"] = [x for x in str(it.pop("error_classes_csv", "") or "").split(",") if x]
        it.pop("last_ts", None)
        it["tags"] = tmap.get(f"{it['session_id']}::{it['turn_id']}", [])
    summary = {"total_turns": total, "avg_cache_pct": _cache_pct(sum_cached, sum_inp) or 0.0,
               "avg_cost_per_turn_vnd": round(sum_cost / total, 4) if total else 0.0}
    return {"total": total, "summary": summary, "items": items}


def get_request_detail(conn: sqlite3.Connection, request_id: str) -> dict[str, Any] | None:
    rows = _rows(conn.execute("SELECT * FROM request_logs WHERE request_id = ?", (request_id,)))
    if not rows:
        return None
    d = rows[0]
    d["cache_pct"] = _cache_pct(d["cached_tokens"], d["input_tokens"])
    d["attempts"] = _rows(
        conn.execute("SELECT * FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no ASC, id ASC", (d["id"],))
    )
    d["tags"] = _tags_map(conn, "request", [request_id]).get(request_id, [])
    return d


def get_turn_requests(conn: sqlite3.Connection, session_id: str, turn_id: str, *, offset: int = 0, limit: int = 10) -> dict[str, Any]:
    off, lim = max(0, int(offset)), min(200, max(1, int(limit)))
    tot = _rows(conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(input_tokens),0) AS input_tokens, COALESCE(SUM(cached_tokens),0) AS cached_tokens, "
        "COALESCE(SUM(cache_write_tokens),0) AS cache_write_tokens, COALESCE(SUM(reasoning_tokens),0) AS reasoning_tokens, "
        "COALESCE(SUM(output_tokens),0) AS output_tokens, COALESCE(SUM(total_tokens),0) AS total_tokens, "
        "COALESCE(SUM(cost_vnd),0.0) AS cost_vnd, COALESCE(SUM(latency_ms),0.0) AS latency_ms "
        "FROM request_logs WHERE session_id = ? AND turn_id = ?", (session_id, turn_id),
    ))[0]
    items = _rows(conn.execute(
        "SELECT * FROM request_logs WHERE session_id = ? AND turn_id = ? ORDER BY timestamp ASC, id ASC LIMIT ? OFFSET ?",
        (session_id, turn_id, lim, off),
    ))
    for it in items:
        it["cache_pct"] = _cache_pct(it["cached_tokens"], it["input_tokens"])
    return {"items": items, "turn_totals": tot}


def _csv_cell(v: Any) -> Any:
    if isinstance(v, (list, dict)):
        s = json.dumps(v, ensure_ascii=False)
    elif isinstance(v, str):
        s = v
    else:
        return v
    return f"'{s}" if (s.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or s.lstrip(" \t\r\n").startswith(("=", "+", "-", "@"))) else s


def export_logs(
    conn: sqlite3.Connection, *, fmt: str = "jsonl", view: str = "requests", max_rows: int = 10000, **filters: Any,
) -> str:
    if fmt not in ("csv", "jsonl", "json") or view not in ("requests", "turns"):
        raise ValueError("Invalid export fmt/view")
    fn = query_turn_logs if view == "turns" else query_request_logs
    items: list[dict[str, Any]] = []
    pg, lim = 1, max(1, int(max_rows))
    while len(items) < lim:
        res = fn(conn, page=pg, page_size=200, **filters)
        if not res["items"]:
            break
        items.extend(res["items"][: lim - len(items)])
        if len(items) >= res["total"]:
            break
        pg += 1
    if fmt == "json":
        return json.dumps(items, ensure_ascii=False)
    if fmt == "jsonl":
        return "\n".join(json.dumps(it, ensure_ascii=False) for it in items)
    buf = io.StringIO()
    if items:
        w = csv.DictWriter(buf, fieldnames=list(items[0].keys()))
        w.writeheader()
        for it in items:
            w.writerow({k: _csv_cell(v) for k, v in it.items()})
    return buf.getvalue()
