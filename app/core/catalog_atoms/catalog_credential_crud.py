"""[ATOM] core/catalog_atoms/catalog_credential_crud — Quản lý API Key & OAuth cho Leg, kèm reveal có audit.
CLI: nhctl key add|update|delete|test|reveal | Tool: none | Spec: UI-SPEC.md §12, COMPONENTS.md §R & §U (BR-04)
Tx: owner | Inputs: (StorageManager, SnapshotStore, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

import uuid
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, NotFoundError
from app.db.db_atoms.crypto_aead import (
    decrypt_secret,
    encrypt_secret,
    key_fingerprint,
    mask_secret_4_tail,
)
from app.db.db_atoms.repo_legs_and_credentials import (
    delete_credential,
    get_credential,
    get_leg,
    insert_credential,
    insert_key_reveal_log,
    list_key_reveal_logs,
)
from app.db.db_atoms.repo_providers_and_wallets import bump_catalog_revision
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.storage import StorageManager


def add_credential_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext,
    leg_id: str, cred_type: str, label: str, raw_secret: str, oauth_email: str = "",
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    if not raw_secret.strip():
        raise BadParamError("Giá trị secret/key không được để trống")
    with storage.transaction() as conn:
        if not get_leg(conn, leg_id):
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        cred_id = f"cred-{uuid.uuid4().hex[:8]}"
        masked = "" if cred_type == "oauth" else mask_secret_4_tail(raw_secret)
        created = insert_credential(
            conn,
            {
                "id": cred_id, "leg_id": leg_id, "cred_type": cred_type,
                "label": label.strip() or cred_id,
                "secret_ciphertext": encrypt_secret(raw_secret.strip()),
                "masked_value": masked,
                "key_fingerprint": key_fingerprint(raw_secret),
                "oauth_email": oauth_email.strip(),
            },
        )
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    created.pop("secret_ciphertext", None)
    created.pop("oauth_refresh_ciphertext", None)
    return created


def delete_credential_direct(
    storage: StorageManager, snapshot_store: SnapshotStore, ctx: InvocationContext, cred_id: str
) -> dict[str, Any]:
    require_permission(ctx, "catalog_mutate", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        if not get_credential(conn, cred_id):
            raise NotFoundError(f"Không tìm thấy credential '{cred_id}'")
        delete_credential(conn, cred_id)
        bump_catalog_revision(conn, ctx.actor_id)
        snap = build_snapshot_from_conn(conn)
    snapshot_store.publish_if_newer(snap)
    return {"deleted_cred_id": cred_id}


def reveal_credential_secret(
    storage: StorageManager, ctx: InvocationContext, cred_id: str, confirmed: bool
) -> dict[str, Any]:
    """Mở khóa xem API key đầy đủ (chỉ ui_admin, confirmed=True, cấm OAuth, ghi key_reveal_logs)."""
    require_permission(ctx, "reveal_key", require_csrf_for_ui=True)
    if not confirmed:
        raise BadParamError("Bắt buộc xác nhận (confirmed=true) trước khi xem API key")
    with storage.transaction() as conn:
        cred = get_credential(conn, cred_id)
        if not cred:
            raise NotFoundError(f"Không tìm thấy credential '{cred_id}'")
        if cred["cred_type"] != "api_key":
            raise BadParamError("Không bao giờ hiển thị OAuth token")
        plain = decrypt_secret(cred["secret_ciphertext"])
        insert_key_reveal_log(conn, cred_id, cred["leg_id"], ctx.actor_id)
    return {"cred_id": cred_id, "leg_id": cred["leg_id"], "secret": plain, "ttl_seconds": 30}


def get_reveal_history(storage: StorageManager, ctx: InvocationContext, limit: int = 50) -> list[dict[str, Any]]:
    require_permission(ctx, "reveal_key")
    with storage.read_conn() as conn:
        return list_key_reveal_logs(conn, limit=limit)
