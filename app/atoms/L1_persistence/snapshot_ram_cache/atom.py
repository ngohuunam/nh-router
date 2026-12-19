"""[ATOM] L1_persistence/snapshot_ram_cache — Snapshot DB builder and thread-safe monotonic RAM store
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: sqlite3.Connection | DbPath | None -> Outputs: RoutingSnapshot, bool
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from types import MappingProxyType

from app.atoms.L1_persistence.repo_client_continuity import decode_client_continuity
from app.atoms.L1_persistence.repo_routing_records import get_route_policies
from app.atoms.L1_persistence.snapshot_records import (
    RoutingSnapshot,
    SnapshotAntigravitySettings,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
    _empty_snapshot,
    _freeze_value,
    _parse_json_frozen,
    freeze_template_item,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, resolve_db_path


def rebuild_snapshot_from_db(conn: sqlite3.Connection) -> RoutingSnapshot:
    """Build a deeply immutable RoutingSnapshot from SQLite using positional SELECTs."""
    now = time.time()
    with read_transaction(conn) as tx_conn:
        try:
            meta = tx_conn.execute(
                "SELECT current_version, catalog_revision FROM routing_state_meta WHERE id = 1"
            ).fetchone()
        except sqlite3.OperationalError:
            return _empty_snapshot(now)
        if meta is None:
            return _empty_snapshot(now)
        version, catalog_rev = int(meta[0]), int(meta[1])
        prov_rows = tx_conn.execute(
            "SELECT id, name, prefix, base_url, protocol, auth_mode, billing_mode, status, "
            "balance_api_path, poll_interval_sec, last_balance_vnd, quota_unit, quota_limit, "
            "reset_day, quota_exhausted_until, protocol_capabilities_json, extra_json, "
            "max_requests_per_turn, allow_requests_per_turn, turn_limit_error_patterns_json, turn_limit_scope "
            "FROM providers ORDER BY id"
        ).fetchall()
        providers = {
            r[0]: SnapshotProvider(
                r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], int(r[9]),
                float(r[10]) if r[10] is not None else None,
                r[11], float(r[12]), int(r[13]), float(r[14]),
                _parse_json_frozen(r[15], dict), _parse_json_frozen(r[16], dict),
                int(r[17]) if r[17] is not None else None,
                int(r[18]) if r[18] is not None else None,
                tuple(str(x) for x in _parse_json_frozen(r[19], list)),
                str(r[20] or "turn"),
            )
            for r in prov_rows
        }
        leg_rows = tx_conn.execute(
            "SELECT id, provider_id, name, model_id, enabled, entity_revision, key_generation, "
            "capabilities_json, catalog_capabilities_json, protocol_capabilities_json, "
            "max_context, allow_context_up_to, max_output, allow_output_up_to, "
            "time_windows_json, error_script_preset, error_script_json, pricing_json, "
            "max_requests_per_turn, allow_requests_per_turn, turn_limit_scope, antigravity_config_json "
            "FROM legs ORDER BY id"
        ).fetchall()
        leg_ids_present = {r[0] for r in leg_rows}
        creds_by_leg: dict[str, list[SnapshotCredential]] = {}
        creds_by_id: dict[str, SnapshotCredential] = {}
        cred_rows = tx_conn.execute(
            "SELECT id, leg_id, cred_type, label, secret_ciphertext, masked_value, key_fingerprint, "
            "key_generation, oauth_email, oauth_refresh_ciphertext, oauth_expires_at, status, "
            "cooldown_until, sort_order, max_requests_per_turn, allow_requests_per_turn, turn_limit_scope, oauth_meta_json "
            "FROM leg_credentials ORDER BY leg_id, sort_order, created_at, rowid, id"
        ).fetchall()
        for r in cred_rows:
            if r[1] not in leg_ids_present:
                continue
            cred = SnapshotCredential(
                r[0], r[1], r[2], r[3], r[4], r[5], r[6],
                int(r[7]), r[8], r[9], float(r[10]), r[11], float(r[12]), int(r[13]),
                int(r[14]) if r[14] is not None else None,
                int(r[15]) if r[15] is not None else None,
                str(r[16] or "turn"), oauth_meta=_parse_json_frozen(r[17], dict),
            )
            creds_by_id[cred.cred_id] = cred
            creds_by_leg.setdefault(cred.leg_id, []).append(cred)
        legs = {
            r[0]: SnapshotLeg(
                r[0], r[1], r[2], r[3], bool(r[4]), int(r[5]), int(r[6]),
                _parse_json_frozen(r[7], dict), _parse_json_frozen(r[8], dict),
                _parse_json_frozen(r[9], dict), int(r[10]), int(r[11]), int(r[12]), int(r[13]),
                _parse_json_frozen(r[14], list), r[15], _parse_json_frozen(r[16], dict),
                _parse_json_frozen(r[17], dict), tuple(creds_by_leg.get(r[0], ())),
                int(r[18]) if r[18] is not None else None,
                int(r[19]) if r[19] is not None else None,
                str(r[20] or "turn"), _parse_json_frozen(r[21], dict),
            )
            for r in leg_rows
        }
        tpl_item_map: dict[str, list[Any]] = {}
        for tid, itype, lid, sub_id, cfg_json in tx_conn.execute(
            "SELECT template_id, item_type, leg_id, sub_template_id, config_json "
            "FROM template_items ORDER BY template_id, position"
        ).fetchall():
            tpl_item_map.setdefault(tid, []).append(freeze_template_item(itype, lid, sub_id, cfg_json))
        tpl_leg_map: dict[str, list[str]] = {}
        for tid, lid in tx_conn.execute(
            "SELECT template_id, leg_id FROM template_legs ORDER BY template_id, position"
        ).fetchall():
            tpl_leg_map.setdefault(tid, []).append(lid)
        tpl_rows = tx_conn.execute(
            "SELECT id, name, sort_order, stop_on_turn_limit FROM templates ORDER BY sort_order, id"
        ).fetchall()
        templates_list = []
        for r in tpl_rows:
            tid = r[0]
            if tid in tpl_item_map:
                items_tup = tuple(tpl_item_map[tid])
                lids_tup = tuple(str(it["leg_id"]) for it in items_tup if it.get("type") == "leg" and it.get("leg_id"))
            else:
                lids_tup = tuple(tpl_leg_map.get(tid, ()))
                items_tup = tuple(_freeze_value({"type": "leg", "leg_id": lid}) for lid in lids_tup)
            templates_list.append(SnapshotTemplate(tid, r[1], int(r[2]), lids_tup, bool(r[3]), items_tup))
        assign_by_client: dict[str, dict[str, str | None]] = {}
        assignments: dict[tuple[str, str], str] = {}
        for cid, req_type, tid in tx_conn.execute(
            "SELECT client_id, request_type, template_id FROM client_assignments"
        ).fetchall():
            assign_by_client.setdefault(cid, {})[req_type] = tid
            if tid is not None:
                assignments[(cid, req_type)] = tid
        clients: dict[str, SnapshotClient] = {}
        token_hash_map: dict[str, str] = {}
        cli_rows = tx_conn.execute(
            "SELECT id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, "
            "continuity_revision, continuity_override_json "
            "FROM clients ORDER BY id"
        ).fetchall()
        for r in cli_rows:
            continuity = decode_client_continuity(r[0], r[7], r[8])
            clients[r[0]] = SnapshotClient(
                r[0], r[1], r[2], r[3], r[4], bool(r[5]), bool(r[6]),
                MappingProxyType(dict(assign_by_client.get(r[0], {}))),
                continuity_override=_freeze_value(continuity["override"]),
                continuity_revision=continuity["revision"],
            )
            token_hash_map[r[2]] = r[0]
        try:
            agy_row = tx_conn.execute(
                "SELECT enabled, client_id, unlock_orchestrator, model_prefix, cli_settings_path, "
                "ide_settings_path, preferred_cloudcode_url FROM antigravity_settings WHERE id = 1"
            ).fetchone()
        except sqlite3.OperationalError:
            agy_row = None
        agy_settings = (
            SnapshotAntigravitySettings(
                bool(agy_row[0]), str(agy_row[1] or ""), bool(agy_row[2]), str(agy_row[3] or ""),
                str(agy_row[4] or ""), str(agy_row[5] or ""),
                str(agy_row[6] or "https://daily-cloudcode-pa.googleapis.com"),
            )
            if agy_row is not None else SnapshotAntigravitySettings()
        )
        return RoutingSnapshot(
            version=version,
            catalog_rev=catalog_rev,
            built_at=now,
            providers_by_id=MappingProxyType(providers),
            legs_by_id=MappingProxyType(legs),
            credentials_by_id=MappingProxyType(creds_by_id),
            templates=tuple(templates_list),
            templates_by_id=MappingProxyType({t.id: t for t in templates_list}),
            template_legs=MappingProxyType({t.id: t.leg_ids for t in templates_list}),
            clients_by_id=MappingProxyType(clients),
            token_hash_map=MappingProxyType(token_hash_map),
            assignments=MappingProxyType(assignments),
            template_items=MappingProxyType({t.id: t.items for t in templates_list}),
            antigravity_settings=agy_settings, route_policies=get_route_policies(tx_conn),
        )


class SnapshotStore:
    """Thread-safe container holding the active immutable RoutingSnapshot."""

    def __init__(self, lock: threading.RLock | None = None) -> None:
        self._publish_lock = lock or threading.RLock()
        self._current = _empty_snapshot()
        self._has_published = False

    @property
    def snapshot_publish_lock(self) -> threading.RLock:
        return self._publish_lock

    def get_current_snapshot(self) -> RoutingSnapshot:
        return self._current

    def publish_snapshot(self, snapshot: RoutingSnapshot, *, force: bool = False) -> bool:
        with self._publish_lock:
            stale = (snapshot.version, snapshot.catalog_rev) <= (self._current.version, self._current.catalog_rev)
            if not force and self._has_published and stale:
                return False
            self._current = snapshot
            self._has_published = True
            return True

    def refresh_snapshot_from_db(self, db_path: DbPath | None = None, *, force: bool = False) -> RoutingSnapshot:
        with self._publish_lock:
            target = resolve_db_path(db_path)
            if isinstance(target, Path) and not target.exists():
                self.publish_snapshot(_empty_snapshot(), force=force)
                return self._current
            with read_transaction(target) as conn:
                snap = rebuild_snapshot_from_db(conn)
            self.publish_snapshot(snap, force=force)
            return self._current

    def reset(self) -> None:
        with self._publish_lock:
            self._current = _empty_snapshot()
            self._has_published = False


_DEFAULT_STORE = SnapshotStore()
snapshot_publish_lock: threading.RLock = _DEFAULT_STORE.snapshot_publish_lock


def get_default_store() -> SnapshotStore:
    return _DEFAULT_STORE


def get_current_snapshot() -> RoutingSnapshot:
    return _DEFAULT_STORE.get_current_snapshot()


def publish_snapshot(snapshot: RoutingSnapshot, *, force: bool = False) -> bool:
    return _DEFAULT_STORE.publish_snapshot(snapshot, force=force)


def refresh_snapshot_from_db(db_path: DbPath | None = None, *, force: bool = False) -> RoutingSnapshot:
    return _DEFAULT_STORE.refresh_snapshot_from_db(db_path, force=force)


def reset_snapshot_store() -> None:
    _DEFAULT_STORE.reset()
