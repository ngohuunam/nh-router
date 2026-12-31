"""[ATOM] L1_persistence/repo_routing_snapshot — Live routing queries, versions, and snapshot mutation helpers
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, snapshot dict -> Outputs: RoutingStateMeta, LiveRoutingState, RoutingVersionRecord
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.atoms.L1_persistence.repo_routing_records import (
    _VER_COLS, REQUEST_TYPES, ClientRoutePolicies, LiveRoutingState, RoutingConflictError, RoutingNotFoundError,
    RoutingRepoError, RoutingStateMeta, RoutingVersionRecord, TemplateRecord, _jloads,
    _to_version, get_route_policies, get_route_policy_client_identities, normalize_route_policies, opt_bool, opt_int, req_str,
)
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.repo_template_chains import hydrate_template_items, replace_template_chains
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair, normalize_turn_limit_scope


def get_routing_state_meta(conn: sqlite3.Connection) -> RoutingStateMeta:
    r = conn.execute(
        "SELECT current_version, catalog_revision, updated_at, updated_by, summary FROM routing_state_meta WHERE id = 1"
    ).fetchone()
    if r is None:
        raise RoutingNotFoundError("routing_state_meta row id=1 missing")
    return RoutingStateMeta(int(r[0]), int(r[1]), float(r[2]), r[3], r[4])


def list_templates(conn: sqlite3.Connection) -> tuple[TemplateRecord, ...]:
    items_map, tlegs = hydrate_template_items(conn)
    q = "SELECT id, name, sort_order, stop_on_turn_limit, created_at, updated_at FROM templates ORDER BY sort_order ASC, id ASC"
    return tuple(
        TemplateRecord(
            r[0], r[1], int(r[2]), tlegs.get(r[0], ()), float(r[4]), float(r[5]), bool(r[3]), items_map.get(r[0], ()),
        )
        for r in conn.execute(q).fetchall()
    )
def get_live_routing_state(conn: sqlite3.Connection) -> LiveRoutingState:
    meta, tpls = get_routing_state_meta(conn), list_templates(conn)
    crows = conn.execute("SELECT id, name, enabled, is_internal, unused_capabilities_json FROM clients "
                         "ORDER BY is_internal DESC, name ASC, id ASC").fetchall()
    clients = tuple({"id": r[0], "name": r[1], "enabled": bool(r[2]), "is_internal": bool(r[3]),
                     "unused_capabilities": json.loads(r[4] or "[]")} for r in crows)
    assigns: dict[str, dict[str, str | None]] = {c["id"]: {rt: None for rt in REQUEST_TYPES} for c in clients}
    for cid, rt, tid in conn.execute("SELECT client_id, request_type, template_id FROM client_assignments").fetchall():
        if cid in assigns and rt in assigns[cid]:
            assigns[cid][rt] = tid
    return LiveRoutingState(meta, tpls, clients, assigns, get_route_policies(conn))


def replace_route_policies(
    conn: sqlite3.Connection, value: Any, live_cids: set[str] | None = None,
) -> ClientRoutePolicies:
    policies = normalize_route_policies(value, live_cids)
    conn.execute("UPDATE routing_state_meta SET route_policies_json = ? WHERE id = 1", (json.dumps(policies),))
    return policies


def build_initial_draft_state(conn: sqlite3.Connection) -> tuple[int, dict[str, Any]]:
    live = get_live_routing_state(conn)
    state = live.to_draft_state()
    state["client_route_policy_identities"] = get_route_policy_client_identities(conn)
    return live.meta.current_version, state


def get_version(conn: sqlite3.Connection, version: int) -> RoutingVersionRecord:
    r = conn.execute(f"SELECT {_VER_COLS} FROM routing_versions WHERE version = ?", (int(version),)).fetchone()
    if r is None:
        raise RoutingNotFoundError(f"Routing version not found: {version}")
    return _to_version(r)


def get_previous_version(conn: sqlite3.Connection, current_version: int) -> RoutingVersionRecord:
    r = conn.execute(
        f"SELECT {_VER_COLS} FROM routing_versions WHERE version < ? ORDER BY version DESC LIMIT 1",
        (int(current_version),),
    ).fetchone()
    if r is None:
        raise RoutingNotFoundError(f"No previous routing version before {current_version}")
    return _to_version(r)


def list_recent_versions(conn: sqlite3.Connection, *, limit: int = 10) -> tuple[RoutingVersionRecord, ...]:
    rows = conn.execute(f"SELECT {_VER_COLS} FROM routing_versions ORDER BY version DESC LIMIT ?", (max(1, int(limit)),)).fetchall()
    return tuple(_to_version(r) for r in rows)


def list_versions_after(conn: sqlite3.Connection, after_version: int,
                        up_to_version: int | None = None) -> tuple[RoutingVersionRecord, ...]:
    sql = f"SELECT {_VER_COLS} FROM routing_versions WHERE version > ?"
    args: list[Any] = [int(after_version)]
    if up_to_version is not None:
        sql += " AND version <= ?"
        args.append(int(up_to_version))
    rows = conn.execute(f"{sql} ORDER BY version DESC", args).fetchall()
    return tuple(_to_version(r) for r in rows)

def _apply_client_mutations(conn: sqlite3.Connection, snapshot: dict[str, Any], ts: float) -> set[str]:
    for cid in snapshot.get("deleted_client_ids") or ():
        row = conn.execute("SELECT enabled, is_internal FROM clients WHERE id = ?", (cid,)).fetchone()
        if row is None:
            continue
        if row[0] or row[1]:
            raise RoutingConflictError(f"Cannot delete active or internal client {cid}")
        conn.execute("DELETE FROM clients WHERE id = ?", (cid,))
    for cid, new_name in (snapshot.get("client_renames") or {}).items():
        clean = req_str(new_name, "name")
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in clean):
            raise RoutingRepoError("Client name contains invalid control characters")
        row = conn.execute("SELECT is_internal FROM clients WHERE id = ?", (cid,)).fetchone()
        if row is None:
            raise RoutingNotFoundError(f"Client not found for rename: {cid}")
        if row[0]:
            raise RoutingConflictError(f"Cannot rename internal client {cid}")
        try:
            conn.execute("UPDATE clients SET name = ?, updated_at = ? WHERE id = ?", (clean, ts, cid))
        except sqlite3.IntegrityError as exc:
            raise RoutingConflictError(f"Client rename conflict: {exc}") from exc
    return {r[0] for r in conn.execute("SELECT id FROM clients").fetchall()}


def _replace_templates_and_assignments(
    conn: sqlite3.Connection,
    snapshot: dict[str, Any],
    live_cids: set[str],
    ts: float,
) -> None:
    conn.execute("DELETE FROM client_assignments")
    replace_template_chains(conn, snapshot.get("templates") or (), ts, opt_bool_fn=opt_bool)
    for cid, slots in (snapshot.get("client_assignments") or {}).items():
        if cid not in live_cids or not isinstance(slots, dict):
            continue
        for rt, tid in slots.items():
            if rt in REQUEST_TYPES and tid:
                try:
                    conn.execute(
                        "INSERT INTO client_assignments (client_id, request_type, template_id) VALUES (?, ?, ?)",
                        (cid, rt, str(tid)),
                    )
                except sqlite3.IntegrityError as exc:
                    raise RoutingConflictError(f"Client assignment conflict: {exc}") from exc
        row = conn.execute("SELECT unused_capabilities_json FROM clients WHERE id = ?", (cid,)).fetchone()
        waived = _jloads(row[0], []) if row else []
        kept = [rt for rt in (waived or []) if not (rt in REQUEST_TYPES and slots.get(rt))]
        if row and kept != (waived or []):
            conn.execute("UPDATE clients SET unused_capabilities_json = ? WHERE id = ?", (json.dumps(kept), cid))


def _apply_leg_overrides(
    conn: sqlite3.Connection,
    overrides: dict[str, Any],
    *,
    check_rev: bool,
    ignore_missing: bool,
    ts: float,
) -> None:
    for lid, ov in overrides.items():
        fields = ov.get("fields", ov) if isinstance(ov, dict) else {}
        if not isinstance(fields, dict) or not fields:
            continue
        row = conn.execute(
            "SELECT entity_revision, capabilities_json, max_requests_per_turn, allow_requests_per_turn, "
            "max_context, max_output FROM legs WHERE id = ?",
            (lid,),
        ).fetchone()
        if row is None:
            if ignore_missing:
                continue
            raise RoutingNotFoundError(f"Leg not found for override: {lid}")
        if check_rev and isinstance(ov, dict) and ov.get("base_entity_revision") is not None:
            if int(row[0]) != int(ov["base_entity_revision"]):
                raise RoutingConflictError(
                    f"Stale entity_revision for leg {lid}: expected {ov['base_entity_revision']}, live {row[0]}"
                )
        sets: list[str] = ["model_id = ?"] if "model_id" in fields else []
        args: list[Any] = [req_str(fields["model_id"], "model_id")] if "model_id" in fields else []
        if "enabled" in fields:
            sets.append("enabled = ?")
            args.append(1 if opt_bool(fields["enabled"], "enabled") else 0)
        if "capabilities" in fields and isinstance(fields["capabilities"], dict):
            cur_caps = _jloads(row[1], {}) or {}
            merged = dict(cur_caps)
            for ck, cv in fields["capabilities"].items():
                merged[ck] = {**cur_caps[ck], **cv} if isinstance(cv, dict) and isinstance(cur_caps.get(ck), dict) else cv
            sets.append("capabilities_json = ?")
            args.append(json.dumps(merged))
        for col, cap_idx in (("allow_context_up_to", 4), ("allow_output_up_to", 5)):
            if col in fields:
                iv = opt_int(fields[col], col)
                if iv is None or iv < 1 or iv > int(row[cap_idx]):
                    raise RoutingRepoError(f"{col} must be in 1..{row[cap_idx]}")
                sets.append(f"{col} = ?")
                args.append(iv)
        if "max_requests_per_turn" in fields or "allow_requests_per_turn" in fields:
            try:
                mt, at = normalize_turn_limit_pair(
                    fields.get("max_requests_per_turn"), fields.get("allow_requests_per_turn"),
                    has_max="max_requests_per_turn" in fields, has_allow="allow_requests_per_turn" in fields,
                    cur_max=row[2], cur_allow=row[3],
                )
            except CatalogValidationError as exc:
                raise RoutingRepoError(str(exc)) from exc
            sets.extend(["max_requests_per_turn = ?", "allow_requests_per_turn = ?"])
            args.extend([mt, at])
        if "time_windows" in fields:
            sets.append("time_windows_json = ?")
            args.append(json.dumps(fields["time_windows"]))
        if "error_script_preset" in fields:
            preset = req_str(fields["error_script_preset"], "error_script_preset")
            if preset not in ("standard", "persistent", "fail_fast", "custom"):
                raise RoutingRepoError(f"Invalid error_script_preset: {preset!r}")
            sets.append("error_script_preset = ?")
            args.append(preset)
        if "error_script" in fields:
            sets.append("error_script_json = ?")
            args.append(json.dumps(fields["error_script"]))
        if "turn_limit_scope" in fields:
            try:
                tls = normalize_turn_limit_scope(fields["turn_limit_scope"], default=None)
            except CatalogValidationError as exc:
                raise RoutingRepoError(str(exc)) from exc
            sets.append("turn_limit_scope = ?")
            args.append(tls)
        if sets:
            sets.extend(["entity_revision = entity_revision + 1", "updated_at = ?"])
            args.extend([ts, lid])
            conn.execute(f"UPDATE legs SET {', '.join(sets)} WHERE id = ?", args)


def backfill_v1_leg_states(conn: sqlite3.Connection, prev_states_seq: list[dict[str, Any]]) -> None:
    if not prev_states_seq:
        return
    r = conn.execute("SELECT snapshot_json FROM routing_versions WHERE version = 1").fetchone()
    if r is None:
        return
    v1_snap = _jloads(r[0], {})
    v1_ls = v1_snap.setdefault("leg_states", {})
    changed = False
    for prev_map in prev_states_seq:
        if not isinstance(prev_map, dict):
            continue
        for lid, attrs in prev_map.items():
            slid = str(lid)
            if slid not in v1_ls:
                v1_ls[slid] = attrs
                changed = True
    if changed:
        conn.execute("UPDATE routing_versions SET snapshot_json = ? WHERE version = 1", (json.dumps(v1_snap),))
