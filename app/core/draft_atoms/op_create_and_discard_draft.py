"""[ATOM] core/draft_atoms/op_create_and_discard_draft — Tạo & hủy bản nháp cấu hình định tuyến.
CLI: nhctl draft create, nhctl draft discard | Tool: create_draft, discard_draft | Spec: SKILL.md §2.2
Tx: owner | Inputs: (StorageManager, InvocationContext, base_version | draft_id) -> Outputs: dict"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import ConflictError, NotFoundError
from app.db.db_atoms.repo_drafts_and_versions import (
    get_draft,
    get_state_meta,
    insert_draft,
    mark_draft_status,
)
from app.db.db_atoms.repo_templates_and_clients import (
    get_all_client_assignments,
    list_templates_with_legs,
)
from app.db.storage import StorageManager


def create_draft(
    storage: StorageManager,
    ctx: InvocationContext,
    base_version: int | None = None,
) -> dict[str, Any]:
    """Mở bản nháp mới từ base_version hiện tại (trả 409 nếu lệch version)."""
    require_permission(ctx, "create_draft", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        meta = get_state_meta(conn)
        current_ver = int(meta["current_version"])
        target_ver = current_ver if base_version is None else int(base_version)
        if target_ver != current_ver:
            raise ConflictError(
                f"Version không khớp: yêu cầu base_version={target_ver}, hiện tại={current_ver}"
            )
        templates = list_templates_with_legs(conn)
        for t in templates:
            t["new_leg_ids"] = []
        state = {
            "templates": templates,
            "leg_overrides": {},
            "client_assignments": get_all_client_assignments(conn),
            "client_renames": {},
            "deleted_client_ids": [],
        }
        draft_id = f"drf_{uuid.uuid4().hex[:8]}"
        draft = insert_draft(conn, draft_id, current_ver, ctx.actor_id, state, ctx.actor_id)
    return {
        "draft_id": draft["draft_id"],
        "base_version": draft["base_version"],
        "draft_revision": draft["draft_revision"],
        "status": draft["status"],
        "state": draft["state"],
    }


def load_mutable_draft(conn: Any, ctx: InvocationContext, draft_id: str) -> dict[str, Any]:
    """Tải draft đang mở và kiểm tra quyền sở hữu của external_agent/internal_assistant."""
    draft = get_draft(conn, draft_id)
    if not draft:
        raise NotFoundError(f"Không tìm thấy bản nháp '{draft_id}'")
    if draft["status"] != "open":
        raise ConflictError(f"Bản nháp '{draft_id}' đã ở trạng thái '{draft['status']}'")
    if ctx.principal in ("external_agent", "internal_assistant") and draft["owner_principal"] != ctx.actor_id:
        raise PermissionError(f"Bản nháp '{draft_id}' thuộc sở hữu '{draft['owner_principal']}'")
    return draft


def discard_draft(storage: StorageManager, ctx: InvocationContext, draft_id: str) -> dict[str, Any]:
    """Hủy bản nháp đang mở."""
    require_permission(ctx, "discard_draft", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        load_mutable_draft(conn, ctx, draft_id)
        mark_draft_status(conn, draft_id, "discarded")
    return {"draft_id": draft_id, "status": "discarded"}
