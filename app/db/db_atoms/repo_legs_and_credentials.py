"""[ATOM] db/db_atoms/repo_legs_and_credentials — SQL CRUD cho legs, leg_credentials (BR-08) & key_reveal_logs.
CLI: internal (via nhctl leg / nhctl key) | Tool: none | Spec: BACKEND-PLAN.md §4 (BR-04, BR-07, BR-08)
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: dict | list | bool"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any


def insert_leg(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    catalog_caps = data["catalog_capabilities"]
    caps = data.get("capabilities", catalog_caps)
    conn.execute(
        """INSERT INTO legs (
            id, provider_id, name, model_id, enabled, entity_revision, key_generation,
            catalog_capabilities_json, capabilities_json, max_context, allow_context_up_to,
            max_output, allow_output_up_to, time_windows_json, error_script_preset,
            error_script_json, pricing_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["id"], data["provider_id"], data["name"], data["model_id"],
            1 if data.get("enabled", True) else 0,
            json.dumps(catalog_caps, ensure_ascii=False),
            json.dumps(caps, ensure_ascii=False),
            int(data.get("max_context", 128000)),
            int(data.get("allow_context_up_to", data.get("max_context", 128000))),
            int(data.get("max_output", 8192)),
            int(data.get("allow_output_up_to", data.get("max_output", 8192))),
            json.dumps(data.get("time_windows", []), ensure_ascii=False),
            data.get("error_script_preset", "standard"),
            json.dumps(data.get("error_script", {}), ensure_ascii=False),
            json.dumps(data.get("pricing", {}), ensure_ascii=False),
            now, now,
        ),
    )
    return get_leg(conn, data["id"]) or {}


def get_leg(conn: sqlite3.Connection, leg_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM legs WHERE id = ?", (leg_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["capabilities"] = json.loads(item["capabilities_json"])
    item["catalog_capabilities"] = json.loads(item["catalog_capabilities_json"])
    item["time_windows"] = json.loads(item["time_windows_json"])
    item["error_script"] = json.loads(item["error_script_json"])
    item["pricing"] = json.loads(item["pricing_json"])
    return item


def list_legs(conn: sqlite3.Connection, provider_id: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT id FROM legs WHERE provider_id = ? ORDER BY created_at ASC" if provider_id else "SELECT id FROM legs ORDER BY created_at ASC"
    rows = conn.execute(sql, (provider_id,) if provider_id else ()).fetchall()
    return [leg for r in rows if (leg := get_leg(conn, r["id"])) is not None]


def update_leg_fields(conn: sqlite3.Connection, leg_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
    json_map = {
        "capabilities": "capabilities_json", "catalog_capabilities": "catalog_capabilities_json",
        "time_windows": "time_windows_json", "error_script": "error_script_json", "pricing": "pricing_json",
    }
    scalar_cols = {"name", "model_id", "enabled", "max_context", "allow_context_up_to",
                   "max_output", "allow_output_up_to", "error_script_preset"}
    updates: dict[str, Any] = {}
    for k, v in fields.items():
        if k in json_map:
            updates[json_map[k]] = json.dumps(v, ensure_ascii=False)
        elif k in scalar_cols:
            updates[k] = (1 if v else 0) if k == "enabled" else v
    if not updates:
        return get_leg(conn, leg_id)
    set_clause = ", ".join(f"{col} = ?" for col in updates)
    conn.execute(
        f"UPDATE legs SET {set_clause}, entity_revision = entity_revision + 1, updated_at = ? WHERE id = ?",
        (*updates.values(), time.time(), leg_id),
    )
    return get_leg(conn, leg_id)


def delete_leg(conn: sqlite3.Connection, leg_id: str) -> bool:
    cur = conn.execute("DELETE FROM legs WHERE id = ?", (leg_id,))
    return cur.rowcount > 0


def insert_credential(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    conn.execute("UPDATE legs SET key_generation = key_generation + 1 WHERE id = ?", (data["leg_id"],))
    gen_row = conn.execute("SELECT key_generation FROM legs WHERE id = ?", (data["leg_id"],)).fetchone()
    gen = int(gen_row["key_generation"]) if gen_row else 1
    conn.execute(
        """INSERT INTO leg_credentials (
            id, leg_id, cred_type, label, secret_ciphertext, masked_value, key_fingerprint,
            key_generation, oauth_email, oauth_refresh_ciphertext, oauth_expires_at,
            status, sort_order, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["id"], data["leg_id"], data["cred_type"], data["label"],
            data["secret_ciphertext"], data["masked_value"], data["key_fingerprint"], gen,
            data.get("oauth_email", ""), data.get("oauth_refresh_ciphertext", ""),
            float(data.get("oauth_expires_at", 0.0)), data.get("status", "active"),
            int(data.get("sort_order", 0)), now,
        ),
    )
    return get_credential(conn, data["id"]) or {}


def get_credential(conn: sqlite3.Connection, cred_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT c.*, l.provider_id FROM leg_credentials c JOIN legs l ON c.leg_id = l.id WHERE c.id = ?",
        (cred_id,),
    ).fetchone()
    return dict(row) if row else None


def list_credentials_for_leg(conn: sqlite3.Connection, leg_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT c.*, l.provider_id FROM leg_credentials c JOIN legs l ON c.leg_id = l.id "
        "WHERE c.leg_id = ? ORDER BY c.sort_order ASC, c.created_at ASC",
        (leg_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def update_credential_status(
    conn: sqlite3.Connection, cred_id: str, expected_generation: int, status: str,
    cooldown_until: float = 0.0, last_error: str = "",
) -> bool:
    cur = conn.execute(
        "UPDATE leg_credentials SET status = ?, cooldown_until = ?, last_error = ? "
        "WHERE id = ? AND key_generation = ?",
        (status, cooldown_until, last_error, cred_id, expected_generation),
    )
    return cur.rowcount > 0


def delete_credential(conn: sqlite3.Connection, cred_id: str) -> bool:
    cur = conn.execute("DELETE FROM leg_credentials WHERE id = ?", (cred_id,))
    return cur.rowcount > 0


def insert_key_reveal_log(conn: sqlite3.Connection, cred_id: str, leg_id: str, actor: str) -> None:
    conn.execute(
        "INSERT INTO key_reveal_logs(cred_id, leg_id, actor, confirmed, revealed_at) VALUES (?, ?, ?, 1, ?)",
        (cred_id, leg_id, actor, time.time()),
    )


def list_key_reveal_logs(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM key_reveal_logs ORDER BY revealed_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]
