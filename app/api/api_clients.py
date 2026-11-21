"""Thin Clients API Adapter (<= 120 lines)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request

from app.api.deps import build_ctx, run_guarded
from app.core.catalog_atoms import catalog_client_crud

router = APIRouter(tags=["clients"])


@router.get("/api/clients")
async def api_list_clients(request: Request) -> dict[str, Any]:
    ctx = build_ctx(request)
    clients = run_guarded(lambda: catalog_client_crud.list_clients_for_admin(request.app.state.storage, ctx))
    return {"clients": clients}


@router.post("/api/clients")
async def api_create_client(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_client_crud.create_client_direct(
        request.app.state.storage, request.app.state.snapshot_store, ctx,
        str(body.get("name") or ""), str(body.get("text_tool_template") or "tpl-chuan"),
        body.get("assignments"),
    ))


@router.patch("/api/clients/{client_id}")
async def api_update_client(request: Request, client_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_client_crud.update_client_direct(
        request.app.state.storage, request.app.state.snapshot_store, ctx, client_id, body
    ))


@router.post("/api/clients/{client_id}/rotate-token")
async def api_rotate_client_token(request: Request, client_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_client_crud.rotate_client_token_direct(
        request.app.state.storage, request.app.state.snapshot_store, ctx, client_id
    ))


@router.delete("/api/clients/{client_id}")
async def api_delete_client(request: Request, client_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_client_crud.delete_client_direct(
        request.app.state.storage, request.app.state.snapshot_store, ctx, client_id
    ))
