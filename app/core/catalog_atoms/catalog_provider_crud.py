"""[ATOM] core/catalog_atoms/catalog_provider_crud — Thêm/sửa/toggle/xóa Provider trực tiếp vào catalog.
CLI: nhctl provider add|update|toggle|delete|list | Tool: none | Spec: UI-SPEC.md §12, §13.1
Tx: owner | Inputs: (StorageManager, SnapshotStore, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError
from app.db.db_atoms.repo_legs_and_credentials import list_legs
from app.db.db_atoms.repo_providers_and_wallets import (
    bump_catalog_revision,
    delete_provider,
    get_provider,
    insert_provider,
    list_providers,
    update_provider,
)
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.db_atoms.ssrf_outbound_guard import validate_outbound_url
from app.db.storage import StorageManager


def list_providers_direct(storage: StorageManager, ctx: InvocationContext) -> list[dict[str, Any]]:
    require_permission(ctx, "list_catalog")
    with storage.read_conn() as conn:
        return list_providers(conn)


def create_provider_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, data: dict[str, Any]
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    name = (data.get("name") or "").strip()
    base_url = (data.get("base_url") or "").strip()
    if not name or not base_url:
        raise BadParamError("Tên provider và Base URL là bắt buộc")
    validate_outbound_url(base_url, resolve_dns=False)

    pid = data.get("id") or f"prov-{uuid.uuid4().hex[:6]}"
    prefix = (data.get("prefix") or name[:1]).upper()
    payload = {**data, "id": pid, "name": name, "prefix": prefix, "base_url": base_url}

    with storage.transaction() as conn:
        created = insert_provider(conn, payload)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return created


def update_provider_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext,
    provider_id: str, fields: dict[str, Any],
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    if "base_url" in fields and fields["base_url"]:
        validate_outbound_url(fields["base_url"], resolve_dns=False)
    with storage.transaction() as conn:
        if not get_provider(conn, provider_id):
            raise NotFoundError(f"Không tìm thấy provider '{provider_id}'")
        updated = update_provider(conn, provider_id, fields)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return updated or {}


def toggle_provider_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, provider_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        prov = get_provider(conn, provider_id)
        if not prov:
            raise NotFoundError(f"Không tìm thấy provider '{provider_id}'")
        new_status = "paused" if prov["status"] == "active" else "active"
        updated = update_provider(conn, provider_id, {"status": new_status})
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return updated or {}


def delete_provider_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, provider_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        if not get_provider(conn, provider_id):
            raise NotFoundError(f"Không tìm thấy provider '{provider_id}'")
        legs = list_legs(conn, provider_id)
        if legs:
            raise ConflictError(f"Provider còn {len(legs)} leg — xóa hết leg trước")
        delete_provider(conn, provider_id)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"deleted_provider_id": provider_id}
