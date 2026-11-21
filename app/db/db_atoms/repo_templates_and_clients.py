"""[ATOM] db/db_atoms/repo_templates_and_clients — SQL CRUD cho templates, template_legs, clients & client_assignments.
CLI: internal (via nhctl draft / nhctl client) | Tool: none | Spec: BACKEND-PLAN.md §4 (BR-02)
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: dict | list | bool"""
from __future__ import annotations

import sqlite3
import time
from typing import Any


def list_templates_with_legs(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM templates ORDER BY sort_order ASC, created_at DESC").fetchall()
    result: list[dict[str, Any]] = []
    for t in rows:
        leg_rows = conn.execute(
            "SELECT leg_id FROM template_legs WHERE template_id = ? ORDER BY position ASC",
            (t["id"],),
        ).fetchall()
        item = dict(t)
        item["leg_ids"] = [lr["leg_id"] for lr in leg_rows]
        result.append(item)
    return result


def upsert_templates_and_legs(conn: sqlite3.Connection, templates: list[dict[str, Any]]) -> None:
    """Upsert danh sách templates và đồng bộ template_legs (chưa xóa template thừa)."""
    now = time.time()
    conn.execute("DELETE FROM template_legs")
    for idx, tpl in enumerate(templates):
        conn.execute(
            "INSERT INTO templates(id, name, sort_order, created_at, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, sort_order=excluded.sort_order, updated_at=excluded.updated_at",
            (tpl["id"], tpl["name"], int(tpl.get("sort_order", idx)), now, now),
        )
        for pos, leg_id in enumerate(tpl.get("leg_ids", [])):
            conn.execute(
                "INSERT INTO template_legs(template_id, leg_id, position) VALUES (?, ?, ?)",
                (tpl["id"], leg_id, pos),
            )


def prune_removed_templates(conn: sqlite3.Connection, keep_ids: list[str]) -> None:
    """Xóa các template không còn trong danh sách (gọi SAU khi cập nhật client_assignments)."""
    if keep_ids:
        ph = ",".join("?" for _ in keep_ids)
        conn.execute(f"DELETE FROM templates WHERE id NOT IN ({ph})", keep_ids)
    else:
        conn.execute("DELETE FROM templates")


def find_templates_using_leg(conn: sqlite3.Connection, leg_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT t.id, t.name, tl.position FROM template_legs tl "
        "JOIN templates t ON tl.template_id = t.id WHERE tl.leg_id = ? ORDER BY t.sort_order ASC",
        (leg_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def insert_client(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    conn.execute(
        "INSERT INTO clients(id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            data["id"], data["name"], data["token_hash"], data["token_ciphertext"],
            data["token_masked"], 1 if data.get("enabled", True) else 0,
            1 if data.get("is_internal", False) else 0, now, now,
        ),
    )
    return get_client(conn, data["id"]) or {}


def get_client(conn: sqlite3.Connection, client_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    return dict(row) if row else None


def list_clients(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM clients ORDER BY is_internal ASC, created_at ASC").fetchall()
    return [dict(r) for r in rows]


def update_client_fields(conn: sqlite3.Connection, client_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {"name", "token_hash", "token_ciphertext", "token_masked", "enabled"}
    updates = {k: ((1 if v else 0) if k == "enabled" else v) for k, v in fields.items() if k in allowed}
    if not updates:
        return get_client(conn, client_id)
    updates["updated_at"] = time.time()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    conn.execute(f"UPDATE clients SET {set_clause} WHERE id = ?", (*updates.values(), client_id))
    return get_client(conn, client_id)


def delete_client(conn: sqlite3.Connection, client_id: str) -> bool:
    cur = conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    return cur.rowcount > 0


def get_all_client_assignments(conn: sqlite3.Connection) -> dict[str, dict[str, str | None]]:
    clients = [r["id"] for r in conn.execute("SELECT id FROM clients").fetchall()]
    result: dict[str, dict[str, str | None]] = {
        cid: {"TEXT_TOOL": None, "VISION": None, "IMAGE": None, "VIDEO": None} for cid in clients
    }
    for row in conn.execute("SELECT client_id, request_type, template_id FROM client_assignments").fetchall():
        result.setdefault(row["client_id"], {"TEXT_TOOL": None, "VISION": None, "IMAGE": None, "VIDEO": None})[
            row["request_type"]
        ] = row["template_id"]
    return result


def upsert_client_assignment(
    conn: sqlite3.Connection, client_id: str, request_type: str, template_id: str | None
) -> None:
    if template_id is None:
        conn.execute(
            "DELETE FROM client_assignments WHERE client_id = ? AND request_type = ?",
            (client_id, request_type),
        )
    else:
        conn.execute(
            "INSERT INTO client_assignments(client_id, request_type, template_id) VALUES (?, ?, ?) "
            "ON CONFLICT(client_id, request_type) DO UPDATE SET template_id = excluded.template_id",
            (client_id, request_type, template_id),
        )
