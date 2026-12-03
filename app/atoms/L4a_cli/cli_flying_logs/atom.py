"""[ATOM] L4a_cli/cli_flying_logs — Read-only metadata rows for floating desktop logs
Layer: L4a_cli
CLI: nhctl flying-logs | Tool: none
Tx: owner | Inputs: db_path, tab, limit -> Outputs: list[dict[str, str]]
"""
from __future__ import annotations

import sqlite3
import unicodedata
from datetime import datetime
from pathlib import Path
from time import monotonic
from typing import Any

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L1_persistence.repo_logs_query import query_request_logs, query_turn_logs
from app.atoms.L1_persistence.repo_logs_sessions import query_session_logs
from app.atoms.L1_persistence.sqlite_tx import read_transaction


def _text(value: object, limit: int = 80) -> str:
    raw = str(value or "")
    clean = "".join(" " if unicodedata.category(char).startswith("C") else char for char in raw)
    return " ".join(redact_secrets(clean).split())[:limit]


def _status(item: dict[str, Any], tab: str) -> str:
    code = int(item.get("status_code") or 0)
    outcome = item.get("outcome_category", "")
    disconnected = code == 499 or item.get("final_error_class") == "client_disconnected"
    failed = code >= 400 or outcome in {
        "final_error", "gate_blocked_all", "client_4xx", "client_disabled", "unassigned_type",
    }
    if item.get("_error_count", 0) > 0 or failed and not disconnected:
        return "error"
    if code == 499 or outcome in {"recovered", "client_disconnected"} or any(
        item.get(key, 0) for key in ("warning_count", "drift_count", "recovered_count", "disconnected_count")
    ):
        return "warning"
    return "ok"


def _clock(timestamp: object) -> str:
    try:
        return datetime.fromtimestamp(float(timestamp)).strftime("%H:%M:%S")
    except (ValueError, TypeError, OverflowError, OSError):
        return "--:--:--"


def _row(item: dict[str, Any], tab: str) -> dict[str, str]:
    status = _status(item, tab)
    identity = item.get({"req": "request_id", "prompt": "turn_id", "session": "session_id"}[tab])
    client = item.get("client_label") or item.get("client_id") or "unknown client"
    summary = f"{_text(identity)} · {_text(client)}"
    if tab == "req":
        summary += f" · {_text(item.get('model_id') or 'unknown model')}"
    code = item.get("status_code")
    detail = f"{status}"
    if code:
        detail += f" HTTP {int(code)}"
    if tab != "req":
        detail += f" · {int(item.get('request_count') or 0)} req"
    if tab == "session":
        detail += f" · {int(item.get('turn_count') or 0)} turns"
    inp, out, cached = (int(item.get(key) or 0) for key in ("input_tokens", "output_tokens", "cached_tokens"))
    pct = min(100, max(0, cached * 100 / inp)) if inp > 0 else 0
    detail += f" · in {inp} / out {out} · cache {cached} ({pct:.0f}%)"
    timestamp = item.get("timestamp") if tab == "req" else item.get("last_at")
    return {"time": _clock(timestamp), "summary": _text(summary, 300), "detail": _text(detail, 300), "status": status}


def _aggregate_metadata(conn: sqlite3.Connection, items: list[dict[str, Any]], tab: str) -> None:
    if not items:
        return
    columns = ("session_id", "turn_id") if tab == "prompt" else ("session_id",)
    predicate = " AND ".join(f"{column}=?" for column in columns)
    clauses = " OR ".join(f"({predicate})" for _ in items)
    args = [item[column] for item in items for column in columns]
    group = ",".join(columns)
    rows = conn.execute(
        f"SELECT {group},MAX(timestamp),SUM(CASE WHEN status_code!=499 "
        "AND final_error_class!='client_disconnected' AND (status_code>=400 OR outcome_category IN "
        "('final_error','gate_blocked_all','client_4xx','client_disabled','unassigned_type')) "
        f"THEN 1 ELSE 0 END) FROM request_logs WHERE {clauses} GROUP BY {group}", args,
    ).fetchall()
    metadata = {tuple(row[:-2]): (row[-2], row[-1]) for row in rows}
    for item in items:
        item["last_at"], item["_error_count"] = metadata[tuple(item[column] for column in columns)]


def read_recent_logs(db_path: str | Path, tab: str = "req", limit: int = 15) -> list[dict[str, str]]:
    """Return bounded, newest-first metadata; OSError is recoverable by the GUI refresh loop."""
    if tab not in ("req", "prompt", "session"):
        raise ValueError("tab must be req, prompt, or session")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 15:
        raise ValueError("limit must be an integer in 1..15")
    query = {"req": query_request_logs, "prompt": query_turn_logs, "session": query_session_logs}[tab]
    try:
        with read_transaction(Path(db_path), timeout_ms=1000) as conn:
            deadline = monotonic() + 2.0
            conn.set_progress_handler(lambda: monotonic() >= deadline, 1000)
            items = query(conn, page=1, page_size=limit, sort_by="timestamp", sort_dir="desc", include_summary=False)["items"]
            if tab != "req":
                _aggregate_metadata(conn, items, tab)
            return [_row(item, tab) for item in items[:limit]]
    except (sqlite3.Error, OSError):
        raise OSError("Logs database unavailable; retry after the router database is ready.") from None
