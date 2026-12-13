"""[ATOM] L4b_http/http_client_continuity — Read, preview and publish client session continuity settings
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, client_id, JSON or revision -> Outputs: JSONResponse
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission
from app.atoms.L2_domain.client_continuity import get_continuity, preview_continuity, save_continuity
from app.atoms.L2_domain.continuity_policy import load_continuity_object
from app.atoms.L4b_http.http_health_sse import (
    audit_mutation, emit_sse_event, get_db_path, get_snapshot_store, no_store_json, require_control_ctx, run_ro, to_http_error,
)

router = APIRouter(prefix='/api/clients/{client_id}/session-continuity')


def _admin(request: Request) -> InvocationContext:
    return require_control_ctx(request, Permission.CLIENT_MUTATE)


async def _body(request: Request, ctx: InvocationContext = Depends(_admin)) -> dict:
    # Parse the original bytes after authentication so duplicate fields cannot be lost.
    try:
        return load_continuity_object(await request.body())
    except ValueError as exc:
        raise to_http_error(exc) from exc


@router.get('')
def get_client_continuity(request: Request, client_id: str) -> JSONResponse:
    require_control_ctx(request, Permission.CLIENTS_READ_MASKED)
    snapshot = get_snapshot_store(request).get_current_snapshot()
    return no_store_json(run_ro(request, lambda rx: get_continuity(rx, client_id, snapshot)))


@router.post('/preview')
def preview_client_continuity(request: Request, client_id: str, body: dict = Depends(_body)) -> JSONResponse:
    snapshot = get_snapshot_store(request).get_current_snapshot()
    return no_store_json(run_ro(request, lambda rx: preview_continuity(rx, client_id, body, snapshot)))


def _save(request: Request, client_id: str, body: dict, ctx: InvocationContext, action: str) -> JSONResponse:
    store = get_snapshot_store(request)
    try:
        result = save_continuity(get_db_path(request), client_id, body, store)
    except Exception as exc:
        raise to_http_error(exc) from exc
    audit_mutation(request, ctx, action, 'client', client_id, {'mode': result['mode'], 'runtime_synced': result['runtime_synced']})
    if result['runtime_synced']:
        snap = store.get_current_snapshot()
        emit_sse_event(request, 'snapshot_reloaded', {'routing_version': snap.version, 'catalog_revision': snap.catalog_rev})
    return no_store_json(result)


@router.put('')
def put_client_continuity(
    request: Request, client_id: str, ctx: InvocationContext = Depends(_admin), body: dict = Depends(_body),
) -> JSONResponse:
    return _save(request, client_id, body, ctx, 'set_client_continuity')


@router.delete('')
def reset_client_continuity(request: Request, client_id: str, ctx: InvocationContext = Depends(_admin)) -> JSONResponse:
    revisions = request.query_params.getlist('revision')
    if len(revisions) != 1:
        raise HTTPException(status_code=400, detail='Cần đúng một tham số revision.')
    body = {'mode': 'inherit', 'revision': revisions[0]}
    return _save(request, client_id, body, ctx, 'reset_client_continuity')
