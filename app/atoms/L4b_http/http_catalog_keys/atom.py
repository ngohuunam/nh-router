"""[ATOM] L4b_http/http_catalog_keys — HTTP endpoints for credential add, delete, reveal, and live test
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, leg_id/cred_id, JSON payload -> Outputs: dict, JSONResponse
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_catalog_clients as _repo
from app.atoms.L3_protocol_bridge.upstream_http_executor import probe_target_http
from app.atoms.L4b_http.http_catalog_probe import parse_probe_timeout
from app.atoms.L4b_http.http_health_sse import audit_mutation, require_control_ctx, run_ro, run_rw, to_http_error

router = APIRouter()


def _load_key_probe_ctx(rx: Any, cred_id: str) -> tuple[dict[str, Any], str, dict[str, Any]]:
    cr, secret = _repo.get_credential_secret_for_runtime(rx, cred_id)
    leg = _repo.get_leg(rx, cr["leg_id"], include_credentials=False)
    prov = _repo.get_provider(rx, leg["provider_id"])
    return cr, secret, prov


@router.post("/api/legs/{leg_id}/keys")
def post_leg_key(request: Request, leg_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    if src_id := str(body.get("copy_from_cred_id") or "").strip():
        lbl = str(body.get("label") or "").strip() or None
        res = run_rw(
            request,
            lambda tx: _repo.clone_leg_credential(tx, leg_id, src_id, label=lbl),
            sse_event="snapshot_reloaded",
        )
        audit_mutation(
            request, ctx, "clone_key", "key",
            str(res.get("cred_id") or res.get("id") or ""),
            {"leg_id": leg_id, "source_cred_id": src_id},
        )
        return res
    res = run_rw(request, lambda tx: _repo.add_leg_credential(tx, leg_id, body), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "add_key", "key", str(res.get("cred_id") or res.get("id") or ""), {"leg_id": leg_id})
    return res


@router.patch("/api/keys/{cred_id}")
def update_key(request: Request, cred_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    if not body:
        raise to_http_error(_repo.CatalogValidationError("Patch body cannot be empty"))
    res = run_rw(request, lambda tx: _repo.update_leg_credential(tx, cred_id, body), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "update_key", "key", cred_id, {"fields": sorted(body)})
    return {"ok": True, "credential": res}


@router.delete("/api/keys/{cred_id}")
def remove_key(request: Request, cred_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    run_rw(request, lambda tx: _repo.delete_leg_credential(tx, cred_id), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "delete_key", "key", cred_id)
    return {"ok": True, "deleted": True, "cred_id": cred_id}


@router.post("/api/keys/{cred_id}/reveal")
def post_reveal_key(
    request: Request,
    cred_id: str,
    body: dict[str, Any] = Body(default_factory=dict),
) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.KEY_REVEAL)
    secret = run_rw(
        request,
        lambda tx: _repo.reveal_api_key(tx, ctx, cred_id, confirmed=(body.get("confirmed") is True)),
        refresh=False,
    )
    audit_mutation(request, ctx, "reveal_key", "key", cred_id, {"confirmed": True})
    return JSONResponse({"cred_id": cred_id, "secret": secret}, headers={"Cache-Control": "no-store"})


@router.post("/api/keys/{cred_id}/test")
async def post_test_key(
    request: Request,
    cred_id: str,
    body: dict[str, Any] = Body(default_factory=dict),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.CATALOG_MUTATE)
    timeout_s = parse_probe_timeout(body)
    cr, secret, prov = run_ro(request, lambda rx: _load_key_probe_ctx(rx, cred_id))
    res = await probe_target_http(prov, secret, str(cr.get("cred_type") or "api_key"), timeout_s)
    tail: dict[str, Any] = (
        {"leg_id": cr["leg_id"], "models_count": res["models_count"]}
        if res["ok"]
        else {"error": res["error"]}
    )
    return {
        "cred_id": cred_id,
        "ok": res["ok"],
        "models": res["models"],
        "latency_ms": res["latency_ms"],
        **tail,
    }
