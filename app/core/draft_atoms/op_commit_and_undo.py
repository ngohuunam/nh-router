"""[ATOM] core/draft_atoms/op_commit_and_undo — Chốt bản nháp (5 kiểm tra BR-06/07) & hoàn tác version.
CLI: nhctl draft commit, nhctl version undo | Tool: commit, undo_version | Spec: BACKEND-PLAN.md §5.5 (BR-06, BR-07, BI-03)
Tx: owner | Inputs: (StorageManager, SnapshotStore, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.op_diff_draft import diff_draft
from app.core.draft_atoms.op_validate_draft import validate_state_against_catalog
from app.core.draft_atoms.tool_schema_and_aliases import (
    ConflictError,
    NotFoundError,
    ValidationFailedError,
)
from app.db.db_atoms.repo_drafts_and_versions import (
    get_routing_version,
    get_state_meta,
    insert_routing_version,
    mark_draft_status,
    update_state_meta_version,
)
from app.db.db_atoms.repo_legs_and_credentials import get_leg, update_leg_fields
from app.db.db_atoms.repo_templates_and_clients import (
    delete_client,
    prune_removed_templates,
    update_client_fields,
    upsert_client_assignment,
    upsert_templates_and_legs,
)
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.storage import StorageManager


def commit_draft(
    storage: StorageManager,
    snapshot_store: SnapshotStore,
    ctx: InvocationContext,
    draft_id: str,
    base_version: int,
    draft_revision: int | None = None,
    summary: str | None = None,
) -> dict[str, Any]:
    """Commit bản nháp trong BEGIN IMMEDIATE với 5 điều kiện nghiêm ngặt + Atomic Snapshot Publish."""
    require_permission(ctx, "commit", require_csrf_for_ui=True)
    diff_info = diff_draft(storage, ctx, draft_id)

    with storage.transaction() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        meta = get_state_meta(conn)
        current_ver = int(meta["current_version"])
        if int(draft["base_version"]) != int(base_version) or int(base_version) != current_ver:
            raise ConflictError(
                f"Xung đột version: draft={draft['base_version']}, submitted={base_version}, current={current_ver}"
            )
        if draft_revision is not None and int(draft["draft_revision"]) != int(draft_revision):
            raise ConflictError(
                f"Bản nháp đã thay đổi: expected_revision={draft_revision}, current={draft['draft_revision']}"
            )

        state = draft["state"]
        errors, warnings = validate_state_against_catalog(conn, state)
        if errors:
            raise ValidationFailedError(errors, warnings)

        # Áp dụng thay đổi theo thứ tự phụ thuộc FK: Upsert templates -> Assignments/Clients -> Prune removed templates
        upsert_templates_and_legs(conn, state["templates"])
        for leg_id, ov in (state.get("leg_overrides") or {}).items():
            fields = ov.get("fields") or {}
            if fields:
                update_leg_fields(conn, leg_id, fields)  # patch-by-field & bump entity_revision

        deleted_ids = set(state.get("deleted_client_ids") or [])
        for cid, slots in (state.get("client_assignments") or {}).items():
            if cid in deleted_ids:
                continue
            for rtype, tid in slots.items():
                upsert_client_assignment(conn, cid, rtype, tid)

        for cid, new_name in (state.get("client_renames") or {}).items():
            if cid not in deleted_ids:
                update_client_fields(conn, cid, {"name": new_name})

        for cid in deleted_ids:
            delete_client(conn, cid)

        prune_removed_templates(conn, [t["id"] for t in state["templates"]])

        new_ver = current_ver + 1
        final_summary = summary or ("; ".join(diff_info["summary_lines"][:3]) or f"Cập nhật v{new_ver}")
        update_state_meta_version(conn, new_ver, ctx.actor_id, final_summary)
        snap_payload = {"templates": state["templates"], "client_assignments": state["client_assignments"]}
        insert_routing_version(conn, new_ver, snap_payload, final_summary, diff_info["summary_lines"], ctx.actor_id)
        mark_draft_status(conn, draft_id, "committed")
        new_snapshot = build_snapshot_from_conn(conn)

    if not snapshot_store.publish_if_newer(new_snapshot):
        snapshot_store.rebuild_from_storage(storage)

    return {
        "draft_id": draft_id,
        "version": new_ver,
        "summary": final_summary,
        "warnings": warnings,
    }


def undo_version(
    storage: StorageManager,
    snapshot_store: SnapshotStore,
    ctx: InvocationContext,
    target_version: int | None = None,
) -> dict[str, Any]:
    """Hoàn tác cấu hình định tuyến về version trước bằng cách tạo commit version mới (BI-03)."""
    require_permission(ctx, "undo_version", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        meta = get_state_meta(conn)
        current_ver = int(meta["current_version"])
        dest_ver = (current_ver - 1) if target_version is None else int(target_version)
        if dest_ver < 1 or dest_ver >= current_ver:
            raise NotFoundError(f"Không có phiên bản hợp lệ để hoàn tác về v{dest_ver}")
        ver_row = get_routing_version(conn, dest_ver)
        if not ver_row:
            raise NotFoundError(f"Không tìm thấy snapshot cho v{dest_ver}")

        snap = ver_row["snapshot"]
        for tpl in snap.get("templates", []):
            for lid in tpl.get("leg_ids", []):
                if not get_leg(conn, lid):
                    raise ValidationFailedError([f"Không thể hoàn tác về v{dest_ver}: leg '{lid}' đã bị xóa khỏi catalog"])

        tpls = snap.get("templates", [])
        keep_ids = {t["id"] for t in tpls}
        fallback_tpl_id = tpls[0]["id"] if tpls else None
        upsert_templates_and_legs(conn, tpls)
        for cid, slots in (snap.get("client_assignments") or {}).items():
            for rtype, tid in slots.items():
                upsert_client_assignment(conn, cid, rtype, tid)
        # Với client tạo sau target_version đang trỏ tới template sắp bị gỡ (BI-03):
        stale_rows = conn.execute("SELECT client_id, request_type, template_id FROM client_assignments").fetchall()
        for row in stale_rows:
            if row["template_id"] not in keep_ids:
                replacement = fallback_tpl_id if row["request_type"] == "TEXT_TOOL" else None
                upsert_client_assignment(conn, row["client_id"], row["request_type"], replacement)
        prune_removed_templates(conn, list(keep_ids))

        new_ver = current_ver + 1
        summary = f"Hoàn tác về v{dest_ver}"
        update_state_meta_version(conn, new_ver, ctx.actor_id, summary)
        insert_routing_version(conn, new_ver, snap, summary, [summary], ctx.actor_id)
        new_snapshot = build_snapshot_from_conn(conn)

    if not snapshot_store.publish_if_newer(new_snapshot):
        snapshot_store.rebuild_from_storage(storage)

    return {"version": new_ver, "restored_from": dest_ver, "summary": summary}
