"""[ATOM] L4b_http/http_antigravity — HTTP control-plane routes for Antigravity BYOM status, sync, and unsync
Layer: L4b_http
CLI: nhctl antigravity | Tool: none
Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_antigravity_settings import (
    ensure_antigravity_client,
    get_antigravity_settings,
    update_antigravity_settings,
)
from app.atoms.L2_domain.antigravity_surface_sync import (
    apply_antigravity_sync,
    get_antigravity_sync_status,
    remove_antigravity_sync,
)
from app.atoms.L4b_http.http_control_support import (
    audit_mutation,
    get_snapshot_store,
    no_store_json,
    require_control_ctx,
    run_ro,
    run_rw,
    to_http_error,
)
from app.config import get_settings

router = APIRouter(prefix="/api/antigravity")


@router.get("/status")
def antigravity_status(request: Request) -> JSONResponse:
    require_control_ctx(request, Permission.CATALOG_READ)
    cfg = get_settings()
    snap = get_snapshot_store(request).get_current_snapshot()
    ag_cfg = run_ro(request, get_antigravity_settings)
    status = get_antigravity_sync_status(snap, router_port=int(cfg.port), data_dir=cfg.data_dir)
    return no_store_json({"settings": ag_cfg, **status})


@router.post("/sync")
async def antigravity_sync(request: Request) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    cfg = get_settings()
    raw = await request.body()
    patch: dict[str, Any] = {}
    if raw.strip():
        try:
            body = await request.json()
        except Exception as exc:
            raise to_http_error(ValueError("Request body must be valid JSON")) from exc
        if not isinstance(body, dict):
            raise to_http_error(ValueError("Request body must be a JSON object"))
        patch = {
            k: body[k]
            for k in ("client_id", "unlock_orchestrator", "model_prefix", "ide_settings_path", "cli_settings_path")
            if k in body
        }

    def _prep(tx: Any) -> tuple[dict[str, Any], str]:
        ag = update_antigravity_settings(tx, patch) if patch else get_antigravity_settings(tx)
        cli_row = ensure_antigravity_client(tx, client_id=str(ag["client_id"]))
        return {**ag, "client_id": cli_row["id"]}, str(cli_row["token"])

    ag_cfg, client_token = run_rw(request, _prep, refresh=True, sse_event="routing_committed" if patch else None)
    snap = get_snapshot_store(request).get_current_snapshot()
    res = apply_antigravity_sync(snap, client_token=client_token, router_port=int(cfg.port), data_dir=cfg.data_dir)
    ag_cfg = run_rw(request, lambda tx: update_antigravity_settings(tx, {"enabled": True, "client_id": ag_cfg["client_id"]}), refresh=True)
    audit_mutation(request, ctx, "sync", "antigravity", str(ag_cfg["client_id"]), {"exported": len(res.get("exported_models") or [])})
    return no_store_json({"client_id": ag_cfg["client_id"], "settings": ag_cfg, **res})


@router.post("/unsync")
def antigravity_unsync(request: Request) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    cfg = get_settings()
    snap = get_snapshot_store(request).get_current_snapshot()
    res = remove_antigravity_sync(snap, router_port=int(cfg.port), data_dir=cfg.data_dir)
    audit_mutation(request, ctx, "unsync", "antigravity", snap.antigravity_settings.client_id, {"changed": res.get("settings_changed")})
    return no_store_json(res)
