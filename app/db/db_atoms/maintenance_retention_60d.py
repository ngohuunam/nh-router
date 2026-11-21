"""[ATOM] db/db_atoms/maintenance_retention_60d — Purge log 60 ngày theo lô LIMIT 1000 & dọn tag/session mồ côi.
CLI: internal (via background maintenance) | Tool: none | Spec: BACKEND-PLAN.md §5.6 (BI-09)
Tx: owner | Inputs: (StorageManager, retention_days, audit_days) -> Outputs: dict"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.db.storage import StorageManager


def purge_expired_logs(
    storage: StorageManager,
    retention_days: int = 60,
    audit_days: int = 180,
    batch_size: int = 1000,
) -> dict[str, Any]:
    """Xóa request_logs quá 60 ngày theo lô (cascade request_attempts) + dọn log_tags & sessions."""
    now = time.time()
    cutoff_logs = now - retention_days * 86400.0
    cutoff_audit = now - audit_days * 86400.0
    deleted_logs = 0

    while True:
        with storage.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM request_logs WHERE id IN ("
                "SELECT id FROM request_logs WHERE timestamp < ? LIMIT ?)",
                (cutoff_logs, batch_size),
            )
            count = cur.rowcount
            deleted_logs += count
            if count < batch_size:
                break

    with storage.transaction() as conn:
        cur_sess = conn.execute("DELETE FROM sessions WHERE last_active_ts < ?", (cutoff_logs,))
        cur_tags_req = conn.execute(
            "DELETE FROM log_tags WHERE target_type = 'request' AND created_at < ? "
            "AND target_id NOT IN (SELECT request_id FROM request_logs)",
            (cutoff_logs,),
        )
        cur_tags_turn = conn.execute(
            "DELETE FROM log_tags WHERE target_type = 'turn' AND created_at < ?",
            (cutoff_logs,),
        )
        cur_audit = conn.execute("DELETE FROM key_reveal_logs WHERE revealed_at < ?", (cutoff_audit,))

    return {
        "purged_at": now,
        "deleted_request_logs": deleted_logs,
        "deleted_sessions": cur_sess.rowcount,
        "deleted_orphan_tags": cur_tags_req.rowcount + cur_tags_turn.rowcount,
        "deleted_old_reveal_logs": cur_audit.rowcount,
    }
