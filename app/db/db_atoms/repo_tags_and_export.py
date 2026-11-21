"""[ATOM] db/db_atoms/repo_tags_and_export — Gắn/gỡ tag Logs (COMPONENTS §Y) & xuất JSONL/CSV/JSON.
CLI: internal (via nhctl logs tag|untag|export) | Tool: none | Spec: UI-SPEC.md §14, COMPONENTS.md §Y
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: list | str | bool"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
from typing import Any

from app.db.db_atoms.repo_logs_query_and_turns import build_logs_where_clause


def add_log_tag(
    conn: sqlite3.Connection, target_type: str, target_id: str, tag: str, color_index: int = 0
) -> dict[str, Any]:
    now = time.time()
    clean_tag = tag.strip()
    conn.execute(
        "INSERT OR IGNORE INTO log_tags(target_type, target_id, tag, color_index, created_at) VALUES (?, ?, ?, ?, ?)",
        (target_type, target_id, clean_tag, color_index % 8, now),
    )
    row = conn.execute(
        "SELECT * FROM log_tags WHERE target_type = ? AND target_id = ? AND tag = ?",
        (target_type, target_id, clean_tag),
    ).fetchone()
    return dict(row) if row else {}


def remove_log_tag(conn: sqlite3.Connection, target_type: str, target_id: str, tag: str) -> bool:
    cur = conn.execute(
        "DELETE FROM log_tags WHERE target_type = ? AND target_id = ? AND tag = ?",
        (target_type, target_id, tag.strip()),
    )
    return cur.rowcount > 0


def list_tags_for_target(conn: sqlite3.Connection, target_type: str, target_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM log_tags WHERE target_type = ? AND target_id = ? ORDER BY created_at ASC",
        (target_type, target_id),
    ).fetchall()
    return [dict(r) for r in rows]


def export_logs_content(
    conn: sqlite3.Connection, filters: dict[str, Any], view: str = "requests", fmt: str = "jsonl"
) -> str:
    """Xuất toàn bộ logs theo bộ lọc (KHÔNG chứa client_token hay API key bí mật)."""
    where_sql, params = build_logs_where_clause(filters)
    if view == "turns":
        rows = conn.execute(
            f"SELECT r.session_id, r.turn_id, MIN(r.timestamp) AS started_at, MAX(r.client_label) AS client_label, "
            f"COUNT(*) AS request_count, SUM(r.input_tokens) AS input_tokens, SUM(r.cached_tokens) AS cached_tokens, "
            f"SUM(r.output_tokens) AS output_tokens, SUM(r.cost_vnd) AS cost_vnd, "
            f"SUM(r.official_cost_vnd) AS official_cost_vnd "
            f"FROM request_logs r WHERE {where_sql} GROUP BY r.session_id, r.turn_id ORDER BY started_at DESC",
            params,
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT request_id, timestamp, session_id, turn_id, client_id, client_label, request_type, "
            f"template_name, provider_id, leg_id, model_id, config_version, path_summary, outcome_category, "
            f"status_code, final_error_class, input_tokens, cached_tokens, output_tokens, total_tokens, "
            f"cost_vnd, official_cost_vnd, saved_vnd, latency_ms, verification_status "
            f"FROM request_logs r WHERE {where_sql} ORDER BY r.timestamp DESC",
            params,
        ).fetchall()

    records = [dict(r) for r in rows]
    if fmt == "json":
        return json.dumps(records, ensure_ascii=False, indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        if records:
            writer = csv.DictWriter(buf, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
        return buf.getvalue()
    return "\n".join(json.dumps(rec, ensure_ascii=False) for rec in records)
