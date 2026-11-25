"""[ATOM] L1_persistence/repo_logs_tags_wallet — Log tags, retention purging, and provider wallet snapshots
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, tag/wallet args -> Outputs: dict, list, bool
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from typing import Any

from app.atoms.L1_persistence.repo_logs_write import _rows, _ts
from app.atoms.L1_persistence.repo_routing_snapshot import backfill_v1_leg_states
from app.atoms.L1_persistence.repo_row_codec import (
    CatalogNotFoundError,
    bump_catalog_revision,
    parse_catalog_float,
    rows_to_dicts,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, get_db_lock, open_connection


def list_tags(conn: sqlite3.Connection, *, target_type: str | None = None) -> list[dict[str, Any]]:
    w, args = (" WHERE target_type = ?", [target_type]) if target_type else ("", [])
    return _rows(
        conn.execute(
            f"SELECT tag, MIN(color_index) AS color_index, COUNT(*) AS count "
            f"FROM log_tags{w} GROUP BY tag ORDER BY count DESC, tag ASC",
            args,
        )
    )


def add_log_tag(
    conn: sqlite3.Connection,
    target_id: str,
    tag: str,
    *,
    target_type: str = "request",
    color_index: int | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    tg, tid = tag.strip(), target_id.strip()
    if target_type not in ("request", "turn") or not tid or not tg:
        raise ValueError("Invalid tag target or empty tag")
    if len(tg) > 64 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in tg):
        raise ValueError("tag must be <= 64 printable characters")
    cidx = int(hashlib.md5(tg.encode()).hexdigest(), 16) % 8 if color_index is None else int(color_index) % 8
    conn.execute(
        "INSERT OR IGNORE INTO log_tags (target_type, target_id, tag, color_index, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (target_type, tid, tg, cidx, _ts(now)),
    )
    return _rows(
        conn.execute(
            "SELECT id, target_type, target_id, tag, color_index, created_at "
            "FROM log_tags WHERE target_type = ? AND target_id = ? AND tag = ?",
            (target_type, tid, tg),
        )
    )[0]


def remove_log_tag(
    conn: sqlite3.Connection,
    target_id: str,
    tag: str,
    *,
    target_type: str = "request",
) -> bool:
    cur = conn.execute(
        "DELETE FROM log_tags WHERE target_type = ? AND target_id = ? AND tag = ?",
        (target_type, target_id.strip(), tag.strip()),
    )
    return bool(cur.rowcount > 0)


def _del_batch(
    conn: sqlite3.Connection,
    tbl: str,
    pk: str,
    where: str,
    args: Sequence[Any],
    bs: int,
    mb: int,
    *,
    order_by: str = "",
) -> int:
    tot = 0
    order_sql = f" ORDER BY {order_by}" if order_by else ""
    for _ in range(max(1, mb)):
        cur = conn.execute(
            f"DELETE FROM {tbl} WHERE {pk} IN (SELECT {pk} FROM {tbl} WHERE {where}{order_sql} LIMIT ?)",
            [*args, bs],
        )
        n = int(cur.rowcount or 0)
        tot += n
        if n < bs:
            break
    return tot


def purge_expired_logs(
    conn: sqlite3.Connection,
    *,
    log_retention_days: int = 60,
    audit_retention_days: int = 180,
    batch_size: int = 1000,
    max_batches: int = 1,
    now: float | None = None,
) -> dict[str, int]:
    ts = _ts(now)
    log_cut = ts - max(1, log_retention_days) * 86400.0
    aud_cut = ts - max(1, audit_retention_days) * 86400.0
    bs = max(1, int(batch_size))
    mb = max(1, int(max_batches))
    orphan_tag_where = (
        "(target_type='request' AND NOT EXISTS "
        "(SELECT 1 FROM request_logs r WHERE r.request_id = log_tags.target_id)) "
        "OR (target_type='turn' AND NOT EXISTS "
        "(SELECT 1 FROM request_logs r WHERE (r.session_id || '::' || r.turn_id) = log_tags.target_id))"
    )
    ver_keep_where = (
        "committed_at < ? AND version != 1 "
        "AND version != COALESCE((SELECT current_version FROM routing_state_meta WHERE id=1), 1) "
        "AND version NOT IN (SELECT version FROM routing_versions ORDER BY version DESC LIMIT 1000)"
    )
    fold_rows = conn.execute(
        f"SELECT snapshot_json FROM routing_versions WHERE {ver_keep_where} ORDER BY version ASC LIMIT ?",
        (aud_cut, bs * mb),
    ).fetchall()
    prev_seq: list[dict[str, Any]] = []
    for (raw_sj,) in fold_rows:
        try:
            snap_d = json.loads(raw_sj) if raw_sj else {}
        except json.JSONDecodeError:
            snap_d = {}
        if isinstance(snap_d, dict) and isinstance(snap_d.get("prev_leg_states"), dict):
            prev_seq.append(snap_d["prev_leg_states"])
    backfill_v1_leg_states(conn, prev_seq)
    return {
        "request_logs": _del_batch(conn, "request_logs", "id", "timestamp < ?", (log_cut,), bs, mb),
        "log_tags": _del_batch(conn, "log_tags", "id", orphan_tag_where, (), bs, mb),
        "sessions": _del_batch(conn, "sessions", "session_id", "last_active_ts < ?", (log_cut,), bs, mb),
        "key_reveal_logs": _del_batch(conn, "key_reveal_logs", "id", "revealed_at < ?", (aud_cut,), bs, mb),
        "wallet_snapshots": _del_batch(conn, "wallet_snapshots", "id", "timestamp < ?", (aud_cut,), bs, mb),
        "routing_versions": _del_batch(
            conn, "routing_versions", "version", ver_keep_where, (aud_cut,), bs, mb, order_by="version ASC",
        ),
    }


def record_wallet_snapshot(
    conn: sqlite3.Connection,
    provider_id: str,
    balance_vnd: float,
    *,
    note: str = "",
    anomaly_threshold_pct: float = 50.0,
    now: float | None = None,
) -> dict[str, Any]:
    if not conn.execute("SELECT 1 FROM providers WHERE id = ?", (provider_id,)).fetchone():
        raise CatalogNotFoundError(f"Provider not found: {provider_id}")
    ts = _ts(now)
    bal = parse_catalog_float(balance_vnd, "balance_vnd")
    prev = conn.execute(
        "SELECT balance_vnd FROM wallet_snapshots WHERE provider_id = ? ORDER BY timestamp DESC, id DESC LIMIT 1",
        (provider_id,),
    ).fetchone()
    delta = 0.0 if prev is None else bal - float(prev[0])
    is_anom = prev is not None and float(prev[0]) > 0 and abs(delta) / float(prev[0]) * 100.0 >= anomaly_threshold_pct
    anom = 1 if is_anom else 0
    cur = conn.execute(
        "INSERT INTO wallet_snapshots (provider_id, timestamp, balance_vnd, delta_vnd, is_anomaly, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (provider_id, ts, bal, delta, anom, note),
    )
    conn.execute(
        "UPDATE providers SET last_balance_vnd = ?, last_balance_at = ?, updated_at = ? WHERE id = ?",
        (bal, ts, ts, provider_id),
    )
    bump_catalog_revision(conn, ts)
    return {
        "id": cur.lastrowid,
        "provider_id": provider_id,
        "timestamp": ts,
        "balance_vnd": bal,
        "delta_vnd": delta,
        "is_anomaly": bool(anom),
        "note": note,
    }


def list_wallet_snapshots(
    conn: sqlite3.Connection,
    provider_id: str | None = None,
    *,
    limit: int = 50,
) -> list[dict[str, Any]]:
    lim = max(1, min(500, int(limit)))
    q = "SELECT id, provider_id, timestamp, balance_vnd, delta_vnd, is_anomaly, note FROM wallet_snapshots"
    if provider_id:
        sql = f"{q} WHERE provider_id = ? ORDER BY timestamp DESC, id DESC LIMIT ?"
        args: tuple[Any, ...] = (provider_id, lim)
    else:
        sql = f"{q} ORDER BY timestamp DESC, id DESC LIMIT ?"
        args = (lim,)
    return rows_to_dicts(conn.execute(sql, args), bools=("is_anomaly",))


def run_wal_checkpoint(conn: sqlite3.Connection, mode: str = "TRUNCATE") -> tuple[int, int, int]:
    """Execute PRAGMA wal_checkpoint on an autocommit connection outside transaction()."""
    if conn.in_transaction:
        raise sqlite3.OperationalError("run_wal_checkpoint must be called outside an active transaction")
    eff_mode = mode.upper() if mode.upper() in ("PASSIVE", "FULL", "RESTART", "TRUNCATE") else "TRUNCATE"
    row = conn.execute(f"PRAGMA wal_checkpoint({eff_mode})").fetchone()
    return (int(row[0]), int(row[1]), int(row[2])) if row else (0, 0, 0)


def run_wal_checkpoint_autocommit(db_path: DbPath, mode: str = "TRUNCATE") -> tuple[int, int, int]:
    with get_db_lock(db_path):
        conn = open_connection(db_path, readonly=False)
        try:
            return run_wal_checkpoint(conn, mode=mode)
        finally:
            conn.close()


def purge_oldest_logs_for_size_cap(conn: sqlite3.Connection, *, batch_size: int = 500) -> dict[str, int]:
    """Delete oldest DEBUG diagnostics and oldest request_logs batch when DB exceeds size cap."""
    bs = max(1, int(batch_size))
    diag_del = _del_batch(
        conn, "diagnostic_events", "id",
        "id IN (SELECT id FROM diagnostic_events WHERE severity = 'DEBUG' ORDER BY ts_utc ASC, id ASC LIMIT ?)",
        (bs,), bs, 1,
    )
    req_del = _del_batch(
        conn, "request_logs", "id",
        "id IN (SELECT id FROM request_logs ORDER BY timestamp ASC, id ASC LIMIT ?)",
        (bs,), bs, 1,
    )
    orphan_where = (
        "(target_type='request' AND NOT EXISTS (SELECT 1 FROM request_logs r WHERE r.request_id = log_tags.target_id)) "
        "OR (target_type='turn' AND NOT EXISTS "
        "(SELECT 1 FROM request_logs r WHERE (r.session_id || '::' || r.turn_id) = log_tags.target_id))"
    )
    tag_del = _del_batch(conn, "log_tags", "id", orphan_where, (), bs, 1)
    return {"diagnostic_events": diag_del, "request_logs": req_del, "log_tags": tag_del}
