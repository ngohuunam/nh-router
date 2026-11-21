"""[ATOM] db/db_atoms/repo_providers_and_wallets — SQL CRUD cho bảng providers & wallet_snapshots.
CLI: internal (via nhctl provider) | Tool: none | Spec: BACKEND-PLAN.md §4, UI-SPEC.md §12-13
Tx: participant | Inputs: (conn: sqlite3.Connection, ...) -> Outputs: dict | list | None"""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any


def bump_catalog_revision(conn: sqlite3.Connection, updated_by: str = "ui_admin") -> int:
    """Tăng catalog_revision trong routing_state_meta khi catalog thay đổi trực tiếp."""
    now = time.time()
    conn.execute(
        "UPDATE routing_state_meta SET catalog_revision = catalog_revision + 1, "
        "updated_at = ?, updated_by = ? WHERE id = 1",
        (now, updated_by),
    )
    row = conn.execute("SELECT catalog_revision FROM routing_state_meta WHERE id = 1").fetchone()
    return int(row["catalog_revision"]) if row else 1


def insert_provider(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    conn.execute(
        """INSERT INTO providers (
            id, name, prefix, base_url, protocol, auth_mode, billing_mode, status,
            balance_api_path, poll_interval_sec, topup_url, plan_name, quota_unit,
            quota_limit, reset_day, manage_url, extra_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            data["id"], data["name"], data["prefix"], data["base_url"], data["protocol"],
            data["auth_mode"], data["billing_mode"], data.get("status", "active"),
            data.get("balance_api_path", ""), int(data.get("poll_interval_sec", 300)),
            data.get("topup_url", ""), data.get("plan_name", ""),
            data.get("quota_unit", "tokens"), float(data.get("quota_limit", 0.0)),
            int(data.get("reset_day", 1)), data.get("manage_url", ""),
            json.dumps(data.get("extra", {}), ensure_ascii=False), now, now,
        ),
    )
    return get_provider(conn, data["id"]) or {}


def get_provider(conn: sqlite3.Connection, provider_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM providers WHERE id = ?", (provider_id,)).fetchone()
    return dict(row) if row else None


def list_providers(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM providers ORDER BY created_at ASC").fetchall()
    return [dict(r) for r in rows]


def update_provider(conn: sqlite3.Connection, provider_id: str, fields: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        "name", "prefix", "base_url", "protocol", "auth_mode", "billing_mode", "status",
        "balance_api_path", "poll_interval_sec", "topup_url", "last_balance_vnd",
        "last_balance_raw", "last_balance_at", "plan_name", "quota_unit", "quota_limit",
        "quota_used_api", "quota_source_note", "quota_used_at", "reset_day", "manage_url",
        "quota_exhausted_until", "last_ping_ms", "last_ping_status", "last_ping_at",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_provider(conn, provider_id)
    updates["updated_at"] = time.time()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    conn.execute(f"UPDATE providers SET {set_clause} WHERE id = ?", (*updates.values(), provider_id))
    return get_provider(conn, provider_id)


def delete_provider(conn: sqlite3.Connection, provider_id: str) -> bool:
    cur = conn.execute("DELETE FROM providers WHERE id = ?", (provider_id,))
    return cur.rowcount > 0


def insert_wallet_snapshot(
    conn: sqlite3.Connection,
    provider_id: str,
    balance_vnd: float,
    delta_vnd: float = 0.0,
    is_anomaly: bool = False,
    note: str = "",
) -> int:
    cur = conn.execute(
        "INSERT INTO wallet_snapshots(provider_id, timestamp, balance_vnd, delta_vnd, is_anomaly, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (provider_id, time.time(), balance_vnd, delta_vnd, 1 if is_anomaly else 0, note),
    )
    return int(cur.lastrowid or 0)


def list_wallet_snapshots(conn: sqlite3.Connection, provider_id: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
    if provider_id:
        rows = conn.execute(
            "SELECT * FROM wallet_snapshots WHERE provider_id = ? ORDER BY timestamp DESC LIMIT ?",
            (provider_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM wallet_snapshots ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]
