"""[ATOM] core/draft_atoms/op_template_lifecycle — Tạo, nhân bản, đổi tên, sắp xếp & xóa template trong nháp.
CLI: nhctl draft create-template|clone-template|rename-template|reorder-templates|delete-template | Tool: create_template, clone_template, rename_template, reorder_templates, delete_template | Spec: UI-SPEC.md §10
Tx: owner | Inputs: (StorageManager, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError
from app.db.db_atoms.repo_drafts_and_versions import update_draft_state
from app.db.storage import StorageManager


def _find_tpl(templates: list[dict[str, Any]], ref: str) -> dict[str, Any]:
    for t in templates:
        if t["id"] == ref or t["name"] == ref:
            return t
    raise NotFoundError(f"Không tìm thấy template '{ref}'")


def _ensure_unique_name(templates: list[dict[str, Any]], name: str, ignore_id: str | None = None) -> str:
    clean = name.strip()
    if not clean:
        raise BadParamError("Tên template không được để trống")
    for t in templates:
        if t["id"] != ignore_id and t["name"].lower() == clean.lower():
            raise BadParamError(f"Tên template '{clean}' đã tồn tại")
    return clean


def create_template(storage: StorageManager, ctx: InvocationContext, draft_id: str, name: str) -> dict[str, Any]:
    require_permission(ctx, "create_template", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        clean_name = _ensure_unique_name(state["templates"], name)
        tpl = {"id": f"tpl-{uuid.uuid4().hex[:6]}", "name": clean_name, "sort_order": 0, "leg_ids": [], "new_leg_ids": []}
        state["templates"].insert(0, tpl)
        for idx, item in enumerate(state["templates"]):
            item["sort_order"] = idx
        ops.append({"tool": "create_template", "template_id": tpl["id"], "name": clean_name})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template": tpl}


def clone_template(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, from_template: str, name: str
) -> dict[str, Any]:
    require_permission(ctx, "clone_template", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        src = _find_tpl(state["templates"], from_template)
        clean_name = _ensure_unique_name(state["templates"], name)
        tpl = {
            "id": f"tpl-{uuid.uuid4().hex[:6]}", "name": clean_name, "sort_order": 0,
            "leg_ids": list(src["leg_ids"]), "new_leg_ids": [],
        }
        state["templates"].insert(0, tpl)
        for idx, item in enumerate(state["templates"]):
            item["sort_order"] = idx
        ops.append({"tool": "clone_template", "from": src["id"], "template_id": tpl["id"], "name": clean_name})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template": tpl}


def rename_template(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, template_id: str, name: str
) -> dict[str, Any]:
    require_permission(ctx, "rename_template", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        tpl = _find_tpl(state["templates"], template_id)
        clean_name = _ensure_unique_name(state["templates"], name, ignore_id=tpl["id"])
        old_name = tpl["name"]
        tpl["name"] = clean_name
        ops.append({"tool": "rename_template", "template_id": tpl["id"], "old_name": old_name, "name": clean_name})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template": tpl}


def reorder_templates(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, template_ids: list[str]
) -> dict[str, Any]:
    require_permission(ctx, "reorder_templates", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        by_id = {t["id"]: t for t in state["templates"]}
        if set(template_ids) != set(by_id.keys()) or len(template_ids) != len(by_id):
            raise BadParamError("template_ids phải chứa đầy đủ và không trùng các template hiện có")
        state["templates"] = [by_id[tid] for tid in template_ids]
        for idx, item in enumerate(state["templates"]):
            item["sort_order"] = idx
        ops.append({"tool": "reorder_templates", "template_ids": template_ids})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "template_ids": template_ids}


def delete_template(
    storage: StorageManager, ctx: InvocationContext, draft_id: str, template_id: str
) -> dict[str, Any]:
    require_permission(ctx, "delete_template", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        tpl = _find_tpl(state["templates"], template_id)
        deleted_clients = set(state.get("deleted_client_ids") or [])
        bound_slots = [
            f"{cid}.{rtype}"
            for cid, slots in state["client_assignments"].items()
            if cid not in deleted_clients
            for rtype, tid in slots.items()
            if tid == tpl["id"]
        ]
        if bound_slots:
            raise ConflictError(
                f"Đang gán cho {len(bound_slots)} ô ở trang Clients ({', '.join(bound_slots)}) — gỡ gán trước"
            )
        state["templates"] = [t for t in state["templates"] if t["id"] != tpl["id"]]
        for idx, item in enumerate(state["templates"]):
            item["sort_order"] = idx
        ops.append({"tool": "delete_template", "template_id": tpl["id"], "name": tpl["name"]})
        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "deleted_template_id": tpl["id"]}
