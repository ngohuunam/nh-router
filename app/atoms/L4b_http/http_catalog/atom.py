"""[ATOM] L4b_http/http_catalog — HTTP endpoints for catalog read and provider CRUD
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, JSON payloads -> Outputs: dict
"""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_catalog_clients as _repo
from app.atoms.L2_domain.stream_migration import provider_stream_notice
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator
from app.atoms.L4b_http.http_catalog_keys import router as keys_router
from app.atoms.L4b_http.http_catalog_key_order import router as key_order_router
from app.atoms.L4b_http.http_catalog_legs import non_empty_patch, router as legs_router
from app.atoms.L4b_http.http_catalog_model_check import router as model_check_router
from app.atoms.L4b_http.http_catalog_probe import router as probe_router
from app.atoms.L4b_http.http_health_sse import audit_mutation, require_control_ctx, run_ro, run_rw

router = APIRouter()
router.include_router(probe_router)
router.include_router(legs_router)
router.include_router(keys_router)
router.include_router(key_order_router)
router.include_router(model_check_router)


@router.get("/api/routing/catalog")
def get_routing_catalog(request: Request) -> dict[str, Any]:
    require_control_ctx(request, Permission.CATALOG_READ)
    return run_ro(request, _repo.list_catalog)


@router.post("/api/providers")
def post_provider(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    if not str(body.get("prefix") or "").strip():
        body["prefix"] = re.sub(r"[^A-Za-z0-9]+", "", str(body.get("name") or "")).upper()[:3] or "P"
    res = run_rw(
        request,
        lambda tx: _repo.create_provider(tx, body, caps_validator=make_catalog_caps_validator()),
        sse_event="snapshot_reloaded",
    )
    audit_mutation(request, ctx, "create_provider", "provider", str(res.get("id") or ""))
    return provider_stream_notice(res)


@router.patch("/api/providers/{provider_id}")
def patch_provider(request: Request, provider_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    res = run_rw(
        request,
        lambda tx: _repo.update_provider(tx, provider_id, non_empty_patch(body), caps_validator=make_catalog_caps_validator()),
        sse_event="snapshot_reloaded",
    )
    audit_mutation(request, ctx, "update_provider", "provider", provider_id, {"fields": sorted(body)})
    return provider_stream_notice(res)


@router.delete("/api/providers/{provider_id}")
def remove_provider(request: Request, provider_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    run_rw(request, lambda tx: _repo.delete_provider(tx, provider_id), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "delete_provider", "provider", provider_id)
    return {"ok": True, "deleted": True, "provider_id": provider_id}
