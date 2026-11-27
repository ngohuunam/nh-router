"""[ATOM] L1_persistence/repo_logs_export_facets — Streaming keyset log export, facets aggregation, and turn requests query
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, filter kwargs -> Outputs: facet dict, turn requests dict, export chunks/str
"""
from __future__ import annotations
import csv, io, json, sqlite3
from collections.abc import Iterator, Sequence
from typing import Any
from app.atoms.L1_persistence.logs_filter_spec import (
    TURN_AGG_SELECT, build_order_by, build_request_where, build_turn_having, cache_pct,
)
from app.atoms.L1_persistence.repo_logs_diagnostics import DIAG_Q_COLS, SYS_Q_COLS, _jparse, build_event_where
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_request_limit_usage, enrich_turn_limit_usage
from app.atoms.L1_persistence.repo_logs_sessions import iter_export_session_batches
from app.atoms.L1_persistence.repo_logs_write import _rows

def fetch_tags_map(conn: sqlite3.Connection, target_type: str, ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    if not ids:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    ph = ",".join("?" * len(ids))
    sql = f"SELECT target_id, tag, color_index FROM log_tags WHERE target_type=? AND target_id IN ({ph}) ORDER BY id ASC"
    for tid, tg, col in conn.execute(sql, [target_type, *ids]).fetchall():
        out.setdefault(tid, []).append({"tag": tg, "color_index": int(col)})
    return out
def format_turn_row(it: dict[str, Any], tmap: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    it["cache_pct"] = cache_pct(it["cached_tokens"], it["input_tokens"])
    it["turn_status"] = "error" if it.pop("err_cnt", 0) > 0 else "ok"
    it["request_types"] = [x for x in str(it.pop("request_types_csv", "") or "").split(",") if x] or ["TEXT_TOOL"]
    it["error_classes"] = [x for x in str(it.pop("error_classes_csv", "") or "").split(",") if x]
    it.pop("last_ts", None)
    it["tags"] = tmap.get(f"{it['session_id']}::{it['turn_id']}", [])
    return it
def query_turn_requests(
    conn: sqlite3.Connection, session_id: str, turn_id: str, *, offset: int = 0, limit: int = 10,
    q: str = "", outcome: str = "", error_class: str = "", leg_id: str = "", **extra_filters: Any,
) -> dict[str, Any]:
    off, lim = max(0, int(offset)), min(200, max(1, int(limit)))
    where, args = build_request_where(
        session_id=session_id, turn_id=turn_id, q=q, outcome=outcome,
        error_class=error_class, leg_id=leg_id, **extra_filters,
    )
    tot = _rows(conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(input_tokens),0) AS input_tokens, COALESCE(SUM(cached_tokens),0) AS cached_tokens, "
        "COALESCE(SUM(cache_write_tokens),0) AS cache_write_tokens, COALESCE(SUM(reasoning_tokens),0) AS reasoning_tokens, "
        "COALESCE(SUM(output_tokens),0) AS output_tokens, COALESCE(SUM(total_tokens),0) AS total_tokens, "
        f"COALESCE(SUM(cost_vnd),0.0) AS cost_vnd, COALESCE(SUM(latency_ms),0.0) AS latency_ms FROM request_logs r{where}",
        args,
    ))[0]
    items = _rows(conn.execute(
        f"SELECT r.* FROM request_logs r{where} ORDER BY r.timestamp ASC, r.id ASC LIMIT ? OFFSET ?", [*args, lim, off],
    ))
    for it in items:
        it["cache_pct"] = cache_pct(it["cached_tokens"], it["input_tokens"])
    enrich_request_limit_usage(conn, items)
    return {"items": items, "turn_totals": tot}
def _facet_list(
    conn: sqlite3.Connection, expr: str, where: str, args: Sequence[Any], lim: int, *, non_empty: str = "", label_expr: str = "",
) -> list[dict[str, Any]]:
    cond = f"{where} AND {non_empty}" if (where and non_empty) else (f" WHERE {non_empty}" if non_empty else where)
    lbl = f", {label_expr} AS label" if label_expr else ""
    sql = f"SELECT {expr} AS value{lbl}, COUNT(*) AS count FROM request_logs r{cond} GROUP BY value ORDER BY count DESC, value ASC LIMIT ?"
    return _rows(conn.execute(sql, [*args, lim]))
def query_log_facets(conn: sqlite3.Connection, *, top_n: int = 50, **filters: Any) -> dict[str, Any]:
    lim = min(200, max(1, int(top_n)))
    where, args = build_request_where(**filters)
    out_where, out_args = build_request_where(**filters, ignore_outcome=True)
    total = int(conn.execute(f"SELECT COUNT(*) FROM request_logs r{where}", args).fetchone()[0])
    cnt_row = conn.execute(
        "SELECT "
        "COALESCE(SUM(CASE WHEN r.outcome_category='recovered' OR EXISTS "
        "(SELECT 1 FROM request_attempts a WHERE a.request_log_id=r.id AND a.attempt_no>1) THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN r.drift_count>0 THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN r.warning_count>0 THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN r.final_error_class='turn_limit' OR EXISTS (SELECT 1 FROM request_attempts a "
        "WHERE a.request_log_id=r.id AND (a.error_code='turn_limit_reached' OR a.error_class='turn_limit')) THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN EXISTS (SELECT 1 FROM request_attempts a WHERE a.request_log_id=r.id "
        "AND (a.recovered=1 OR a.script_action='rc11_retry')) THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN r.src_proto!='' AND r.protocol!='' AND r.src_proto!=r.protocol THEN 1 ELSE 0 END),0), "
        "COALESCE(SUM(CASE WHEN r.final_error_class='client_disconnected' OR r.outcome_category='client_disconnected' "
        f"OR r.status_code=499 THEN 1 ELSE 0 END),0) FROM request_logs r{where}",
        args,
    ).fetchone()
    warn_codes = _rows(conn.execute(
        "SELECT d.event_code AS value, COUNT(DISTINCT r.id) AS count FROM request_logs r JOIN diagnostic_events d ON "
        f"(d.request_log_id=r.id OR d.request_id=r.request_id OR (r.trace_id!='' AND d.trace_id=r.trace_id)){where} "
        "GROUP BY d.event_code ORDER BY count DESC, value ASC LIMIT ?",
        [*args, lim],
    ))
    tags = _rows(conn.execute(
        "SELECT t.tag AS value, COUNT(DISTINCT r.id) AS count FROM request_logs r JOIN log_tags t ON "
        f"t.target_type='request' AND t.target_id=r.request_id{where} GROUP BY t.tag ORDER BY count DESC, value ASC LIMIT ?",
        [*args, lim],
    ))
    res: dict[str, Any] = {
        "total": total, "outcomes": _facet_list(conn, "r.outcome_category", out_where, out_args, lim),
        "clients": _facet_list(conn, "r.client_id", where, args, lim, non_empty="r.client_id!=''", label_expr="MAX(r.client_label)"),
        "templates": _facet_list(conn, "r.template_id", where, args, lim, non_empty="r.template_id!=''", label_expr="MAX(r.template_name)"),
        "warning_codes": warn_codes, "tags": tags,
        "counters": {
            "has_failover": int(cnt_row[0]), "has_drift": int(cnt_row[1]), "has_warnings": int(cnt_row[2]),
            "has_turn_limit": int(cnt_row[3]), "has_rc11_recovery": int(cnt_row[4]),
            "protocol_bridged": int(cnt_row[5]), "disconnected": int(cnt_row[6]),
        },
    }
    for key, expr, ne in (
        ("providers", "r.provider_id", "r.provider_id != ''"), ("models", "r.model_id", "r.model_id != ''"),
        ("legs", "r.leg_id", "r.leg_id != ''"), ("error_classes", "r.final_error_class", "r.final_error_class != ''"),
        ("status_codes", "CAST(r.status_code AS TEXT)", ""), ("src_protos", "r.src_proto", "r.src_proto != ''"),
        ("dst_protos", "r.protocol", "r.protocol != ''"), ("config_versions", "CAST(r.config_version AS TEXT)", ""),
    ):
        res[key] = _facet_list(conn, expr, where, args, lim, non_empty=ne)
    return res
def _csv_cell(v: Any) -> Any:
    if isinstance(v, (list, dict)):
        s = json.dumps(v, ensure_ascii=False)
    elif isinstance(v, str):
        s = v
    else:
        return v
    return f"'{s}" if (s.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) or s.lstrip(" \t\r\n").startswith(("=", "+", "-", "@"))) else s
def _iter_keyset(
    conn: sqlite3.Connection, tbl: str, where: str, args: Sequence[Any], lim: int, bs: int, ts_col: str,
) -> Iterator[list[dict[str, Any]]]:
    sent, last_ts, last_id = 0, None, None
    pfx = "r." if tbl == "request_logs" else ""
    sel = f"SELECT {pfx}* FROM {tbl}{' r' if pfx else ''}"
    while sent < lim:
        take = min(bs, lim - sent)
        if last_ts is None:
            sql, q_args = f"{sel}{where} ORDER BY {pfx}{ts_col} DESC, {pfx}id DESC LIMIT ?", [*args, take]
        else:
            cond = f"({pfx}{ts_col} < ? OR ({pfx}{ts_col} = ? AND {pfx}id < ?))"
            kw = f"{where} AND {cond}" if where else f" WHERE {cond}"
            sql, q_args = f"{sel}{kw} ORDER BY {pfx}{ts_col} DESC, {pfx}id DESC LIMIT ?", [*args, last_ts, last_ts, last_id, take]
        batch = _rows(conn.execute(sql, q_args))
        if not batch:
            break
        sent += len(batch)
        last_ts, last_id = batch[-1][ts_col], batch[-1]["id"]
        yield batch
def _enrich_req_batch(conn: sqlite3.Connection, batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
    tmap = fetch_tags_map(conn, "request", [it["request_id"] for it in batch])
    for it in batch:
        it["cache_pct"], it["tags"] = cache_pct(it["cached_tokens"], it["input_tokens"]), tmap.get(it["request_id"], [])
    return enrich_request_limit_usage(conn, batch)
def _iter_batches(
    conn: sqlite3.Connection, view: str, lim: int, bs: int, sort_by: str, sort_dir: str,
    turn_scope: str, min_turn_requests: int | None, min_turn_cost_vnd: float | None, filters: dict[str, Any],
) -> Iterator[list[dict[str, Any]]]:
    if view == "requests":
        where, args = build_request_where(**filters)
        if (sort_by or "timestamp").strip().lower() == "timestamp" and (sort_dir or "desc").strip().lower() == "desc":
            for b in _iter_keyset(conn, "request_logs", where, args, lim, bs, "timestamp"):
                yield _enrich_req_batch(conn, b)
            return
        cur = conn.execute(f"SELECT r.* FROM request_logs r{where} ORDER BY {build_order_by(sort_by, sort_dir)} LIMIT ?", [*args, lim])
        cols = [d[0] for d in cur.description]
        while raw := cur.fetchmany(bs):
            yield _enrich_req_batch(conn, [dict(zip(cols, r)) for r in raw])
        return
    if view == "turns":
        if turn_scope not in ("requests", "turns"):
            raise ValueError(f"Invalid turn_scope: {turn_scope!r}")
        where, args = build_request_where(**filters, turn_view=True)
        having, h_args = build_turn_having(min_turn_requests, min_turn_cost_vnd)
        order_sql = build_order_by(sort_by, sort_dir, turn_view=True)
        if turn_scope == "turns" and where:
            sql = (f"WITH matched_turns AS (SELECT DISTINCT r.session_id, r.turn_id FROM request_logs r{where}) "
                   f"SELECT * FROM ({TURN_AGG_SELECT} FROM request_logs r JOIN matched_turns mt ON mt.session_id=r.session_id "
                   f"AND mt.turn_id=r.turn_id GROUP BY r.session_id, r.turn_id{having}) ORDER BY {order_sql} LIMIT ?")
        else:
            sql = (f"SELECT * FROM ({TURN_AGG_SELECT} FROM request_logs r{where} "
                   f"GROUP BY r.session_id, r.turn_id{having}) ORDER BY {order_sql} LIMIT ?")
        cur = conn.execute(sql, [*args, *h_args, lim])
        cols = [d[0] for d in cur.description]
        while raw := cur.fetchmany(bs):
            batch = [dict(zip(cols, r)) for r in raw]
            tmap = fetch_tags_map(conn, "turn", [f"{it['session_id']}::{it['turn_id']}" for it in batch])
            yield enrich_turn_limit_usage(conn, [format_turn_row(it, tmap) for it in batch])
        return
    if view == "sessions":
        s_flt = dict(filters)
        s_scope = str(s_flt.pop("session_scope", "requests") or "requests")
        min_sr, min_sc = s_flt.pop("min_session_requests", None), s_flt.pop("min_session_cost_vnd", None)
        yield from iter_export_session_batches(conn, lim, bs, sort_by, sort_dir, s_scope, min_sr, min_sc, s_flt)
        return
    is_diag = view == "diagnostics"
    jcols = (("wire_shape_json", "wire_shape"), ("context_json", "context")) if is_diag else (("details_json", "details"),)
    keys = (("category", "event_code", "source", "request_id", "trace_id", "leg_id", "provider_id",
             "client_id", "session_id", "turn_id") if is_diag else ("category", "event_code", "component"))
    where, args = build_event_where(
        [(k, str(filters.get(k) or "")) for k in keys], severity=str(filters.get("severity") or ""),
        min_severity=str(filters.get("min_severity") or ""),
        since_ts=filters.get("since") if filters.get("since") not in (None, "") else filters.get("since_ts", ""),
        until_ts=filters.get("until") if filters.get("until") not in (None, "") else filters.get("until_ts", ""),
        q=str(filters.get("q") or ""), q_cols=DIAG_Q_COLS if is_diag else SYS_Q_COLS,
    )
    for b in _iter_keyset(conn, "diagnostic_events" if is_diag else "system_events", where, args, lim, bs, "ts_utc"):
        for it in b:
            for src_col, dst_key in jcols:
                it[dst_key] = _jparse(it.pop(src_col, None))
        yield b
def iter_export_logs(
    conn: sqlite3.Connection, *, fmt: str = "jsonl", view: str = "requests", max_rows: int = 10000, batch_size: int = 500,
    sort_by: str = "timestamp", sort_dir: str = "desc", turn_scope: str = "requests",
    min_turn_requests: int | None = None, min_turn_cost_vnd: float | None = None, **filters: Any,
) -> Iterator[str]:
    if fmt not in ("csv", "jsonl", "json") or view not in ("requests", "turns", "sessions", "diagnostics", "system"):
        raise ValueError("Invalid export fmt/view")
    batches = _iter_batches(
        conn, view, max(1, int(max_rows)), max(1, min(2000, int(batch_size))),
        sort_by, sort_dir, turn_scope, min_turn_requests, min_turn_cost_vnd, filters,
    )
    if fmt == "json":
        yield "["
        first = True
        for b in batches:
            parts = []
            for it in b:
                s = json.dumps(it, ensure_ascii=False)
                parts.append(s if first else ", " + s)
                first = False
            yield "".join(parts)
        yield "]"
        return
    if fmt == "jsonl":
        first = True
        for b in batches:
            lines = "\n".join(json.dumps(it, ensure_ascii=False) for it in b)
            yield lines if first else "\n" + lines
            first = False
        return
    fieldnames: list[str] | None = None
    for b in batches:
        buf, first_b = io.StringIO(), fieldnames is None
        fieldnames = list(b[0].keys()) if first_b else fieldnames
        w = csv.DictWriter(buf, fieldnames=fieldnames)
        if first_b:
            w.writeheader()
        for it in b:
            w.writerow({k: _csv_cell(v) for k, v in it.items()})
        yield buf.getvalue()
def export_logs(
    conn: sqlite3.Connection, *, fmt: str = "jsonl", view: str = "requests", max_rows: int = 10000, **filters: Any,
) -> str:
    return "".join(iter_export_logs(conn, fmt=fmt, view=view, max_rows=max_rows, **filters))
