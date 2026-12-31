"""[ATOM] L4b_http/http_catalog_key_order — HTTP đổi thứ tự gọi key của một leg
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, leg_id, JSON {cred_ids} -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_catalog_cred_order import reorder_leg_credentials
from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L4b_http.http_health_sse import audit_mutation, require_control_ctx, run_rw

router = APIRouter()


@router.post("/api/legs/{leg_id}/keys/reorder")
def post_key_order(request: Request, leg_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)

    def apply_reorder(tx: Any) -> list[dict[str, Any]]:
        raw_ids = body.get("cred_ids")
        if not isinstance(raw_ids, list) or any(not isinstance(item, str) for item in raw_ids):
            raise CatalogValidationError("cred_ids must be an array of credential ids")
        return reorder_leg_credentials(tx, leg_id, raw_ids)

    credentials = run_rw(request, apply_reorder, sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "reorder_keys", "key", leg_id, {"cred_ids": body.get("cred_ids", [])})
    return {"ok": True, "leg_id": leg_id, "credentials": credentials}
