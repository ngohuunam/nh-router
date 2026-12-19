"""[ATOM] L1_persistence/repo_routing_drafts — Routing drafts CRUD and atomic snapshot commit
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, draft/snapshot payloads -> Outputs: RoutingDraftRecord, RoutingVersionRecord
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.repo_routing_records import (
    _DRAFT_COLS,
    _VER_COLS,
    DRAFT_STATUSES,
    RoutingConflictError,
    RoutingDraftRecord,
    RoutingNotFoundError,
    RoutingRepoError,
    RoutingVersionRecord,
    _to_draft,
    _ts,
)
from app.atoms.L1_persistence.repo_routing_snapshot import (
    _apply_client_mutations,
    _apply_leg_overrides,
    _replace_templates_and_assignments,
    get_route_policy_client_identities,
    get_routing_state_meta,
    get_version,
    replace_route_policies,
)
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, validate_entity_id


def _req_open_draft(conn: sqlite3.Connection, draft_id: str) -> RoutingDraftRecord:
    d = get_draft(conn, draft_id)
    if d.status != "open":
        raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
    return d


def create_draft(
    conn: sqlite3.Connection,
    *,
    base_version: int,
    owner_principal: str,
    state: dict[str, Any],
    draft_id: str | None = None,
    created_by: str | None = None,
    ops: list[dict[str, Any]] | None = None,
    now: float | None = None,
) -> RoutingDraftRecord:
    ts = _ts(now)
    try:
        did = validate_entity_id(draft_id, "draft_id") or f"draft-{secrets.token_hex(6)}"
    except CatalogValidationError as exc:
        raise RoutingRepoError(str(exc)) from exc
    try:
        conn.execute(
            f"INSERT INTO routing_drafts ({_DRAFT_COLS}) VALUES (?,?,1,?,?,?,'open',?,?,?)",
            (
                did,
                int(base_version),
                owner_principal,
                json.dumps(state),
                json.dumps(ops or []),
                created_by or owner_principal,
                ts,
                ts,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise RoutingConflictError(f"Draft conflict: {exc}") from exc
    return get_draft(conn, did)


def get_draft(conn: sqlite3.Connection, draft_id: str) -> RoutingDraftRecord:
    r = conn.execute(f"SELECT {_DRAFT_COLS} FROM routing_drafts WHERE draft_id = ?", (draft_id,)).fetchone()
    if r is None:
        raise RoutingNotFoundError(f"Draft not found: {draft_id}")
    return _to_draft(r)


def list_drafts(
    conn: sqlite3.Connection,
    *,
    status: str | None = "open",
    owner_principal: str | None = None,
) -> tuple[RoutingDraftRecord, ...]:
    clauses: list[str] = []
    args: list[Any] = []
    if status is not None:
        if status not in DRAFT_STATUSES:
            raise RoutingRepoError(f"Invalid draft status: {status!r}")
        clauses.append("status = ?")
        args.append(status)
    if owner_principal is not None:
        clauses.append("owner_principal = ?")
        args.append(owner_principal)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT {_DRAFT_COLS} FROM routing_drafts{where} ORDER BY updated_at DESC, draft_id ASC",
        args,
    ).fetchall()
    return tuple(_to_draft(r) for r in rows)


def update_draft(
    conn: sqlite3.Connection,
    draft_id: str,
    *,
    state: dict[str, Any],
    ops: list[dict[str, Any]] | None = None,
    expected_revision: int | None = None,
    now: float | None = None,
) -> RoutingDraftRecord:
    cur, ts = _req_open_draft(conn, draft_id), _ts(now)
    if expected_revision is not None and cur.draft_revision != int(expected_revision):
        raise RoutingConflictError(f"Draft revision mismatch: expected {expected_revision}, got {cur.draft_revision}")
    new_ops = cur.ops if ops is None else ops
    res = conn.execute(
        "UPDATE routing_drafts SET draft_revision = draft_revision + 1, state_json = ?, ops_json = ?, updated_at = ? "
        "WHERE draft_id = ? AND status = 'open' AND draft_revision = ?",
        (json.dumps(state), json.dumps(new_ops), ts, draft_id, cur.draft_revision),
    )
    if res.rowcount != 1:
        raise RoutingConflictError(f"Concurrent draft modification on {draft_id}")
    return get_draft(conn, draft_id)


def discard_draft(conn: sqlite3.Connection, draft_id: str, *, now: float | None = None) -> RoutingDraftRecord:
    _req_open_draft(conn, draft_id)
    conn.execute("UPDATE routing_drafts SET status = 'discarded', updated_at = ? WHERE draft_id = ?", (_ts(now), draft_id))
    return get_draft(conn, draft_id)


def invalidate_stale_open_drafts(
    conn: sqlite3.Connection,
    *,
    active_version: int,
    exclude_draft_id: str | None = None,
    now: float | None = None,
) -> int:
    sql = "UPDATE routing_drafts SET status = 'invalidated', updated_at = ? WHERE status = 'open' AND base_version < ?"
    args: list[Any] = [_ts(now), int(active_version)]
    if exclude_draft_id is not None:
        sql += " AND draft_id != ?"
        args.append(exclude_draft_id)
    return int(conn.execute(sql, args).rowcount or 0)


def filter_stale_route_policies(snapshot: Mapping[str, Any], current_identities: Mapping[str, str]) -> Any:
    """Keep only policies tied to the current incarnation of each client ID."""
    policies = snapshot.get("client_route_policies", {})
    if not isinstance(policies, Mapping):
        return policies  # Let the caller's validator report malformed input.
    recorded = snapshot.get("client_route_policy_identities")
    if not isinstance(recorded, Mapping):
        return {}
    return {
        cid: slots for cid, slots in policies.items()
        if cid in current_identities and recorded.get(cid) == current_identities[cid]
    }


def apply_routing_snapshot(
    conn: sqlite3.Connection,
    *,
    snapshot: dict[str, Any],
    new_version: int,
    diff_summary: str,
    diff_lines: list[str] | tuple[str, ...] = (),
    committed_by: str,
    draft_id: str | None = None,
    bump_catalog_revision: bool = True,
    check_entity_revisions: bool = True,
    ignore_missing_leg_overrides: bool = False,
    now: float | None = None,
) -> RoutingVersionRecord:
    meta, ts = get_routing_state_meta(conn), _ts(now)
    if int(new_version) <= meta.current_version:
        raise RoutingConflictError(f"new_version {new_version} must exceed current_version {meta.current_version}")
    if draft_id is not None:
        _req_open_draft(conn, draft_id)
        conn.execute("UPDATE routing_drafts SET status = 'committed', updated_at = ? WHERE draft_id = ?", (ts, draft_id))
    live_cids = _apply_client_mutations(conn, snapshot, ts)
    _replace_templates_and_assignments(conn, snapshot, live_cids, ts)
    _apply_leg_overrides(
        conn,
        snapshot.get("leg_overrides") or {},
        check_rev=check_entity_revisions,
        ignore_missing=ignore_missing_leg_overrides,
        ts=ts,
    )
    raw_policies = snapshot.get("client_route_policies", {})
    identities = get_route_policy_client_identities(conn) if raw_policies else {}
    if "client_route_policy_identities" in snapshot:
        raw_policies = filter_stale_route_policies(snapshot, identities)
    policies = replace_route_policies(conn, raw_policies, live_cids & identities.keys())
    ver_snap: dict[str, Any] = {
        "templates": snapshot.get("templates") or [],
        "leg_overrides": snapshot.get("leg_overrides") or {},
        "client_assignments": {c: s for c, s in (snapshot.get("client_assignments") or {}).items() if c in live_cids},
        "client_route_policies": policies,
    }
    if policies:
        ver_snap["client_route_policy_identities"] = {cid: identities[cid] for cid in policies}
    for k in ("leg_states", "prev_leg_states"):
        if k in snapshot:
            ver_snap[k] = snapshot[k]
    conn.execute(
        f"INSERT INTO routing_versions ({_VER_COLS}) VALUES (?, ?, ?, ?, ?, ?)",
        (int(new_version), json.dumps(ver_snap), diff_summary, json.dumps(list(diff_lines)), committed_by, ts),
    )
    cat_inc = 1 if bump_catalog_revision else 0
    conn.execute(
        "UPDATE routing_state_meta SET current_version = ?, catalog_revision = catalog_revision + ?, "
        "updated_at = ?, updated_by = ?, summary = ? WHERE id = 1",
        (int(new_version), cat_inc, ts, committed_by, diff_summary),
    )
    invalidate_stale_open_drafts(conn, active_version=int(new_version), exclude_draft_id=draft_id, now=ts)
    return get_version(conn, int(new_version))
