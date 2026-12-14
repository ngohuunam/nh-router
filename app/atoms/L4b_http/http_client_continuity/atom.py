"""[ATOM] L4b_http/http_client_continuity — Read, preview and publish client session continuity settings
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, client_id, JSON or revision -> Outputs: JSONResponse
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission
from app.atoms.L2_domain.client_continuity import get_continuity, preview_continuity, rollback_body, save_continuity
from app.atoms.L2_domain.continuity_policy import load_continuity_object
from app.atoms.L4b_http.http_health_sse import (
    audit_mutation, emit_sse_event, get_db_path, get_snapshot_store, no_store_json, require_control_ctx, run_ro, to_http_error,
)

router = APIRouter(prefix='/api/clients/{client_id}/session-continuity')


def _admin(request: Request) -> InvocationContext:
    return require_control_ctx(request, Permission.CLIENT_MUTATE)


async def _body(request: Request, client_id: str, ctx: InvocationContext = Depends(_admin)) -> tuple[dict, dict]:
    # Parse the original bytes after authentication so duplicate fields cannot be lost.
    try:
        body = load_continuity_object(await request.body())
        if 'migrate_stream' in body:
            if body.pop('migrate_stream') is not True or ('catalog_revision' in body and type(body['catalog_revision']) is not int):
                raise ValueError('Cần migrate_stream=true và catalog_revision dạng số nguyên khi lưu.')
            revision = body.pop('catalog_revision', None)
            return body, dict(migrate=True, catalog_revision=revision)
        if 'restore' in body:
            if body.keys() - {'restore', 'revision'} or (request.method == 'PUT' and 'revision' not in body):
                raise ValueError('Khi hoàn tác chỉ gửi restore và revision hiện tại.')
            if 'revision' in body and not isinstance(body['revision'], str):
                raise ValueError('Cần revision dạng chuỗi.')
            return rollback_body(client_id, body['restore'], body.get('revision')), dict(restore=True)
        return body, {}
    except Exception as exc:
        raise to_http_error(exc) from exc


@router.get('')
def get_client_continuity(request: Request, client_id: str) -> JSONResponse:
    require_control_ctx(request, Permission.CLIENTS_READ_MASKED)
    snapshot = get_snapshot_store(request).get_current_snapshot()
    return no_store_json(run_ro(request, lambda rx: get_continuity(rx, client_id, snapshot)))


@router.post('/preview')
def preview_client_continuity(request: Request, client_id: str, payload: tuple = Depends(_body)) -> JSONResponse:
    snapshot = get_snapshot_store(request).get_current_snapshot()
    body, options = payload
    return no_store_json(run_ro(request, lambda rx: preview_continuity(rx, client_id, body, snapshot, compare=True, **options)))


def _save(request: Request, client_id: str, body: dict, ctx: InvocationContext, action: str, **options) -> JSONResponse:
    store = get_snapshot_store(request)
    try:
        result = save_continuity(get_db_path(request), client_id, body, store, receipt=True, **options)
    except Exception as exc:
        raise to_http_error(exc) from exc
    result['persisted'] = result.get('changed', True)
    if not result['persisted']:
        return no_store_json(result)
    audit_mutation(request, ctx, action, 'client', client_id, {'mode': result['mode'], 'runtime_synced': result['runtime_synced']})
    if result['runtime_synced']:
        snap = store.get_current_snapshot()
        emit_sse_event(request, 'snapshot_reloaded', {'routing_version': snap.version, 'catalog_revision': snap.catalog_rev})
    return no_store_json(result)


@router.put('')
def put_client_continuity(
    request: Request, client_id: str, ctx: InvocationContext = Depends(_admin), payload: tuple = Depends(_body),
) -> JSONResponse:
    body, options = payload
    return _save(request, client_id, body, ctx, 'set_client_continuity', **options)


@router.delete('')
def reset_client_continuity(request: Request, client_id: str, ctx: InvocationContext = Depends(_admin)) -> JSONResponse:
    revisions = request.query_params.getlist('revision')
    if len(revisions) != 1:
        raise HTTPException(status_code=400, detail='Cần đúng một tham số revision.')
    body = {'mode': 'inherit', 'revision': revisions[0]}
    return _save(request, client_id, body, ctx, 'reset_client_continuity')
