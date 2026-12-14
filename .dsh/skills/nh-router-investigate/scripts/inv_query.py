#!/usr/bin/env python
"""[SKILL-ASSET] inv_query — Truy vấn read-only hỗ trợ điều tra request (nh-router).

Chỉ đọc SQLite qua URI ?mode=ro. Không import `app`, không side effect, không ghi DB.
Dùng bởi skill `.dsh/skills/nh-router-investigate/SKILL.md` (bước P2/P3).

Ví dụ:
    python inv_query.py chain  --session session-xxx --limit 8
    python inv_query.py freq   --session session-xxx --limit 12
    python inv_query.py budget --request-id req-xxx
    python inv_query.py show   --request-id req-xxx
    python inv_query.py chain  --session session-xxx --json
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

TZ_VN = timezone(timedelta(hours=7))

CHAIN_SQL = """
SELECT
    request_id,
    datetime(timestamp, 'unixepoch')                                AS ts_utc,
    session_id,
    turn_id,
    request_type,
    provider_id,
    leg_id,
    model_id,
    outcome_category,
    status_code,
    final_error_class,
    input_tokens,
    cached_tokens,
    ROUND(CASE WHEN input_tokens > 0 THEN 100.0 * cached_tokens / input_tokens ELSE 0 END, 2) AS cache_pct,
    output_tokens,
    latency_ms,
    warning_count,
    drift_count,
    prefix_hash,
    provider_request_id,
    since_prev_request_s,
    prior_session_turns,
    route_reason
FROM request_logs
WHERE session_id = ?
ORDER BY id DESC
LIMIT ?
"""

FREQ_SQL = """
SELECT
    event_code,
    severity,
    source,
    provider_id,
    leg_id,
    json_extract(wire_shape_json, '$.error_stage.code')   AS stage_code,
    json_extract(wire_shape_json, '$.error_stage.source') AS stage_source,
    COUNT(*)        AS cnt,
    MIN(ts_utc)     AS first_seen,
    MAX(ts_utc)     AS last_seen
FROM diagnostic_events
WHERE session_id = ?
GROUP BY event_code, severity, source, provider_id, leg_id, stage_code, stage_source
ORDER BY cnt DESC
LIMIT ?
"""

BUDGET_SQL = """
SELECT
    r.request_id,
    datetime(r.timestamp, 'unixepoch') AS ts_utc,
    r.session_id,
    r.leg_id,
    r.outcome_category,
    r.status_code,
    r.latency_ms,
    r.cached_tokens,
    r.input_tokens,
    CASE WHEN r.input_tokens > 0
         THEN ROUND(100.0 * r.cached_tokens / r.input_tokens, 2) END AS cache_pct,
    json_extract(d.context_json, '$.cancellation_source') AS cancellation_source
FROM request_logs r
LEFT JOIN diagnostic_events d
       ON d.request_id = r.request_id
      AND d.event_code IN ('NH_REQUEST_DEADLINE_EXHAUSTED', 'NH_REQUEST_DEADLINE_PRESSURE')
WHERE r.request_id = ?
ORDER BY d.id
"""

SHOW_SQL = """
SELECT
    r.request_id, r.trace_id, r.session_id, r.turn_id, r.client_id,
    datetime(r.timestamp, 'unixepoch') AS ts_utc,
    r.request_type, r.provider_id, r.leg_id, r.model_id, r.protocol,
    r.src_proto, r.outcome_category, r.status_code,
    r.final_error_class, r.final_error_message,
    r.input_tokens, r.cached_tokens, r.output_tokens, r.total_tokens,
    CASE WHEN r.input_tokens > 0
         THEN ROUND(100.0 * r.cached_tokens / r.input_tokens, 2) END AS cache_pct,
    r.latency_ms, r.cost_vnd, r.warning_count, r.drift_count,
    r.prefix_hash, r.provider_request_id, r.config_version,
    r.prior_session_turns, r.since_prev_request_s
FROM request_logs r
WHERE r.request_id = ? OR r.trace_id = ?
"""

ATTEMPTS_SQL = """
SELECT
    a.attempt_no, a.attempt_kind, a.gate_reason, a.leg_id, a.provider_id, a.model_id,
    a.status_code, a.error_class, a.error_code, a.script_action,
    a.warnings_count, a.recovered, a.cap_reached,
    a.dst_proto, a.latency_ms, a.attempt_uid,
    substr(COALESCE(a.error_message, ''), 1, 400) AS error_message_head
FROM request_attempts a
JOIN request_logs r ON r.id = a.request_log_id
WHERE r.request_id = ?
ORDER BY a.attempt_no
"""


def _resolve_db(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("NH_ROUTER_DB") or os.environ.get("NH_ROUTER_DB_PATH")
    if env:
        return Path(env).expanduser()
    # repo root = 4 cấp trên file này (<root>/.dsh/skills/nh-router-investigate/scripts/inv_query.py)
    root = Path(__file__).resolve().parents[4]
    return root / "data" / "nh_router.db"


def _connect(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        sys.exit(f"[inv_query] DB không tồn tại: {db_path}")
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _local(ts_utc: str | None) -> str:
    """Chuyển mốc UTC ('YYYY-MM-DD HH:MM:SS' hoặc ISO-8601 có 'Z') sang giờ Việt Nam."""
    if not ts_utc:
        return ""
    try:
        dt = datetime.strptime(ts_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            dt = datetime.fromisoformat(ts_utc.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return ts_utc
    return dt.astimezone(TZ_VN).strftime("%Y-%m-%d %H:%M:%S+07:00")


def _rows(cur: sqlite3.Cursor) -> list[dict]:
    out = []
    for row in cur.fetchall():
        item = dict(row)
        for key in ("ts_utc", "first_seen", "last_seen"):
            if key in item and isinstance(item[key], str):
                item[key + "_local"] = _local(item[key])
        out.append(item)
    return out


def _emit(payload: dict, as_json: bool, columns: list[str], title: str) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    items = payload.get("items") or []
    print(f"=== {title}  ({len(items)} dòng) ===")
    if not items:
        print("(trống)")
        return
    widths = {c: max(len(c), *(len(str(it.get(c, ""))) for it in items)) for c in columns}
    print(" | ".join(c.ljust(widths[c]) for c in columns))
    print("-+-".join("-" * widths[c] for c in columns))
    for it in items:
        print(" | ".join(str(it.get(c, "")).ljust(widths[c]) for c in columns))


def cmd_chain(args, db: Path) -> None:
    conn = _connect(db)
    with conn:
        cur = conn.execute(CHAIN_SQL, (args.session, args.limit))
        items = _rows(cur)
    _emit(
        {"command": "chain", "db": str(db), "session_id": args.session, "items": items},
        args.json,
        ["request_id", "ts_utc_local", "leg_id", "outcome_category", "status_code",
         "input_tokens", "cached_tokens", "cache_pct", "latency_ms", "warning_count",
         "drift_count", "prefix_hash", "since_prev_request_s"],
        f"CHUỖI CÙNG SESSION {args.session}",
    )


def cmd_freq(args, db: Path) -> None:
    conn = _connect(db)
    with conn:
        cur = conn.execute(FREQ_SQL, (args.session, args.limit))
        items = _rows(cur)
    _emit(
        {"command": "freq", "db": str(db), "session_id": args.session, "items": items},
        args.json,
        ["event_code", "severity", "source", "provider_id", "leg_id",
         "stage_code", "cnt", "first_seen_local", "last_seen_local"],
        f"TẦN SUẤT SỰ KIỆN THEO SESSION {args.session}",
    )


def cmd_budget(args, db: Path) -> None:
    conn = _connect(db)
    with conn:
        cur = conn.execute(BUDGET_SQL, (args.request_id,))
        items = _rows(cur)
        cur2 = conn.execute(ATTEMPTS_SQL, (args.request_id,))
        attempts = _rows(cur2)
    _emit(
        {"command": "budget", "db": str(db), "request_id": args.request_id,
         "items": items, "attempts": attempts},
        args.json,
        ["request_id", "ts_utc_local", "leg_id", "outcome_category", "status_code",
         "latency_ms", "cache_pct", "cancellation_source"],
        f"NGÂN SÁCH / DEADLINE {args.request_id}",
    )
    if not args.json and attempts:
        print()
        _emit(
            {"items": attempts},
            False,
            ["attempt_no", "attempt_kind", "gate_reason", "leg_id", "status_code",
             "error_class", "error_code", "script_action", "recovered"],
            "ATTEMPTS",
        )


def cmd_show(args, db: Path) -> None:
    conn = _connect(db)
    with conn:
        cur = conn.execute(SHOW_SQL, (args.request_id, args.request_id))
        items = _rows(cur)
        cur2 = conn.execute(ATTEMPTS_SQL, (args.request_id,))
        attempts = _rows(cur2)
    payload = {"command": "show", "db": str(db), "request_id": args.request_id,
               "items": items, "attempts": attempts}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if not items:
        print(f"(không thấy request {args.request_id})")
        return
    rec = items[0]
    print("=== REQUEST ===")
    for key, value in rec.items():
        print(f"{key:24s}: {value}")
    print()
    _emit(
        {"items": attempts},
        False,
        ["attempt_no", "attempt_kind", "gate_reason", "leg_id", "provider_id",
         "status_code", "error_class", "error_code", "script_action", "warnings_count",
         "recovered"],
        "ATTEMPTS",
    )


def _common_flags(parser: argparse.ArgumentParser) -> None:
    """--db/--json nhận được ở cả trước và sau subcommand."""
    parser.add_argument("--db", default=argparse.SUPPRESS,
                        help="Đường dẫn DB (mặc định NH_ROUTER_DB hoặc <repo>/data/nh_router.db)")
    parser.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="Xuất JSON envelope")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="inv_query",
        description="Truy vấn read-only (?mode=ro) hỗ trợ điều tra request nh-router.",
    )
    parser.set_defaults(db=None, json=False)
    _common_flags(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chain = sub.add_parser("chain", help="Chuỗi request cùng session_id (đo cache/latency/prefix_hash)")
    _common_flags(p_chain)
    p_chain.add_argument("--session", required=True, dest="session")
    p_chain.add_argument("--limit", type=int, default=8)
    p_chain.set_defaults(func=cmd_chain)

    p_freq = sub.add_parser("freq", help="Tần suất event_code/severity theo session_id")
    _common_flags(p_freq)
    p_freq.add_argument("--session", required=True, dest="session")
    p_freq.add_argument("--limit", type=int, default=12)
    p_freq.set_defaults(func=cmd_freq)

    p_budget = sub.add_parser("budget", help="Deadline pressure/exhausted + attempts của một request")
    _common_flags(p_budget)
    p_budget.add_argument("--request-id", required=True, dest="request_id")
    p_budget.set_defaults(func=cmd_budget)

    p_show = sub.add_parser("show", help="Bản ghi request + attempts (nhận cả req-... và trc-...)")
    _common_flags(p_show)
    p_show.add_argument("--request-id", required=True, dest="request_id")
    p_show.set_defaults(func=cmd_show)

    args = parser.parse_args(argv)
    db = _resolve_db(args.db)
    args.func(args, db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
