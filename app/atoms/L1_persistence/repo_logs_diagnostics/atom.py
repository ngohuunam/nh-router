"""[ATOM] L1_persistence/repo_logs_diagnostics — Diagnostic and system event SQLite repository and trace queries
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection and filter params -> Outputs: inserted counts and query dicts
"""
from __future__ import annotations
import json, math, sqlite3, time
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any
from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import parse_time_bound, utc_iso_ms
from app.atoms.L1_persistence.logs_filter_spec import like_pattern, split_csv
from app.atoms.L1_persistence.repo_logs_write import _rows

_SEVS = ("DEBUG", "INFO", "WARNING", "ERROR")
DIAG_Q_COLS: tuple[str, ...] = ("message_redacted", "event_code", "category", "source", "field", "spec_ref", "request_id", "trace_id")
SYS_Q_COLS: tuple[str, ...] = ("message_redacted", "event_code", "category", "component", "details_json")
_DIAG_INS_SQL = (
    "INSERT INTO diagnostic_events (ts_utc, severity, category, event_code, source, request_id, trace_id, attempt_no, attempt_uid, "
    "request_log_id, request_attempt_id, session_id, turn_id, client_id, leg_id, provider_id, field, spec_ref, message_redacted, "
    "wire_shape_json, context_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
)
_SYS_INS_SQL = (
    "INSERT INTO system_events (ts_utc,severity,category,event_code,component,message_redacted,details_json) VALUES (?,?,?,?,?,?,?)"
)
def _sevs_for(severity: str, min_severity: str) -> tuple[str, ...]:
    if severity and (s := severity.strip().upper()) in _SEVS:
        return (s,)
    if min_severity and (ms := min_severity.strip().upper()) in _SEVS:
        return _SEVS[_SEVS.index(ms) :]
    return ()
def _iso_bound(val: Any) -> str:
    return "" if (val is None or val == "") else utc_iso_ms(parse_time_bound(val, allow_negative=True))
def _clean_json_val(v: Any, secs: tuple[str, ...]) -> Any:
    if isinstance(v, str):
        return redact_secrets(v, known_secrets=secs)
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    if isinstance(v, Mapping):
        return {str(k): _clean_json_val(val, secs) for k, val in v.items()}
    return [_clean_json_val(item, secs) for item in v] if isinstance(v, (list, tuple)) else v
def _jstr(val: Any, secs: tuple[str, ...] = ()) -> str | None:
    if val is None or val == "":
        return None
    if isinstance(val, str):
        return redact_secrets(val, known_secrets=secs)
    return json.dumps(_clean_json_val(val, secs), ensure_ascii=False, allow_nan=False, default=str)
def _jparse(raw: Any) -> Any:
    if raw is None or raw == "" or not isinstance(raw, str):
        return raw if raw != "" else None
    try:
        return json.loads(raw)
    except ValueError:
        return raw
def _norm_sev(raw: Any) -> str:
    return sev if (sev := str(raw or "INFO").upper()) in _SEVS else "INFO"
def fetch_attempt_id_map(conn: sqlite3.Connection, request_log_id: int) -> dict[int, int]:
    rows = conn.execute("SELECT attempt_no, id FROM request_attempts WHERE request_log_id = ?", (int(request_log_id),)).fetchall()
    return {int(r[0]): int(r[1]) for r in rows}
def insert_diagnostic_events(
    conn: sqlite3.Connection, events: Sequence[Mapping[str, Any]], *,
    request_log_id: int | None = None, attempt_id_map: Mapping[int, int] | None = None, known_secrets: Iterable[str] = (),
) -> int:
    if not events:
        return 0
    secs, rows = tuple(known_secrets), []
    for ev in events:
        att_no = ev.get("attempt_no")
        try:
            eff_att = int(att_no) if att_no is not None and not isinstance(att_no, bool) else None
        except (TypeError, ValueError):
            eff_att = None
        req_att_id = ev.get("request_attempt_id")
        if req_att_id is None and eff_att is not None and attempt_id_map is not None:
            req_att_id = attempt_id_map.get(eff_att)
        msg = redact_secrets(str(ev.get("message_redacted") or ev.get("message") or ""), known_secrets=secs)
        ws = ev["wire_shape_json"] if "wire_shape_json" in ev else ev.get("wire_shape")
        ctx_j = ev["context_json"] if "context_json" in ev else ev.get("context")
        rows.append((
            str(ev.get("ts_utc") or utc_iso_ms()), _norm_sev(ev.get("severity")), str(ev.get("category") or "general"),
            str(ev.get("event_code") or "NH_EVENT"), str(ev.get("source") or "nh_router"),
            ev.get("request_id") or None, ev.get("trace_id") or None, eff_att, ev.get("attempt_uid") or None,
            ev.get("request_log_id") if ev.get("request_log_id") is not None else request_log_id, req_att_id,
            ev.get("session_id") or None, ev.get("turn_id") or None, ev.get("client_id") or None,
            ev.get("leg_id") or None, ev.get("provider_id") or None, ev.get("field") or None,
            ev.get("spec_ref") or None, msg, _jstr(ws, secs), _jstr(ctx_j, secs),
        ))
    conn.executemany(_DIAG_INS_SQL, rows)
    return len(rows)
def insert_system_events(
    conn: sqlite3.Connection, events: Sequence[Mapping[str, Any]], *, known_secrets: Iterable[str] = (),
) -> int:
    if not events:
        return 0
    secs, rows = tuple(known_secrets), []
    for ev in events:
        msg = redact_secrets(str(ev.get("message_redacted") or ev.get("message") or ""), known_secrets=secs)
        det = ev["details_json"] if "details_json" in ev else ev.get("details")
        rows.append((
            str(ev.get("ts_utc") or utc_iso_ms()), _norm_sev(ev.get("severity")), str(ev.get("category") or "lifecycle"),
            str(ev.get("event_code") or "NH_SYS_EVENT"), str(ev.get("component") or "nh_router"), msg, _jstr(det, secs),
        ))
    conn.executemany(_SYS_INS_SQL, rows)
    return len(rows)
def build_event_where(
    exact_filters: Sequence[tuple[str, str]], *, severity: str = "", min_severity: str = "",
    since_ts: Any = "", until_ts: Any = "", q: str = "", q_cols: Sequence[str] = (),
) -> tuple[str, list[Any]]:
    clauses, args = [], []
    if sevs := _sevs_for(severity, min_severity):
        clauses.append(f"severity IN ({','.join('?' * len(sevs))})")
        args.extend(sevs)
    for col, val in exact_filters:
        if col == "client_id" and (cids := split_csv(val)):
            clauses.append(f"client_id IN ({','.join('?' * len(cids))})")
            args.extend(cids)
        elif val:
            clauses.append(f"{col} = ?")
            args.append(val)
    if (q_clean := str(q or "").strip()) and q_cols:
        clauses.append("(" + " OR ".join(f"COALESCE({c}, '') LIKE ? ESCAPE '\\'" for c in q_cols) + ")")
        args.extend([like_pattern(q_clean)] * len(q_cols))
    for op, bound in ((">=", since_ts), ("<=", until_ts)):
        if b_iso := _iso_bound(bound):
            clauses.append(f"ts_utc {op} ?")
            args.append(b_iso)
    return (f" WHERE {' AND '.join(clauses)}" if clauses else ""), args
def _query_events_page(
    conn: sqlite3.Connection, table: str, exact_filters: Sequence[tuple[str, str]], json_cols: Sequence[tuple[str, str]],
    *, page: int, page_size: int, severity: str, min_severity: str, since_ts: Any, until_ts: Any,
    q: str = "", q_cols: Sequence[str] = (), offset: int | None = None, limit: int | None = None,
) -> dict[str, Any]:
    ps, pg = min(200, max(1, int(limit if limit is not None else page_size))), max(1, int(page))
    off = max(0, int(offset)) if offset is not None else (pg - 1) * ps
    where, args = build_event_where(
        exact_filters, severity=severity, min_severity=min_severity, since_ts=since_ts, until_ts=until_ts, q=q, q_cols=q_cols,
    )
    total = int(conn.execute(f"SELECT COUNT(*) FROM {table}{where}", args).fetchone()[0])
    items = _rows(conn.execute(f"SELECT * FROM {table}{where} ORDER BY ts_utc DESC, id DESC LIMIT ? OFFSET ?", [*args, ps, off]))
    for it in items:
        for src_col, dst_key in json_cols:
            it[dst_key] = _jparse(it.pop(src_col, None))
    return {"total": total, "page": pg, "page_size": ps, "offset": off, "limit": ps, "items": items}
def query_diagnostic_events(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50, severity: str = "", min_severity: str = "",
    category: str = "", event_code: str = "", source: str = "", request_id: str = "", trace_id: str = "",
    leg_id: str = "", provider_id: str = "", client_id: str = "", session_id: str = "", turn_id: str = "",
    q: str = "", since: Any = "", since_ts: Any = "", until: Any = "", until_ts: Any = "",
    offset: int | None = None, limit: int | None = None,
) -> dict[str, Any]:
    flt = (
        ("category", category), ("event_code", event_code), ("source", source), ("request_id", request_id), ("trace_id", trace_id),
        ("leg_id", leg_id), ("provider_id", provider_id), ("client_id", client_id), ("session_id", session_id), ("turn_id", turn_id),
    )
    return _query_events_page(
        conn, "diagnostic_events", flt, (("wire_shape_json", "wire_shape"), ("context_json", "context")),
        page=page, page_size=page_size, severity=severity, min_severity=min_severity,
        since_ts=since if since not in (None, "") else since_ts, until_ts=until if until not in (None, "") else until_ts,
        q=q, q_cols=DIAG_Q_COLS, offset=offset, limit=limit,
    )
def query_system_events(
    conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50, severity: str = "", min_severity: str = "",
    category: str = "", event_code: str = "", component: str = "", q: str = "",
    since: Any = "", since_ts: Any = "", until: Any = "", until_ts: Any = "", offset: int | None = None, limit: int | None = None,
) -> dict[str, Any]:
    return _query_events_page(
        conn, "system_events", (("category", category), ("event_code", event_code), ("component", component)),
        (("details_json", "details"),), page=page, page_size=page_size, severity=severity, min_severity=min_severity,
        since_ts=since if since not in (None, "") else since_ts, until_ts=until if until not in (None, "") else until_ts,
        q=q, q_cols=SYS_Q_COLS, offset=offset, limit=limit)
def get_request_diagnostics_bundle(
    conn: sqlite3.Connection, id_or_trace: str, *, min_severity: str = "", limit: int = 200,
) -> dict[str, Any] | None:
    if not (key := str(id_or_trace or "").strip()):
        return None
    lim = min(500, max(1, int(limit)))
    reqs = _rows(conn.execute("SELECT * FROM request_logs WHERE request_id = ? LIMIT 1", (key,)))
    by_trace = False
    if not reqs:
        reqs = _rows(conn.execute("SELECT * FROM request_logs WHERE trace_id = ? ORDER BY timestamp DESC, id DESC LIMIT 1", (key,)))
        by_trace = bool(reqs)
    req_row, atts = (reqs[0] if reqs else None), []
    if req_row is not None:
        atts = _rows(conn.execute("SELECT * FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no, id", (req_row["id"],)))
        for att in atts:
            att["cap_reached"], att["recovered"] = bool(att.get("cap_reached")), bool(att.get("recovered"))
            att["error_wire_shape"] = _jparse(att.pop("error_wire_shape_json", ""))
        base_w = "(request_log_id = ? OR request_id = ? OR trace_id = ?)" if by_trace else "(request_log_id = ? OR request_id = ?)"
        base_a = [req_row["id"], req_row["request_id"], key] if by_trace else [req_row["id"], req_row["request_id"]]
    else:
        if not int(conn.execute("SELECT COUNT(*) FROM diagnostic_events WHERE request_id = ? OR trace_id = ?", (key, key)).fetchone()[0]):
            return None
        base_w, base_a = "(request_id = ? OR trace_id = ?)", [key, key]
    if sevs := _sevs_for("", min_severity):
        base_w += f" AND severity IN ({','.join('?' * len(sevs))})"
        base_a.extend(sevs)
    diags = _rows(conn.execute(f"SELECT * FROM diagnostic_events WHERE {base_w} ORDER BY id ASC LIMIT ?", [*base_a, lim]))
    by_sev: dict[str, int] = {}
    for d in diags:
        by_sev[d["severity"]] = by_sev.get(d["severity"], 0) + 1
        d["wire_shape"], d["context"] = _jparse(d.pop("wire_shape_json", None)), _jparse(d.pop("context_json", None))
    eff_rid = req_row["request_id"] if req_row else next((d["request_id"] for d in diags if d.get("request_id")), key)
    eff_tid = (req_row.get("trace_id") if req_row else "") or next((d.get("trace_id") or "" for d in diags if d.get("trace_id")), "")
    return {
        "request": req_row, "request_id": eff_rid, "trace_id": eff_tid, "attempts": atts, "diagnostics": diags,
        "summary": {"attempts_total": len(atts), "diagnostics_total": len(diags), "by_severity": by_sev},
    }
def purge_diagnostic_and_system_logs(
    conn: sqlite3.Connection, *, debug_retention_days: int = 7, log_retention_days: int = 60,
    audit_retention_days: int = 180, batch_size: int = 1000, max_batches: int = 10, now: float | None = None,
) -> dict[str, int]:
    ts, bs, mb = (time.time() if now is None else float(now)), max(1, int(batch_size)), max(1, int(max_batches))
    counts, w_m = {"diagnostic_debug": 0, "diagnostic_other": 0, "system_events": 0}, "(event_code='NH_WIRE_TRACE' AND severity='INFO')"
    for key, tbl, where, days in (
        ("diagnostic_debug", "diagnostic_events", f"(severity='DEBUG' OR {w_m}) AND ts_utc < ?", max(1, int(debug_retention_days))),
        ("diagnostic_other", "diagnostic_events", f"severity!='DEBUG' AND NOT {w_m} AND ts_utc < ?", max(1, int(log_retention_days))),
        ("system_events", "system_events", "ts_utc < ?", max(1, int(audit_retention_days))),
    ):
        cut = utc_iso_ms(ts - days * 86400.0)
        for _ in range(mb):
            n = int(conn.execute(f"DELETE FROM {tbl} WHERE id IN (SELECT id FROM {tbl} WHERE {where} LIMIT ?)", (cut, bs)).rowcount or 0)
            counts[key] += n
            if n < bs:
                break
    return counts
def get_db_file_sizes(db_path: Path | str | None) -> tuple[int, int]:
    if not db_path or db_path == ":memory:" or (isinstance(db_path, str) and db_path.startswith("file:")):
        return 0, 0
    p, wal = Path(db_path), Path(f"{db_path}-wal")
    return (p.stat().st_size if p.is_file() else 0), (wal.stat().st_size if wal.is_file() else 0)
def get_logging_doctor_stats(conn: sqlite3.Connection | None, db_path: Path | str | None, *, now: float | None = None) -> dict[str, Any]:
    db_bytes, wal_bytes = get_db_file_sizes(db_path)
    stats: dict[str, Any] = {"db_size_bytes": db_bytes, "wal_size_bytes": wal_bytes, "schema_migrations_latest": None,
                             "errors_24h": 0, "warnings_24h": 0, "drift_24h": 0, "system_errors_24h": 0}
    if conn is None:
        return stats
    ts = time.time() if now is None else float(now)
    cut_ts, cut_iso = ts - 86400.0, utc_iso_ms(ts - 86400.0)
    mig = conn.execute("SELECT version FROM schema_migrations ORDER BY applied_at DESC, version DESC LIMIT 1").fetchone()
    stats["schema_migrations_latest"] = str(mig[0]) if mig else None
    for k, sql, arg in (
        ("errors_24h", "SELECT COUNT(*) FROM request_logs WHERE timestamp >= ? AND (outcome_category='gate_blocked_all' OR "
         "(outcome_category='final_error' AND final_error_class!='client_disconnected'))", cut_ts),
        ("warnings_24h", "SELECT COUNT(*) FROM diagnostic_events WHERE ts_utc>=? AND severity IN ('WARNING','ERROR')", cut_iso),
        ("drift_24h", "SELECT COUNT(*) FROM diagnostic_events WHERE ts_utc>=? AND category IN ('stream_drift','response_drift')", cut_iso),
        ("system_errors_24h", "SELECT COUNT(*) FROM system_events WHERE ts_utc>=? AND severity='ERROR'", cut_iso),
    ):
        stats[k] = int(conn.execute(sql, (arg,)).fetchone()[0])
    return stats
