"""[ATOM] core/draft_atoms/op_leg_chain_order — Thêm, gỡ & đổi vị trí leg trong dây của template.
CLI: nhctl draft add-leg|remove-leg|move-leg | Tool: add_leg, remove_leg, move_leg | Spec: SKILL.md §2.2
Tx: owner | Inputs: (StorageManager, InvocationContext, draft_id, template_id, leg_id) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, NotFoundError
from app.db.db_atoms.repo_drafts_and_versions import update_draft_state
from app.db.db_atoms.repo_legs_and_credentials import get_leg
from app.db.storage import StorageManager


def _find_tpl(state: dict[str, Any], ref: str) -> dict[str, Any]:
    for t in state["templates"]:
        if t["id"] == ref or t["name"] == ref:
            return t
    raise NotFoundError(f"Không tìm thấy template '{ref}'")


def add_leg(
    storage: StorageManager, ctx: InvocationContext, draft_id: str,
    template_id: str, leg_id: str, position: int | None = None,
) -> dict[str, Any]:
    require_permission(ctx, "add_leg", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        if not get_leg(conn, leg_id):
            raise NotFoundError(f"Leg '{leg_id}' chưa tồn tại trong catalog")
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        tpl = _find_tpl(state, template_id)
        if leg_id in tpl["leg_ids"]:
            raise BadParamError(f"Leg '{leg_id}' đã nằm trong template '{tpl['name']}'")
        pos = len(tpl["leg_ids"]) if position is None else max(0, min(int(position), len(tpl["leg_ids"])))
        tpl["leg_ids"].insert(pos, leg_id)
        tpl.setdefault("new_leg_ids", [])
        if leg_id not in tpl["new_leg_ids"]:
            tpl["new_leg_ids"].append(leg_id)
        ops.append({"tool": "add_leg", "template_id": tpl["id"], "leg_id": leg_id, "position": pos})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template_id": tpl["id"], "leg_ids": tpl["leg_ids"]}


def remove_leg(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, template_id: str, leg_id: str
) -> dict[str, Any]:
    require_permission(ctx, "remove_leg", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        tpl = _find_tpl(state, template_id)
        if leg_id not in tpl["leg_ids"]:
            raise NotFoundError(f"Leg '{leg_id}' không có trong template '{tpl['name']}'")
        tpl["leg_ids"] = [x for x in tpl["leg_ids"] if x != leg_id]
        tpl["new_leg_ids"] = [x for x in tpl.get("new_leg_ids", []) if x != leg_id]
        ops.append({"tool": "remove_leg", "template_id": tpl["id"], "leg_id": leg_id})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template_id": tpl["id"], "leg_ids": tpl["leg_ids"]}


def move_leg(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, template_id: str, leg_id: str, to_index: int
) -> dict[str, Any]:
    require_permission(ctx, "move_leg", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        tpl = _find_tpl(state, template_id)
        if leg_id not in tpl["leg_ids"]:
            raise NotFoundError(f"Leg '{leg_id}' không có trong template '{tpl['name']}'")
        items = [x for x in tpl["leg_ids"] if x != leg_id]
        target = max(0, min(int(to_index), len(items)))
        items.insert(target, leg_id)
        tpl["leg_ids"] = items
        ops.append({"tool": "move_leg", "template_id": tpl["id"], "leg_id": leg_id, "to_index": target})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template_id": tpl["id"], "leg_ids": tpl["leg_ids"]}
