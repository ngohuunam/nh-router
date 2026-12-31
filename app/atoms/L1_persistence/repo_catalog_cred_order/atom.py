"""[ATOM] L1_persistence/repo_catalog_cred_order — Cấp sort_order kế tiếp và ghi thứ tự gọi key nguyên tử
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, leg_id, Sequence[str] -> Outputs: int, list[dict]
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any

from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L1_persistence.repo_catalog_providers import _ts
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, bump_catalog_revision


def next_credential_sort_order(conn: sqlite3.Connection, leg_id: str) -> int:
    """Key mới luôn nối cuối thứ tự hiện có, không chiếm chỗ của key đã sắp xếp."""
    row = conn.execute(
        "SELECT COALESCE(MAX(sort_order) + 1, 0) FROM leg_credentials WHERE leg_id = ?", (leg_id,),
    ).fetchone()
    return int(row[0])


def reorder_leg_credentials(
    conn: sqlite3.Connection, leg_id: str, cred_ids: Sequence[str], *, now: float | None = None,
) -> list[dict[str, Any]]:
    """Ghi hoán vị đầy đủ của mọi key trong leg; từ chối trước khi ghi nếu danh sách sai."""
    get_leg(conn, leg_id, include_credentials=False)
    if isinstance(cred_ids, (str, bytes)) or not isinstance(cred_ids, Sequence):
        raise CatalogValidationError("cred_ids must be an array of credential ids")
    ids = list(cred_ids)
    current = [
        str(r[0]) for r in conn.execute(
            "SELECT id FROM leg_credentials WHERE leg_id = ? "
            "ORDER BY sort_order ASC, created_at ASC, rowid ASC, id ASC", (leg_id,),
        ).fetchall()
    ]
    if not ids or len(ids) != len(current) or any(not isinstance(item, str) for item in ids):
        raise CatalogValidationError("cred_ids must include every credential of the leg exactly once")
    if set(ids) != set(current) or len(set(ids)) != len(ids):
        raise CatalogValidationError("cred_ids must be an exact permutation of this leg's credentials")
    ts = _ts(now)
    conn.executemany(
        "UPDATE leg_credentials SET sort_order = ? WHERE id = ? AND leg_id = ?",
        [(position, cred_id, leg_id) for position, cred_id in enumerate(ids)],
    )
    conn.execute(
        "UPDATE legs SET entity_revision = entity_revision + 1, updated_at = ? WHERE id = ?", (ts, leg_id),
    )
    bump_catalog_revision(conn, ts)
    return get_leg(conn, leg_id)["credentials"]
