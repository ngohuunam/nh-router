"""[ATOM] core/draft_atoms/op_assign_and_client_stage — Gán template vào ô (client, loại) & stage xóa/đổi tên client.
CLI: nhctl draft assign-template | Tool: assign_template, stage_client_changes | Spec: DESIGN.md §1, UI-SPEC.md §15
Tx: owner | Inputs: (StorageManager, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError
from app.db.db_atoms.repo_drafts_and_versions import update_draft_state
from app.db.db_atoms.repo_templates_and_clients import list_clients
from app.db.storage import StorageManager

VALID_REQUEST_TYPES = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")


def _resolve_client(conn: Any, ref: str) -> dict[str, Any]:
    for c in list_clients(conn):
        if c["id"] == ref or c["name"].lower() == ref.strip().lower():
            return c
    raise NotFoundError(f"Không tìm thấy client '{ref}'")


def assign_template(
    storage: StorageManager,
    ctx: InvocationContext,
    draft_id: str,
    client_ref: str,
    request_type: str,
    template_ref: str | None,
) -> dict[str, Any]:
    """Gán hoặc ngắt nối template cho ô (client, request_type) trong nháp."""
    require_permission(ctx, "assign_template", require_csrf_for_ui=True)
    rtype = request_type.upper()
    if rtype not in VALID_REQUEST_TYPES:
        raise BadParamError(f"request_type không hợp lệ: '{request_type}'")

    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        client = _resolve_client(conn, client_ref)
        if not bool(client["enabled"]):
            raise ConflictError(f"Client '{client['name']}' đang tắt — phải bật client trước khi sửa gán")
        if rtype == "TEXT_TOOL" and template_ref is None:
            raise BadParamError("Ô TEXT_TOOL là bắt buộc, không được ngắt nối")

        state, ops = draft["state"], draft["ops"]
        resolved_tid: str | None = None
        if template_ref is not None:
            matched = [t for t in state["templates"] if t["id"] == template_ref or t["name"] == template_ref]
            if not matched:
                raise NotFoundError(f"Không tìm thấy template '{template_ref}' trong nháp")
            resolved_tid = matched[0]["id"]

        state["client_assignments"].setdefault(
            client["id"], {"TEXT_TOOL": None, "VISION": None, "IMAGE": None, "VIDEO": None}
        )[rtype] = resolved_tid
        ops.append({
            "tool": "assign_template", "client_id": client["id"], "client_name": client["name"],
            "request_type": rtype, "template_id": resolved_tid,
        })
        updated = update_draft_state(conn, draft_id, state, ops)

    return {
        "draft_id": draft_id, "draft_revision": updated["draft_revision"],
        "client_id": client["id"], "request_type": rtype, "template_id": resolved_tid,
    }


def stage_client_changes(
    storage: StorageManager,
    ctx: InvocationContext,
    draft_id: str,
    client_id: str,
    name: str | None = None,
    delete: bool = False,
) -> dict[str, Any]:
    """Stage đổi tên hoặc xóa client đã tắt trong bản nháp (UI-SPEC §15)."""
    require_permission(ctx, "stage_client_changes", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        client = _resolve_client(conn, client_id)
        state, ops = draft["state"], draft["ops"]

        if delete:
            if bool(client["enabled"]):
                raise ConflictError(f"Phải tắt client '{client['name']}' trước khi xóa")
            if bool(client["is_internal"]):
                raise ConflictError("Không được xóa client nội bộ 'Assistant'")
            deleted = set(state.get("deleted_client_ids") or [])
            deleted.add(client["id"])
            state["deleted_client_ids"] = sorted(deleted)
            ops.append({"tool": "stage_client_changes", "client_id": client["id"], "delete": True})
        elif name is not None:
            clean = name.strip()
            if not clean:
                raise BadParamError("Tên client không được để trống")
            state.setdefault("client_renames", {})[client["id"]] = clean
            ops.append({"tool": "stage_client_changes", "client_id": client["id"], "name": clean})

        updated = update_draft_state(conn, draft_id, state, ops)
    return {"draft_id": draft_id, "draft_revision": updated["draft_revision"], "client_id": client["id"]}
