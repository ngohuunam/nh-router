"""[ATOM] core/catalog_atoms/catalog_leg_crud — Thêm/sửa/toggle/xóa Leg trực tiếp vào catalog.
CLI: nhctl leg add|update|toggle|delete | Tool: none | Spec: UI-SPEC.md §12, §13.2 (BR-07)
Tx: owner | Inputs: (StorageManager, SnapshotStore, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError
from app.core.error_atoms.error_presets_and_validator import get_preset_script
from app.db.db_atoms.repo_drafts_and_versions import list_open_drafts
from app.db.db_atoms.repo_legs_and_credentials import (
    delete_leg,
    get_leg,
    insert_leg,
    list_legs,
    update_leg_fields,
)
from app.db.db_atoms.repo_providers_and_wallets import bump_catalog_revision, get_provider
from app.db.db_atoms.repo_templates_and_clients import find_templates_using_leg
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.storage import StorageManager


def _next_leg_id(conn: Any, provider: dict[str, Any]) -> str:
    prefix = provider["prefix"].upper()
    existing = {l["id"] for l in list_legs(conn, provider["id"])}
    idx = 1
    while f"{prefix}-{idx}" in existing:
        idx += 1
    return f"{prefix}-{idx}"


def create_leg_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, data: dict[str, Any]
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    provider_id = data.get("provider_id") or ""
    model_id = (data.get("model_id") or "").strip()
    if not provider_id or not model_id:
        raise BadParamError("provider_id và model_id là bắt buộc")

    with storage.transaction() as conn:
        prov = get_provider(conn, provider_id)
        if not prov:
            raise NotFoundError(f"Không tìm thấy provider '{provider_id}'")
        leg_id = data.get("id") or _next_leg_id(conn, prov)
        preset = data.get("error_script_preset", "standard")
        payload = {
            **data,
            "id": leg_id,
            "name": (data.get("name") or leg_id).strip(),
            "model_id": model_id,
            "catalog_capabilities": data.get(
                "catalog_capabilities",
                {"TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"},
                 "VISION": {"supported": False, "mode": "block"}, "IMAGE": {"supported": False, "mode": "block"},
                 "VIDEO": {"supported": False, "mode": "block"}},
            ),
            "error_script_preset": preset,
            "error_script": data.get("error_script") or get_preset_script(preset),
        }
        created = insert_leg(conn, payload)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return created


def update_leg_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext,
    leg_id: str, fields: dict[str, Any],
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        if not get_leg(conn, leg_id):
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        updated = update_leg_fields(conn, leg_id, fields)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return updated or {}


def toggle_leg_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, leg_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        leg = get_leg(conn, leg_id)
        if not leg:
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        updated = update_leg_fields(conn, leg_id, {"enabled": not bool(leg["enabled"])})
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return updated or {}


def delete_leg_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, leg_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        if not get_leg(conn, leg_id):
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        used_in = find_templates_using_leg(conn, leg_id)
        if used_in:
            desc = ", ".join(f"dây '{t['name']}' vị trí {t['position'] + 1}" for t in used_in)
            raise ConflictError(f"Đang ở {desc} — gỡ khỏi dây trước")
        for drf in list_open_drafts(conn):
            if any(leg_id in t.get("leg_ids", []) for t in drf["state"].get("templates", [])):
                raise ConflictError(f"Leg '{leg_id}' đang được dùng trong bản nháp '{drf['draft_id']}' — hủy hoặc gỡ khỏi nháp trước")
        delete_leg(conn, leg_id)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"deleted_leg_id": leg_id}
