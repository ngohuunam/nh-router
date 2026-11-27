"""[ATOM] L2_domain/draft_ops_chains — Draft hook and sub-template chain mutations and item-leg_ids sync
Layer: L2_domain
CLI: nhctl draft hook|subchain | Tool: add_leg, remove_leg, move_leg, set_attribute
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft_id, chain args -> Outputs: dict
"""
from __future__ import annotations

import copy
import json
import secrets
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_routing_drafts import RoutingNotFoundError, RoutingRepoError
from app.atoms.L1_persistence.repo_template_chains import normalize_template_items
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.chain_expander import find_template_cycles
from app.atoms.L2_domain.draft_ops_read import _UNSET, _find_tpl, _load_draft, _parse_int, _save_op


def ensure_tpl_items(tpl: dict[str, Any]) -> list[dict[str, Any]]:
    raw = tpl.get("items")
    if raw is None or (len(raw) == 0 and tpl.get("leg_ids")):
        tpl["items"] = [{"type": "leg", "leg_id": str(lid)} for lid in (tpl.get("leg_ids") or ())]
    return tpl["items"]


def sync_tpl_items(tpl: dict[str, Any], raw_items: Sequence[Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    src = ensure_tpl_items(tpl) if raw_items is None else raw_items
    norm_items, leg_ids = normalize_template_items({"items": src})
    tpl["items"], tpl["leg_ids"] = norm_items, leg_ids
    old_new = set(tpl.get("new_leg_ids") or ())
    tpl["new_leg_ids"] = [lid for lid in leg_ids if lid in old_new]
    return norm_items


def mutate_leg_in_items(
    tpl: dict[str, Any], tool: str, lid: str, idx: int | None = None, enabled: bool | None = None,
) -> None:
    items = ensure_tpl_items(tpl)
    if tool == "add_leg":
        items.insert(len(items) if idx is None else max(0, min(idx, len(items))), {"type": "leg", "leg_id": lid})
        if lid not in (new_lgs := tpl.setdefault("new_leg_ids", [])):
            new_lgs.append(lid)
    elif tool == "remove_leg":
        tpl["items"] = [it for it in items if not (it.get("type") == "leg" and it.get("leg_id") == lid)]
    elif tool == "move_leg":
        if (cur := next((i for i, it in enumerate(items) if it.get("type") == "leg" and it.get("leg_id") == lid), None)) is not None:
            it = items.pop(cur)
            items.insert(max(0, min(int(idx or 0), len(items))), it)
    elif tool == "set_attribute" and enabled is not None:
        for it in items:
            if it.get("type") == "leg" and it.get("leg_id") == lid:
                it.pop("enabled", None) if enabled else it.__setitem__("enabled", False)
    sync_tpl_items(tpl)


def _parse_json_obj(raw: Any, label: str) -> Any:
    if not isinstance(raw, str) or not raw.strip():
        return None if isinstance(raw, str) else raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RoutingRepoError(f"Invalid {label} JSON: {exc}") from exc


def _find_item_idx(items: Sequence[Mapping[str, Any]], itype: str, *, index: int | None = None, match_id: str = "") -> int:
    if match_id:
        key = "id" if itype == "hook" else "template_id"
        for i, it in enumerate(items):
            if it.get("type") == itype and str(it.get(key) or "") == match_id:
                return i
        raise RoutingNotFoundError(f"{itype} not found: {match_id}")
    if index is not None:
        i = _parse_int(index, "index")
        if 0 <= i < len(items) and items[i].get("type") == itype:
            return i
        raise RoutingNotFoundError(f"{itype} not found at index {i}")
    raise RoutingRepoError(f"{itype} id or index is required")


def _chain_res(did: str, rev: int, tpl: Mapping[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    return {"draft_id": did, "draft_revision": rev, "template_id": tpl["id"],
            "items": copy.deepcopy(tpl["items"]), "leg_ids": list(tpl["leg_ids"]), **extra}


def _with_tpl(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    perm: str, tpl_ref: Any, op_name: str, now: float | None, mutator: Any,
) -> tuple[dict[str, Any], int, dict[str, Any]]:
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, perm)
        _, tpl = _find_tpl(st.get("templates", []), tpl_ref)
        op_args, extra = mutator(st, tpl, ensure_tpl_items(tpl))
        sync_tpl_items(tpl)
        upd = _save_op(tx, d, st, op_name, op_args, now)
    return tpl, upd.draft_revision, extra


def _item_op(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    itype: str, op_name: str, tpl_ref: Any, match_id: str, index: int | None, to_raw: Any, now: float | None,
) -> tuple[dict[str, Any], int, dict[str, Any]]:
    is_move = op_name.startswith("move_")
    if is_move and to_raw is None:
        raise RoutingRepoError("to_index is required")
    dst = _parse_int(to_raw, "to_index") if is_move else 0
    def _mut(_st: dict[str, Any], tpl: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        idx = _find_item_idx(items, itype, index=index, match_id=match_id)
        if is_move and (dst < 0 or dst >= len(items)):
            raise RoutingRepoError(f"to_index out of range: {dst}")
        item = items.pop(idx)
        if is_move:
            items.insert(dst, item)
            return {"template_id": tpl["id"], "to_index": dst}, item
        return {"template_id": tpl["id"], "index": idx}, item
    perm = "move_leg" if is_move else "remove_leg"
    return _with_tpl(conn, ctx, draft_id, perm, tpl_ref, op_name, now, _mut)


def set_template_items(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, items: Any = None, now: float | None = None,
) -> dict[str, Any]:
    parsed = _parse_json_obj(items, "items")
    if parsed is None or isinstance(parsed, (str, bytes)) or not isinstance(parsed, Sequence):
        raise RoutingRepoError("items must be a list")
    def _mut(_st: dict[str, Any], tpl: dict[str, Any], _items: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        sync_tpl_items(tpl, parsed)
        return {"template_id": tpl["id"], "attr": "items", "items": tpl["items"]}, {}
    tpl, rev, _ = _with_tpl(conn, ctx, draft_id, "set_attribute", template_id or template, "set_attribute", now, _mut)
    return _chain_res(draft_id, rev, tpl, {"template": copy.deepcopy(tpl)})


def _parse_pos(position: int | None, pos: int | None) -> int | None:
    return None if (praw := position if position is not None else pos) is None else _parse_int(praw, "position")


def add_hook(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, hook_type: str = "override_ua",
    ua_mode: str | None = None, user_agent: str | None = None, headers: Mapping[str, Any] | str | None = None,
    headers_json: str | None = None, hook_id: str | None = None, id: str | None = None,
    label: str | None = None, position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    hdr_val = _parse_json_obj(headers if headers is not None else headers_json, "headers")
    hid = str((hook_id or id) or "").strip() or f"hk-{secrets.token_hex(4)}"
    raw_hk = {"type": "hook", "hook_type": hook_type, "id": hid}
    for k, v in (("ua_mode", ua_mode), ("user_agent", user_agent), ("headers", hdr_val), ("label", label)):
        if v is not None:
            raw_hk[k] = v
    norm_hk, idx = normalize_template_items({"items": [raw_hk]})[0][0], _parse_pos(position, pos)
    def _mut(_st: dict[str, Any], tpl: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        if any(it.get("type") == "hook" and it.get("id") == hid for it in items):
            raise RoutingRepoError(f"Duplicate hook id: {hid}")
        items.insert(len(items) if idx is None else max(0, min(idx, len(items))), norm_hk)
        return {"template_id": tpl["id"], "hook": norm_hk}, norm_hk
    tpl, rev, hk = _with_tpl(conn, ctx, draft_id, "set_attribute", template_id or template, "add_hook", now, _mut)
    return _chain_res(draft_id, rev, tpl, {"hook": copy.deepcopy(hk)})


def update_hook(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, index: int | None = None,
    hook_id: str | None = None, id: str | None = None, hook_type: str | None = None,
    ua_mode: Any = _UNSET, user_agent: Any = _UNSET, headers: Any = _UNSET,
    headers_json: Any = _UNSET, label: Any = _UNSET, now: float | None = None,
) -> dict[str, Any]:
    mid = str((hook_id or id) or "").strip()
    def _mut(_st: dict[str, Any], tpl: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        hi = _find_item_idx(items, "hook", index=index, match_id=mid)
        cur = dict(items[hi])
        if hook_type is not None:
            cur["hook_type"] = hook_type
        for k, v in (("ua_mode", ua_mode), ("user_agent", user_agent), ("label", label)):
            if v is not _UNSET:
                cur.pop(k, None) if (v is None or (isinstance(v, str) and not v.strip())) else cur.__setitem__(k, v)
        if (h_arg := headers if headers is not _UNSET else headers_json) is not _UNSET:
            parsed_h = _parse_json_obj(h_arg, "headers")
            cur.pop("headers", None) if parsed_h is None else cur.__setitem__("headers", parsed_h)
        items[hi] = normalize_template_items({"items": [cur]})[0][0]
        return {"template_id": tpl["id"], "hook": items[hi]}, items[hi]
    tpl, rev, hk = _with_tpl(conn, ctx, draft_id, "set_attribute", template_id or template, "update_hook", now, _mut)
    return _chain_res(draft_id, rev, tpl, {"hook": copy.deepcopy(hk)})


def remove_hook(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, template_id: str | None = None,
    template: str | None = None, index: int | None = None, hook_id: str | None = None, id: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    mid = str((hook_id or id) or "").strip()
    tpl, rev, rem = _item_op(conn, ctx, draft_id, "hook", "remove_hook", template_id or template, mid, index, None, now)
    return _chain_res(draft_id, rev, tpl, {"removed_hook": copy.deepcopy(rem)})


def move_hook(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, template_id: str | None = None,
    template: str | None = None, index: int | None = None, hook_id: str | None = None, id: str | None = None,
    to_index: int | None = None, position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    iraw = to_index if to_index is not None else (position if position is not None else pos)
    mid = str((hook_id or id) or "").strip()
    tpl, rev, hk = _item_op(conn, ctx, draft_id, "hook", "move_hook", template_id or template, mid, index, iraw, now)
    return _chain_res(draft_id, rev, tpl, {"hook": copy.deepcopy(hk)})


def add_subchain(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, template_id: str | None = None,
    template: str | None = None, sub_template_id: str | None = None, sub_template: str | None = None,
    position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    if not (sub_ref := str((sub_template_id or sub_template) or "").strip()):
        raise RoutingRepoError("sub_template_id is required")
    idx = _parse_pos(position, pos)
    def _mut(st: dict[str, Any], tpl: dict[str, Any], items: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        tpls = st.get("templates", [])
        try:
            _, sub_tpl = _find_tpl(tpls, sub_ref)
        except RoutingNotFoundError as exc:
            raise RoutingRepoError(str(exc)) from exc
        pos_i = len(items) if idx is None else max(0, min(idx, len(items)))
        items.insert(pos_i, {"type": "template", "template_id": sub_tpl["id"]})
        if cycs := find_template_cycles({str(t["id"]): t for t in tpls}):
            raise RoutingRepoError(f"Phát hiện vòng lặp sub-chain: {' -> '.join(cycs[0])}")
        return {"template_id": tpl["id"], "sub_template_id": sub_tpl["id"]}, {"sub_template_id": sub_tpl["id"]}
    tpl, rev, ex = _with_tpl(conn, ctx, draft_id, "add_leg", template_id or template, "add_subchain", now, _mut)
    return _chain_res(draft_id, rev, tpl, ex)


def remove_subchain(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, template_id: str | None = None,
    template: str | None = None, sub_template_id: str | None = None, sub_template: str | None = None,
    index: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    sid = str((sub_template_id or sub_template) or "").strip()
    tpl, rev, rem = _item_op(conn, ctx, draft_id, "template", "remove_subchain", template_id or template, sid, index, None, now)
    return _chain_res(draft_id, rev, tpl, {"sub_template_id": rem.get("template_id")})


def move_subchain(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, template_id: str | None = None,
    template: str | None = None, sub_template_id: str | None = None, sub_template: str | None = None,
    index: int | None = None, to_index: int | None = None, position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    iraw = to_index if to_index is not None else (position if position is not None else pos)
    sid = str((sub_template_id or sub_template) or "").strip()
    tpl, rev, sub_it = _item_op(conn, ctx, draft_id, "template", "move_subchain", template_id or template, sid, index, iraw, now)
    return _chain_res(draft_id, rev, tpl, {"sub_template_id": sub_it.get("template_id")})
