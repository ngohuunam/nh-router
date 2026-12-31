"""[ATOM] L2_domain/draft_ops_read — Draft helpers, control-plane read tools, and draft creation
Layer: L2_domain
CLI: nhctl state|catalog|leg|draft create | Tool: get_route_state, list_catalog, get_leg_stats, create_draft
Tx: owner | Inputs: DbPath | Connection, InvocationContext -> Outputs: dict
"""
from __future__ import annotations

import copy
import re
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.principal_auth import (
    InvocationContext, Permission, require_draft_access, require_permission, require_tool_permission,
)
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogNotFoundError, get_leg as _repo_get_leg, list_catalog as _repo_list_catalog,
)
from app.atoms.L1_persistence.repo_logs_metrics import get_leg_stats as _repo_get_leg_stats
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError, RoutingDraftRecord, RoutingNotFoundError, RoutingRepoError,
    build_initial_draft_state, create_draft as _repo_create_draft, get_draft, get_live_routing_state, update_draft,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, transaction

DraftOpsError = RoutingRepoError
_UNSET = object()
_WIN_RE = re.compile(r"^(\d+)([smhd]?)$")
_WIN_MULT = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
_LEG_PUBLIC_KEYS = (
    "id", "provider_id", "name", "model_id", "enabled", "entity_revision",
    "capabilities", "catalog_capabilities", "max_context", "allow_context_up_to",
    "max_output", "allow_output_up_to", "max_requests_per_turn", "allow_requests_per_turn",
    "turn_limit_scope", "time_windows", "error_script_preset", "error_script",
)


def validate_draft_client_mutations(
    clients_by_id: Mapping[str, Mapping[str, Any]], deleted_ids: Sequence[Any], renames: Any,
) -> list[str]:
    errs: list[str] = []
    dels: set[str] = set()
    for raw_cid in deleted_ids:
        cid = str(raw_cid)
        dels.add(cid)
        if (cli := clients_by_id.get(cid)) is None:
            errs.append(f"Client staged xóa không tồn tại: {cid}")
        elif cli.get("is_internal") or cli.get("enabled"):
            errs.append(f"Không thể xóa client đang bật hoặc nội bộ: {cid}")
    if isinstance(renames, Mapping):
        final_names = {cid: str(c.get("name") or "") for cid, c in clients_by_id.items() if cid not in dels}
        for raw_cid, raw_nm in renames.items():
            cid = str(raw_cid)
            if (cli := clients_by_id.get(cid)) is None or cid in dels:
                errs.append(f"Client staged đổi tên không tồn tại: {cid}")
            elif cli.get("is_internal"):
                errs.append(f"Không thể đổi tên client nội bộ: {cid}")
            elif not (clean := str(raw_nm or "").strip()) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in clean):
                errs.append(f"Tên client mới không hợp lệ cho {cid}")
            else:
                final_names[cid] = clean
        seen_nm: set[str] = set()
        for nm in final_names.values():
            if nm in seen_nm:
                errs.append(f"Tên client bị trùng sau khi áp dụng nháp: {nm}")
            seen_nm.add(nm)
    return errs


def _parse_bool(v: Any) -> bool:
    if isinstance(v, bool) or (isinstance(v, int) and v in (0, 1)):
        return bool(v)
    if isinstance(v, str) and (s := v.strip().lower()) in {"true", "1", "yes", "on", "false", "0", "no", "off"}:
        return s in {"true", "1", "yes", "on"}
    raise RoutingRepoError(f"Invalid boolean value: {v!r}")


def _parse_int(v: Any, name: str) -> int:
    if isinstance(v, bool):
        raise RoutingRepoError(f"{name} must be int")
    try:
        return int(v) if isinstance(v, int) else int(str(v).strip())
    except (TypeError, ValueError) as exc:
        raise RoutingRepoError(f"{name} must be int: {v!r}") from exc


def _parse_window(raw: Any) -> int:
    if isinstance(raw, (bool, float)):
        raise RoutingRepoError("Invalid window")
    if isinstance(raw, int):
        n = raw
    elif isinstance(raw, str) and (m := _WIN_RE.match(raw.strip().lower())):
        n = int(m.group(1)) * _WIN_MULT[m.group(2)]
    else:
        n = 0
    if n <= 0:
        raise RoutingRepoError(f"Invalid window: {raw!r}")
    return n


def _find_tpl(tpls: list[dict[str, Any]], ref: Any) -> tuple[int, dict[str, Any]]:
    if not (key := str(ref or "").strip()):
        raise RoutingRepoError("template_id is required")
    for field in ("id", "name"):
        for idx, t in enumerate(tpls):
            if t[field] == key:
                return idx, t
    raise RoutingNotFoundError(f"Template not found: {key}")


def _next_tpl_id(tpls: Sequence[Mapping[str, Any]], name: str) -> str:
    used = {str(t["id"]) for t in tpls}
    base = f"tpl-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'route'}"
    cand, i = base, 2
    while cand in used:
        cand, i = f"{base}-{i}", i + 1
    return cand


def _resolve_client(
    clients: Sequence[Mapping[str, Any]], ref: Any, renames: Mapping[str, str] | tuple[Any, ...] = (),
) -> dict[str, Any]:
    if not (key := str(ref or "").strip()):
        raise RoutingRepoError("client_id is required")
    ren = renames if isinstance(renames, Mapping) else {}
    for c in clients:
        if c["id"] == key:
            return dict(c)
    for c in clients:
        if ren.get(c["id"], c["name"]) == key:
            return dict(c)
    raise RoutingNotFoundError(f"Client not found: {key}")


def _load_draft(
    conn: sqlite3.Connection, ctx: InvocationContext, draft_id: str, tool: str,
) -> tuple[RoutingDraftRecord, dict[str, Any]]:
    require_tool_permission(ctx, tool)
    d = get_draft(conn, draft_id)
    require_draft_access(ctx, d.owner_principal, mutate=True)
    if d.status != "open":
        raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
    return d, copy.deepcopy(d.state)


def _save_op(
    conn: sqlite3.Connection, d: RoutingDraftRecord, st: dict[str, Any], tool: str, args: dict[str, Any], now: float | None,
) -> RoutingDraftRecord:
    return update_draft(
        conn, d.draft_id, state=st, ops=[*d.ops, {"tool": tool, "args": args}], expected_revision=d.draft_revision, now=now,
    )


def _reidx(tpls: list[dict[str, Any]]) -> None:
    for idx, t in enumerate(tpls):
        t["sort_order"] = idx


def _load_leg_ov(
    tx: sqlite3.Connection, st: dict[str, Any], lid: str, exp_rev: int | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        lg = _repo_get_leg(tx, lid, include_credentials=False)
    except CatalogNotFoundError as exc:
        raise RoutingNotFoundError(str(exc)) from exc
    if exp_rev is not None and _parse_int(exp_rev, "expected_revision") != int(lg["entity_revision"]):
        raise RoutingConflictError(f"entity_revision mismatch for {lid}")
    ov = st.setdefault("leg_overrides", {}).setdefault(lid, {"base_entity_revision": int(lg["entity_revision"]), "fields": {}})
    return lg, ov


def get_route_state(
    conn: DbPath | sqlite3.Connection, template_id: str | None = None,
    *, template: str | None = None, ctx: InvocationContext | None = None,
) -> dict[str, Any]:
    if ctx is not None:
        require_permission(ctx, Permission.STATE_READ)
    with read_transaction(conn) as tx:
        live, cat = get_live_routing_state(tx), _repo_list_catalog(tx)
    assigned_to: dict[str, list[dict[str, str]]] = {}
    for c in live.clients:
        for rt, tid in live.client_assignments.get(c["id"], {}).items():
            if tid:
                assigned_to.setdefault(tid, []).append({"client_id": c["id"], "client_name": c["name"], "request_type": rt})
    tpls = [{**t.to_dict(), "assigned_to": assigned_to.get(t.id, [])} for t in live.templates]
    tref = template_id if template_id is not None else template
    if tref is not None:
        tpls = [_find_tpl(tpls, tref)[1]]
    clients = [
        {"id": c["id"], "name": c["name"], "enabled": c["enabled"], "is_internal": c["is_internal"],
         "assignments": dict(live.client_assignments.get(c["id"], {})),
         "unused_capabilities": c.get("unused_capabilities", [])}
        for c in live.clients
    ]
    legs = [{k: lg[k] for k in _LEG_PUBLIC_KEYS if k in lg} for lg in cat["legs"]]
    return {
        "version": live.meta.current_version, "catalog_revision": live.meta.catalog_revision,
        "updated_at": live.meta.updated_at, "updated_by": live.meta.updated_by, "summary": live.meta.summary,
        "templates": tpls, "clients": clients, "client_assignments": live.client_assignments, "legs": legs,
        "client_route_policies": live.client_route_policies,
    }


def list_catalog(conn: DbPath | sqlite3.Connection, ctx: InvocationContext | None = None) -> dict[str, Any]:
    if ctx is not None:
        require_permission(ctx, Permission.CATALOG_READ)
    with read_transaction(conn) as tx:
        cat = _repo_list_catalog(tx)
    for lg in cat["legs"]:
        for cr in lg.get("credentials") or ():
            cr.pop("secret_ciphertext", None)
            cr.pop("oauth_refresh_ciphertext", None)
    return cat


def get_leg_stats(
    conn: DbPath | sqlite3.Connection, leg_id: str, window_seconds: int | str = 86400,
    *, window: int | str | None = None, ctx: InvocationContext | None = None, now: float | None = None,
) -> dict[str, Any]:
    if ctx is not None:
        require_permission(ctx, Permission.LEG_STATS_READ)
    if not (lid := str(leg_id or "").strip()):
        raise RoutingRepoError("leg_id is required")
    win = _parse_window(window if window is not None else window_seconds)
    with read_transaction(conn) as tx:
        res = _repo_get_leg_stats(tx, lid, window_seconds=win, now=now)
    if res is None:
        raise RoutingNotFoundError(f"Leg not found: {lid}")
    return res


def create_draft(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext,
    *, base_version: int | None = None, draft_id: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    require_tool_permission(ctx, "create_draft")
    with transaction(conn) as tx:
        live_ver, state = build_initial_draft_state(tx)
        if base_version is not None and _parse_int(base_version, "base_version") != live_ver:
            raise RoutingConflictError(f"base_version {base_version} mismatches current_version {live_ver}")
        rec = _repo_create_draft(
            tx, base_version=live_ver, owner_principal=ctx.actor_id,
            state=state, draft_id=draft_id, created_by=ctx.actor_id, ops=[], now=now,
        )
    return {
        "draft_id": rec.draft_id, "base_version": rec.base_version, "draft_revision": rec.draft_revision,
        "status": rec.status, "owner_principal": rec.owner_principal,
        "state": {k: v for k, v in rec.state.items() if k != "client_route_policy_identities"},
    }
