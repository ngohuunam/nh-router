"""[ATOM] db/db_atoms/snapshot_store — In-Memory Immutable RoutingSnapshot & giao thức Transaction-to-Snapshot.
CLI: internal (via reload-snapshot / startup) | Tool: none | Spec: BACKEND-PLAN.md §3 (BI-02)
Tx: owner | Inputs: (StorageManager) -> Outputs: RoutingSnapshot"""
from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.db.storage import StorageManager


@dataclass(frozen=True)
class RoutingSnapshot:
    """Bản chụp bất biến trong RAM (KHÔNG chứa raw client token hay secret)."""

    version: int
    catalog_revision: int
    providers: dict[str, dict[str, Any]]
    legs: dict[str, dict[str, Any]]
    templates: list[dict[str, Any]]
    templates_by_id: dict[str, dict[str, Any]]
    clients_by_id: dict[str, dict[str, Any]]
    token_hash_to_client_id: dict[str, str]
    client_assignments: dict[str, dict[str, str | None]]


def build_snapshot_from_conn(conn: sqlite3.Connection) -> RoutingSnapshot:
    """Đọc toàn bộ cấu hình định tuyến hiện hành từ SQLite (không giải mã secret)."""
    meta = conn.execute(
        "SELECT current_version, catalog_revision FROM routing_state_meta WHERE id = 1"
    ).fetchone()
    version = int(meta["current_version"]) if meta else 1
    catalog_rev = int(meta["catalog_revision"]) if meta else 1

    providers = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM providers").fetchall()}
    legs: dict[str, dict[str, Any]] = {}
    for r in conn.execute("SELECT * FROM legs").fetchall():
        item = dict(r)
        item["capabilities"] = json.loads(item["capabilities_json"])
        item["catalog_capabilities"] = json.loads(item["catalog_capabilities_json"])
        item["time_windows"] = json.loads(item["time_windows_json"])
        item["error_script"] = json.loads(item["error_script_json"])
        item["pricing"] = json.loads(item["pricing_json"])
        legs[item["id"]] = item

    templates: list[dict[str, Any]] = []
    templates_by_id: dict[str, dict[str, Any]] = {}
    for t in conn.execute("SELECT * FROM templates ORDER BY sort_order ASC, created_at DESC").fetchall():
        leg_rows = conn.execute(
            "SELECT leg_id FROM template_legs WHERE template_id = ? ORDER BY position ASC",
            (t["id"],),
        ).fetchall()
        tpl = {"id": t["id"], "name": t["name"], "sort_order": t["sort_order"],
               "leg_ids": [lr["leg_id"] for lr in leg_rows]}
        templates.append(tpl)
        templates_by_id[tpl["id"]] = tpl

    clients_by_id: dict[str, dict[str, Any]] = {}
    token_hash_map: dict[str, str] = {}
    for c in conn.execute(
        "SELECT id, name, token_hash, token_masked, enabled, is_internal FROM clients"
    ).fetchall():
        c_dict = {"id": c["id"], "name": c["name"], "token_masked": c["token_masked"],
                  "enabled": bool(c["enabled"]), "is_internal": bool(c["is_internal"])}
        clients_by_id[c["id"]] = c_dict
        token_hash_map[c["token_hash"]] = c["id"]

    assignments: dict[str, dict[str, str | None]] = {cid: {} for cid in clients_by_id}
    for a in conn.execute("SELECT client_id, request_type, template_id FROM client_assignments").fetchall():
        assignments.setdefault(a["client_id"], {})[a["request_type"]] = a["template_id"]

    return RoutingSnapshot(
        version=version, catalog_revision=catalog_rev, providers=providers, legs=legs,
        templates=templates, templates_by_id=templates_by_id, clients_by_id=clients_by_id,
        token_hash_to_client_id=token_hash_map, client_assignments=assignments,
    )


class SnapshotStore:
    """Quản lý atomic swap RoutingSnapshot theo thứ tự đơn điệu."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._current: RoutingSnapshot | None = None

    def get(self) -> RoutingSnapshot | None:
        return self._current

    def publish_if_newer(self, snapshot: RoutingSnapshot) -> bool:
        with self._lock:
            if self._current is not None:
                if (snapshot.version, snapshot.catalog_revision) <= (
                    self._current.version, self._current.catalog_revision
                ):
                    return False
            self._current = snapshot
            return True

    def rebuild_from_storage(self, storage: StorageManager) -> RoutingSnapshot:
        with storage.read_conn() as conn:
            snap = build_snapshot_from_conn(conn)
        with self._lock:
            self._current = snap
        return snap
