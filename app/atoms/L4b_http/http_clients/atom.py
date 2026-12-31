"""[ATOM] L4b_http/http_clients — HTTP endpoints for client CRUD, token rotation, and 24h usage stats
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, JSON payloads -> Outputs: dict
"""
from __future__ import annotations

from contextlib import suppress
from typing import Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogNotFoundError, CatalogValidationError, create_client, delete_client,
    get_client, list_clients, parse_catalog_bool, rotate_client_token, update_client,
)
from app.atoms.L1_persistence.repo_logs_metrics import query_dashboard_metrics
from app.atoms.L1_persistence.repo_routing_drafts import list_templates
from app.atoms.L1_persistence.ui_users_store import prune_client_owner
from app.atoms.L2_domain.client_continuity import continuity_summaries
from app.atoms.L4b_http.http_health_sse import (
    audit_mutation, get_snapshot_store, no_store_json, require_control_ctx, run_ro, run_rw, to_http_error,
)
from app.config import get_settings

router = APIRouter()


def _resolve_tpl_id(tx: Any, raw: Any) -> str:
    key = str(raw or "").strip()
    if not key:
        raise CatalogValidationError("text_tool_template is required")
    tpls = list_templates(tx)
    for t in tpls:
        if t.id == key:
            return t.id
    for t in tpls:
        if t.name == key:
            return t.id
    raise CatalogNotFoundError(f"Template not found: {key}")


@router.get("/api/clients")
def get_clients(request: Request) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENTS_READ_TOKENS)

    def _load(rx: Any) -> dict[str, Any]:
        rows = list_clients(rx, ctx)
        summaries = continuity_summaries(rx, get_snapshot_store(request).get_current_snapshot())
        by_cli = {r["client_id"]: r for r in query_dashboard_metrics(rx, 86400).get("by_client", [])}
        for row in rows:
            row["session_continuity"] = summaries[row["id"]]
            m = by_cli.get(row["id"])
            row["req_24h"] = int(m["requests"]) if m else 0
            row["cost_24h_vnd"] = float(m["cost_vnd"]) if m else 0.0
        return {"clients": rows}

    return no_store_json(run_ro(request, _load))


@router.post("/api/clients")
def post_client(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)

    def _create(tx: Any) -> dict[str, Any]:
        raw_tpl = body.get("text_tool_template") or body.get("template_id") or body.get("template")
        tpl_id = _resolve_tpl_id(tx, raw_tpl)
        return create_client(tx, {**body, "text_tool_template": tpl_id})

    res = run_rw(request, _create, sse_event="snapshot_reloaded")
    cid = str((res.get("client") or {}).get("id") or res.get("id") or "")
    audit_mutation(request, ctx, "create_client", "client", cid, {"name": body.get("name")})
    return no_store_json(res)


@router.patch("/api/clients/{client_id}")
def patch_client(request: Request, client_id: str, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    patch = {k: body[k] for k in ("enabled", "name", "unused_capabilities") if k in body}
    if not patch:
        raise to_http_error(CatalogValidationError("Patch body must contain enabled, name or unused_capabilities"))
    if "enabled" in patch:
        try:
            patch["enabled"] = parse_catalog_bool(patch["enabled"], "enabled")
        except CatalogValidationError as exc:
            raise to_http_error(exc) from exc

    def _upd(tx: Any) -> dict[str, Any]:
        update_client(tx, client_id, patch)
        return get_client(tx, client_id, ctx)

    res = run_rw(request, _upd, sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "update_client", "client", client_id, {"fields": sorted(patch)})
    return no_store_json(res)


@router.post("/api/clients/{client_id}/rotate-token")
def post_rotate_client_token(request: Request, client_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    res = run_rw(request, lambda tx: rotate_client_token(tx, client_id, new_token=body.get("new_token")), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "rotate_client_token", "client", client_id)
    return no_store_json(res)


@router.delete("/api/clients/{client_id}")
def remove_client(request: Request, client_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    run_rw(request, lambda tx: delete_client(tx, client_id), sse_event="snapshot_reloaded")
    ui_users_path = getattr(request.app.state, "ui_users_path", None) or get_settings().ui_users_path
    with suppress(OSError):
        prune_client_owner(ui_users_path, client_id)
    audit_mutation(request, ctx, "delete_client", "client", client_id)
    return {"ok": True, "deleted": True, "client_id": client_id}
