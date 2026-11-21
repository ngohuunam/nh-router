"""[ATOM] db/db_atoms/repo_drafts_and_versions — SQL CRUD cho routing_state_meta, routing_drafts & routing_versions.
CLI: internal (via nhctl draft / nhctl version) | Tool: none | Spec: BACKEND-PLAN.md §4 (BR-06, BR-07)
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: dict | list | None"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any


def get_state_meta(conn: sqlite3.Connection) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM routing_state_meta WHERE id = 1").fetchone()
    return dict(row) if row else {"current_version": 1, "catalog_revision": 1, "summary": ""}


def update_state_meta_version(
    conn: sqlite3.Connection, new_version: int, updated_by: str, summary: str
) -> None:
    conn.execute(
        "UPDATE routing_state_meta SET current_version = ?, updated_at = ?, updated_by = ?, summary = ? WHERE id = 1",
        (new_version, time.time(), updated_by, summary),
    )


def insert_draft(
    conn: sqlite3.Connection, draft_id: str, base_version: int, owner_principal: str,
    state: dict[str, Any], created_by: str,
) -> dict[str, Any]:
    now = time.time()
    conn.execute(
        "INSERT INTO routing_drafts(draft_id, base_version, draft_revision, owner_principal, "
        "state_json, ops_json, status, created_by, created_at, updated_at) "
        "VALUES (?, ?, 1, ?, ?, '[]', 'open', ?, ?, ?)",
        (draft_id, base_version, owner_principal, json.dumps(state, ensure_ascii=False), created_by, now, now),
    )
    return get_draft(conn, draft_id) or {}


def get_draft(conn: sqlite3.Connection, draft_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM routing_drafts WHERE draft_id = ?", (draft_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["state"] = json.loads(item["state_json"])
    item["ops"] = json.loads(item["ops_json"])
    return item


def update_draft_state(
    conn: sqlite3.Connection, draft_id: str, state: dict[str, Any], ops: list[dict[str, Any]]
) -> dict[str, Any] | None:
    conn.execute(
        "UPDATE routing_drafts SET state_json = ?, ops_json = ?, draft_revision = draft_revision + 1, "
        "updated_at = ? WHERE draft_id = ? AND status = 'open'",
        (json.dumps(state, ensure_ascii=False), json.dumps(ops, ensure_ascii=False), time.time(), draft_id),
    )
    return get_draft(conn, draft_id)


def mark_draft_status(conn: sqlite3.Connection, draft_id: str, status: str) -> None:
    conn.execute(
        "UPDATE routing_drafts SET status = ?, updated_at = ? WHERE draft_id = ?",
        (status, time.time(), draft_id),
    )


def list_open_drafts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT draft_id FROM routing_drafts WHERE status = 'open'").fetchall()
    return [d for r in rows if (d := get_draft(conn, r["draft_id"])) is not None]


def insert_routing_version(
    conn: sqlite3.Connection, version: int, snapshot: dict[str, Any],
    diff_summary: str, diff_lines: list[str], committed_by: str,
) -> None:
    conn.execute(
        "INSERT INTO routing_versions(version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            version,
            json.dumps(snapshot, ensure_ascii=False),
            diff_summary,
            json.dumps(diff_lines, ensure_ascii=False),
            committed_by,
            time.time(),
        ),
    )


def get_routing_version(conn: sqlite3.Connection, version: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM routing_versions WHERE version = ?", (version,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["snapshot"] = json.loads(item["snapshot_json"])
    item["diff_lines"] = json.loads(item["diff_lines_json"])
    return item


def list_routing_versions(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT version, diff_summary, diff_lines_json, committed_by, committed_at "
        "FROM routing_versions ORDER BY version DESC LIMIT ?",
        (limit,),
    ).fetchall()
    result = []
    for r in rows:
        item = dict(r)
        item["diff_lines"] = json.loads(item["diff_lines_json"])
        result.append(item)
    return result
