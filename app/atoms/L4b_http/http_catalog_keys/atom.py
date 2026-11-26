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
from app.atoms.L2_domain.error_script_custom_rules import reset_cred_failures
from app.atoms.L3_protocol_bridge.upstream_http_executor import probe_target_http
from app.atoms.L4b_http.http_catalog_probe import parse_probe_timeout
from app.atoms.L4b_http.http_catalog_validation import validate_key_patch_body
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
            request, lambda tx: _repo.clone_leg_credential(tx, leg_id, src_id, label=lbl), sse_event="snapshot_reloaded",
        )
        cid_new = str(res.get("cred_id") or res.get("id") or "")
        audit_mutation(request, ctx, "clone_key", "key", cid_new, {"leg_id": leg_id, "source_cred_id": src_id})
        return res
    res = run_rw(request, lambda tx: _repo.add_leg_credential(tx, leg_id, body), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "add_key", "key", str(res.get("cred_id") or res.get("id") or ""), {"leg_id": leg_id})
    return res


@router.patch("/api/keys/{cred_id}")
def update_key(request: Request, cred_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    try:
        patch = validate_key_patch_body(body)
    except _repo.CatalogValidationError as exc:
        raise to_http_error(exc) from exc
    res = run_rw(request, lambda tx: _repo.update_leg_credential(tx, cred_id, patch), sse_event="snapshot_reloaded")
    if patch.get("status") == "active":
        reset_cred_failures(cred_id)
    audit_mutation(request, ctx, "update_key", "key", cred_id, {"fields": sorted(patch)})
    return {"ok": True, "credential": res}


@router.delete("/api/keys/{cred_id}")
def remove_key(request: Request, cred_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    run_rw(request, lambda tx: _repo.delete_leg_credential(tx, cred_id), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "delete_key", "key", cred_id)
    return {"ok": True, "deleted": True, "cred_id": cred_id}


@router.post("/api/keys/{cred_id}/reveal")
def post_reveal_key(request: Request, cred_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.KEY_REVEAL)
    secret = run_rw(
        request, lambda tx: _repo.reveal_api_key(tx, ctx, cred_id, confirmed=(body.get("confirmed") is True)), refresh=False,
    )
    audit_mutation(request, ctx, "reveal_key", "key", cred_id, {"confirmed": True})
    return JSONResponse({"cred_id": cred_id, "secret": secret}, headers={"Cache-Control": "no-store"})


def _try_reactivate_after_probe(tx: Any, cred_id: str, prior_status: str) -> tuple[bool, str]:
    try:
        fresh, _ = _repo.get_credential_secret_for_runtime(tx, cred_id)
    except _repo.CatalogNotFoundError:
        return False, prior_status
    cur_st = str(fresh.get("status") or "active").strip().lower()
    if cur_st == "active":
        if str(fresh.get("last_error") or "").strip():
            _repo.update_credential_status(tx, cred_id, last_error="")
        return False, cur_st
    if cur_st == "disabled" and prior_status != "disabled":
        return False, cur_st
    _repo.update_leg_credential(tx, cred_id, {"status": "active"})
    return True, cur_st


@router.post("/api/keys/{cred_id}/test")
async def post_test_key(request: Request, cred_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    timeout_s = parse_probe_timeout(body)
    cr, secret, prov = run_ro(request, lambda rx: _load_key_probe_ctx(rx, cred_id))
    res = await probe_target_http(prov, secret, str(cr.get("cred_type") or "api_key"), timeout_s)
    prior_status = str(cr.get("status") or "active").strip().lower()
    prior_err = str(cr.get("last_error") or "").strip()
    reactivated, prev_st = (False, prior_status)
    if bool(res["ok"]):
        reset_cred_failures(cred_id)
    if bool(res["ok"]) and (prior_status != "active" or prior_err):
        reactivated, prev_st = run_rw(
            request, lambda tx: _try_reactivate_after_probe(tx, cred_id, prior_status), sse_event="snapshot_reloaded",
        )
        if reactivated:
            audit_mutation(request, ctx, "reactivate_key", "key", cred_id, {"via": "test", "previous_status": prev_st})
    tail: dict[str, Any] = {"leg_id": cr["leg_id"], "models_count": res["models_count"]} if res["ok"] else {"error": res["error"]}
    return {
        "cred_id": cred_id, "ok": res["ok"], "reactivated": reactivated,
        "models": res["models"], "latency_ms": res["latency_ms"], **tail,
    }
