"""[ATOM] L2_domain/draft_ops_templates — Draft template CRUD, assignment, and client staging tools
Layer: L2_domain
CLI: nhctl draft template*|assign|client | Tool: create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft args -> Outputs: dict
"""
from __future__ import annotations

import copy
import sqlite3
from collections.abc import Sequence
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import list_clients as _repo_list_clients
from app.atoms.L1_persistence.repo_routing_drafts import (
    REQUEST_TYPES,
    RoutingConflictError,
    RoutingNotFoundError,
    RoutingRepoError,
)
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, validate_entity_id
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.draft_ops_chains import ensure_tpl_items
from app.atoms.L2_domain.draft_ops_read import (
    _UNSET,
    _find_tpl,
    _load_draft,
    _next_tpl_id,
    _parse_bool,
    _reidx,
    _resolve_client,
    _save_op,
)


def _insert_tpl(
    conn: DbPath | sqlite3.Connection,
    ctx: InvocationContext,
    draft_id: str,
    tool: str,
    *,
    name: Any,
    target_id: Any,
    from_ref: Any = None,
    is_clone: bool = False,
    now: float | None = None,
) -> dict[str, Any]:
    if not (clean := str(name or "").strip()):
        raise RoutingRepoError("Template name is required")
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, tool)
        tpls: list[dict[str, Any]] = st.setdefault("templates", [])
        src_tpl = _find_tpl(tpls, from_ref)[1] if is_clone else None
        items = copy.deepcopy(ensure_tpl_items(src_tpl)) if src_tpl is not None else []
        legs = [str(it["leg_id"]) for it in items if it.get("type") == "leg"]
        stop_tl = bool(src_tpl.get("stop_on_turn_limit", False)) if src_tpl is not None else False
        if any(t["name"] == clean for t in tpls):
            raise RoutingRepoError(f"Duplicate template name: {clean}")
        try:
            tid = validate_entity_id(target_id, "template_id") or _next_tpl_id(tpls, clean)
        except CatalogValidationError as exc:
            raise RoutingRepoError(str(exc)) from exc
        if any(t["id"] == tid for t in tpls):
            raise RoutingConflictError(f"Duplicate template id: {tid}")
        tpl = {
            "id": tid, "name": clean, "sort_order": 0, "leg_ids": legs,
            "items": items, "new_leg_ids": [], "stop_on_turn_limit": stop_tl,
        }
        tpls.insert(0, tpl)
        _reidx(tpls)
        op_args = {"template_id": tid, "name": clean, **({"from_template": from_ref} if is_clone else {})}
        upd = _save_op(tx, d, st, tool, op_args, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "template": copy.deepcopy(tpl), "template_id": tid}


def create_template(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, name: str | None = None, id: str | None = None, template_id: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    return _insert_tpl(conn, ctx, draft_id, "create_template", name=name, target_id=id or template_id, now=now)


def clone_template(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, name: str | None = None, from_template: str | None = None, source: str | None = None,
    new_id: str | None = None, id: str | None = None, template_id: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    return _insert_tpl(
        conn, ctx, draft_id, "clone_template", name=name, target_id=new_id or id or template_id,
        from_ref=from_template if from_template is not None else source, is_clone=True, now=now,
    )


def rename_template(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, name: str | None = None, template_id: str | None = None, id: str | None = None,
    template: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    if not (clean := str(name or "").strip()):
        raise RoutingRepoError("Template name is required")
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "rename_template")
        _, tpl = _find_tpl(st.get("templates", []), template_id or id or template)
        if any(t["id"] != tpl["id"] and t["name"] == clean for t in st["templates"]):
            raise RoutingRepoError(f"Duplicate template name: {clean}")
        tpl["name"] = clean
        upd = _save_op(tx, d, st, "rename_template", {"template_id": tpl["id"], "name": clean}, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "template": copy.deepcopy(tpl), "template_id": tpl["id"]}


def reorder_templates(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_ids: Sequence[str] | None = None, order: Sequence[str] | str | None = None, now: float | None = None,
) -> dict[str, Any]:
    raw = template_ids if template_ids is not None else order
    seq = [x.strip() for x in raw.split(",") if x.strip()] if isinstance(raw, str) else list(raw or ())
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "reorder_templates")
        tpls = st.get("templates", [])
        try:
            new_list = [_find_tpl(tpls, r)[1] for r in seq]
        except RoutingNotFoundError as exc:
            raise RoutingRepoError(str(exc)) from exc
        if len(new_list) != len(tpls) or len({t["id"] for t in new_list}) != len(tpls):
            raise RoutingRepoError("order must be an exact permutation of draft templates")
        st["templates"] = new_list
        _reidx(new_list)
        upd = _save_op(tx, d, st, "reorder_templates", {"template_ids": [t["id"] for t in new_list]}, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "templates": copy.deepcopy(new_list)}


def delete_template(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, id: str | None = None, template: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "delete_template")
        idx, tpl = _find_tpl(st.get("templates", []), template_id or id or template)
        deleted = set(st.get("deleted_client_ids") or ())
        live_clis = [c for c in _repo_list_clients(tx) if c["id"] not in deleted]
        live_cids = {c["id"] for c in live_clis}
        eff = {c["id"]: st.get("client_assignments", {}).get(c["id"], c.get("assignments") or {}) for c in live_clis}
        eff.update({cid: sl for cid, sl in (st.get("client_assignments") or {}).items() if cid in live_cids})
        if any(tpl["id"] in sl.values() for sl in eff.values()):
            raise RoutingConflictError(f"Template {tpl['id']} is still assigned to a client")
        for cid, slots in (st.get("client_route_policies") or {}).items():
            if cid not in live_cids:
                continue
            if any(rule.get("template_id") == tpl["id"] for rules in slots.values() for rule in rules):
                raise RoutingConflictError(f"Template {tpl['id']} is referenced by a client route policy")
        for other in st["templates"]:
            if other["id"] != tpl["id"] and any(
                it.get("type") == "template" and it.get("template_id") == tpl["id"] for it in ensure_tpl_items(other)
            ):
                raise RoutingConflictError(f"Template {tpl['id']} is referenced as a sub-chain by {other['id']}")
        st["templates"].pop(idx)
        _reidx(st["templates"])
        upd = _save_op(tx, d, st, "delete_template", {"template_id": tpl["id"]}, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "deleted_template_id": tpl["id"]}


def assign_template(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, client_id: str | None = None, client: str | None = None, type: str | None = None,
    request_type: str | None = None, template_id: Any = _UNSET, template: Any = _UNSET, now: float | None = None,
) -> dict[str, Any]:
    rt = str((type if type is not None else request_type) or "").strip()
    raw_tpl = template if template is not _UNSET else template_id
    if rt not in REQUEST_TYPES:
        raise RoutingRepoError(f"Invalid request_type: {rt!r}")
    if raw_tpl is _UNSET:
        raise RoutingRepoError("template_id is required")
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "assign_template")
        cli = _resolve_client(_repo_list_clients(tx), client_id or client, st.get("client_renames", {}))
        cid = cli["id"]
        if cid in set(st.get("deleted_client_ids") or ()) or not cli["enabled"]:
            raise RoutingConflictError(f"Client {cid} is disabled or staged for deletion")
        if raw_tpl is None or str(raw_tpl).strip().lower() in {"", "null", "none"}:
            tid = None
        else:
            tid = _find_tpl(st.get("templates", []), raw_tpl)[1]["id"]
        if rt == "TEXT_TOOL" and tid is None:
            raise RoutingRepoError("TEXT_TOOL cannot be unassigned (null)")
        slots = st.setdefault("client_assignments", {}).setdefault(
            cid, dict(cli.get("assignments") or {k: None for k in REQUEST_TYPES})
        )
        slots[rt] = tid
        upd = _save_op(tx, d, st, "assign_template", {"client_id": cid, "request_type": rt, "template_id": tid}, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "client_id": cid, "request_type": rt, "template_id": tid}


def stage_client_changes(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, client_id: str | None = None, client: str | None = None, name: str | None = None,
    new_name: str | None = None, delete: bool | str = False, now: float | None = None,
) -> dict[str, Any]:
    do_del, new_nm = _parse_bool(delete), (name if name is not None else new_name)
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "stage_client_changes")
        clients = _repo_list_clients(tx)
        cli = _resolve_client(clients, client_id or client, st.get("client_renames", {}))
        cid = cli["id"]
        if cli["is_internal"]:
            raise RoutingConflictError(f"Cannot modify internal client {cid}")
        dels, rens = st.setdefault("deleted_client_ids", []), st.setdefault("client_renames", {})
        if do_del:
            if cli["enabled"]:
                raise RoutingConflictError(f"Cannot delete active client {cid}")
            if cid not in dels:
                dels.append(cid)
            rens.pop(cid, None)
        elif new_nm is not None:
            if cid in dels:
                raise RoutingConflictError(f"Client {cid} is staged for deletion")
            if not (clean := str(new_nm).strip()):
                raise RoutingRepoError("Client name cannot be empty")
            if any(ord(c) < 0x20 or ord(c) == 0x7F for c in clean):
                raise RoutingRepoError("Client name contains invalid control characters")
            if any(c["id"] != cid and c["id"] not in dels and rens.get(c["id"], c["name"]) == clean for c in clients):
                raise RoutingConflictError(f"Duplicate client name: {clean}")
            rens[cid] = clean
        else:
            raise RoutingRepoError("Either name or delete=True is required")
        upd = _save_op(tx, d, st, "stage_client_changes", {"client_id": cid, "delete": do_del, "name": rens.get(cid)}, now)
    return {
        "draft_id": draft_id,
        "draft_revision": upd.draft_revision,
        "client_id": cid,
        "deleted": do_del,
        "name": rens.get(cid, cli["name"]),
    }
