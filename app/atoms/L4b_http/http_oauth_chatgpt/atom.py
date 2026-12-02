"""[ATOM] L4b_http/http_oauth_chatgpt — HTTP control-plane routes for ChatGPT Codex OAuth and usage/models
Layer: L4b_http
CLI: nhctl oauth chatgpt | Tool: none
Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Query, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.codex_oauth_flow import get_codex_oauth_manager, import_codex_auth_file
from app.atoms.L3_protocol_bridge.codex_quota_client import fetch_codex_models, fetch_codex_usage
from app.atoms.L3_protocol_bridge.codex_token_refresh import load_and_refresh_codex_cred, save_codex_oauth_credential
from app.atoms.L4b_http.http_control_support import (
    audit_mutation, get_db_path, get_snapshot_store, no_store_json, require_control_ctx, run_ro, run_rw, to_http_error,
)

router = APIRouter(prefix="/api/oauth/chatgpt")


@router.post("/start")
def oauth_start(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    leg_id = str(body.get("leg_id") or "").strip()
    if not leg_id:
        raise to_http_error(ValueError("leg_id is required"))
    run_ro(request, lambda rx: get_leg(rx, leg_id, include_credentials=False))
    db_path = get_db_path(request)
    store = get_snapshot_store(request)

    def _on_complete(toks: dict[str, Any]) -> str:
        with transaction(db_path) as tx:
            cr = save_codex_oauth_credential(tx, leg_id, toks)
        store.refresh_snapshot_from_db(db_path, force=True)
        return str(cr["id"])

    try:
        st = get_codex_oauth_manager().start(leg_id, bind_server=bool(body.get("bind_server", True)), on_complete=_on_complete)
    except (RuntimeError, OSError) as exc:
        raise to_http_error(ValueError(str(exc))) from exc
    audit_mutation(request, ctx, "oauth_start", "leg", leg_id)
    return no_store_json(st)


@router.get("/status")
def oauth_status(request: Request) -> JSONResponse:
    require_control_ctx(request, Permission.CATALOG_READ)
    return no_store_json(get_codex_oauth_manager().status())


@router.post("/cancel")
def oauth_cancel(request: Request) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    st = get_codex_oauth_manager().cancel()
    audit_mutation(request, ctx, "oauth_cancel", "oauth", "chatgpt")
    return no_store_json(st)


@router.post("/import-codex")
def oauth_import_codex(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    leg_id = str(body.get("leg_id") or "").strip()
    if not leg_id:
        raise to_http_error(ValueError("leg_id is required"))
    raw_path = str(body.get("path") or "").strip()
    label = str(body.get("label") or "")
    try:
        parsed = import_codex_auth_file(Path(raw_path) if raw_path else None)
    except (OSError, ValueError) as exc:
        raise to_http_error(ValueError(str(exc))) from exc
    cred = run_rw(request, lambda tx: save_codex_oauth_credential(tx, leg_id, parsed, label=label), sse_event="routing_committed")
    audit_mutation(request, ctx, "import_codex", "leg", leg_id, {"cred_id": cred["id"]})
    return no_store_json({
        "credential": cred, "account_id": parsed["account_id"], "plan_type": parsed["plan_type"], "email": parsed["email"],
    })


@router.get("/usage")
def oauth_usage(request: Request, cred_id: str = Query(...), force: bool = Query(default=False)) -> JSONResponse:
    require_control_ctx(request, Permission.CATALOG_READ)
    try:
        acc, acct = load_and_refresh_codex_cred(get_db_path(request), cred_id, snapshot_store=get_snapshot_store(request))
        usage = fetch_codex_usage(acc, acct, cache_key=cred_id, force=force)
    except Exception as exc:
        raise to_http_error(exc) from exc
    return no_store_json({"cred_id": cred_id, "usage": usage})


@router.get("/models")
def oauth_models(request: Request, cred_id: str = Query(...), force: bool = Query(default=False)) -> JSONResponse:
    require_control_ctx(request, Permission.CATALOG_READ)
    try:
        acc, acct = load_and_refresh_codex_cred(get_db_path(request), cred_id, snapshot_store=get_snapshot_store(request))
        models = fetch_codex_models(acc, acct, cache_key=cred_id, force=force)
    except Exception as exc:
        raise to_http_error(exc) from exc
    return no_store_json({"cred_id": cred_id, "models": models})
