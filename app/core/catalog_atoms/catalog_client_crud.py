"""[ATOM] core/catalog_atoms/catalog_client_crud — Quản lý Client & Token (BR-02 dung hòa UI-SPEC §15).
CLI: nhctl client list|add|update|toggle|rotate-token|delete | Tool: none | Spec: UI-SPEC.md §15
Tx: owner | Inputs: (StorageManager, SnapshotStore, InvocationContext, args) -> Outputs: dict | list"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError
from app.db.db_atoms.crypto_aead import (
    decrypt_secret,
    encrypt_secret,
    generate_client_token,
    hash_token,
    mask_client_token,
)
from app.db.db_atoms.repo_providers_and_wallets import bump_catalog_revision
from app.db.db_atoms.repo_templates_and_clients import (
    delete_client,
    get_all_client_assignments,
    get_client,
    insert_client,
    list_clients,
    list_templates_with_legs,
    update_client_fields,
    upsert_client_assignment,
)
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.storage import StorageManager


def list_clients_for_admin(storage: StorageManager, ctx: InvocationContext) -> list[dict[str, Any]]:
    """Trả danh sách client kèm full token chỉ cho ui_admin (UI-SPEC §15)."""
    require_permission(ctx, "view_clients_with_tokens")
    with storage.read_conn() as conn:
        clients = list_clients(conn)
        assignments = get_all_client_assignments(conn)
    out = []
    for c in clients:
        out.append({
            "id": c["id"], "name": c["name"],
            "token": decrypt_secret(c["token_ciphertext"]),
            "token_masked": c["token_masked"],
            "enabled": bool(c["enabled"]), "is_internal": bool(c["is_internal"]),
            "assignments": assignments.get(c["id"], {}),
        })
    return out


def create_client_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext,
    name: str, text_tool_template: str, optional_assignments: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    clean_name = (name or "").strip()
    if not clean_name:
        raise BadParamError("Chưa nhập tên client")
    if not text_tool_template:
        raise BadParamError("Mỗi client phải có dây TEXT_TOOL bắt buộc")

    raw_token = generate_client_token()
    cid = f"cli-{uuid.uuid4().hex[:6]}"
    with storage.transaction() as conn:
        tpl_ids = {t["id"]: t["id"] for t in list_templates_with_legs(conn)}
        tpl_names = {t["name"]: t["id"] for t in list_templates_with_legs(conn)}
        resolved_text = tpl_ids.get(text_tool_template) or tpl_names.get(text_tool_template)
        if not resolved_text:
            raise NotFoundError(f"Không tìm thấy template '{text_tool_template}'")

        created = insert_client(
            conn,
            {
                "id": cid, "name": clean_name, "token_hash": hash_token(raw_token),
                "token_ciphertext": encrypt_secret(raw_token),
                "token_masked": mask_client_token(raw_token), "enabled": True,
            },
        )
        upsert_client_assignment(conn, cid, "TEXT_TOOL", resolved_text)
        for rtype, tref in (optional_assignments or {}).items():
            if rtype in ("VISION", "IMAGE", "VIDEO") and tref:
                rt = tpl_ids.get(tref) or tpl_names.get(tref)
                if not rt:
                    raise NotFoundError(f"Không tìm thấy template '{tref}'")
                upsert_client_assignment(conn, cid, rtype, rt)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)

    snapshot_store.publish_if_newer(snap)
    return {
        "id": created["id"], "name": created["name"], "token": raw_token,
        "token_masked": created["token_masked"], "enabled": True,
    }


def toggle_client_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, client_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        c = get_client(conn, client_id)
        if not c:
            raise NotFoundError(f"Không tìm thấy client '{client_id}'")
        updated = update_client_fields(conn, client_id, {"enabled": not bool(c["enabled"])})
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"id": client_id, "enabled": bool(updated["enabled"])}


def update_client_direct(
    storage: StorageManager,
    snapshot_store: SnapshotStore,
    ctx: InvocationContext,
    client_id: str,
    fields: dict[str, Any],
) -> dict[str, Any]:
    """Cập nhật bật/tắt hoặc đổi tên client trực tiếp vào catalog."""
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        c = get_client(conn, client_id)
        if not c:
            raise NotFoundError(f"Không tìm thấy client '{client_id}'")
        updates: dict[str, Any] = {}
        if "enabled" in fields:
            next_enabled = bool(fields["enabled"])
            if bool(c["is_internal"]) and not next_enabled:
                raise ConflictError("Không được tắt client nội bộ 'Assistant'")
            updates["enabled"] = next_enabled
        if "name" in fields:
            clean_name = str(fields["name"] or "").strip()
            if not clean_name:
                raise BadParamError("Tên client không được để trống")
            if any(x["id"] != client_id and x["name"].lower() == clean_name.lower() for x in list_clients(conn)):
                raise ConflictError(f"Tên client '{clean_name}' đã tồn tại")
            updates["name"] = clean_name
        updated = update_client_fields(conn, client_id, updates)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    row = updated or c
    return {"id": client_id, "name": row["name"], "enabled": bool(row["enabled"]), "token_masked": row["token_masked"]}


def rotate_client_token_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, client_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    new_token = generate_client_token()
    with storage.transaction() as conn:
        c = get_client(conn, client_id)
        if not c:
            raise NotFoundError(f"Không tìm thấy client '{client_id}'")
        if not bool(c["enabled"]):
            raise ConflictError("Client đang tắt — phải bật client trước khi đổi token")
        update_client_fields(
            conn, client_id,
            {"token_hash": hash_token(new_token), "token_ciphertext": encrypt_secret(new_token),
             "token_masked": mask_client_token(new_token)},
        )
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"id": client_id, "token": new_token, "token_masked": mask_client_token(new_token)}


def delete_client_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, client_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        c = get_client(conn, client_id)
        if not c:
            raise NotFoundError(f"Không tìm thấy client '{client_id}'")
        if bool(c["enabled"]):
            raise ConflictError("Phải tắt client trước khi xóa")
        if bool(c["is_internal"]):
            raise ConflictError("Không được xóa client nội bộ 'Assistant'")
        delete_client(conn, client_id)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"deleted_client_id": client_id}
