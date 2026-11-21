"""Thin Data Plane Proxy API Adapter (<= 120 lines)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.adapters.upstream import (
    active_stream_count,
    prepare_execution_plan,
    run_upstream_non_stream,
    run_upstream_stream,
)
from app.core.routing_engine import (
    authenticate_client_token,
    build_request_profile,
    ensure_snapshot,
    resolve_client_protocol,
)

router = APIRouter(tags=["proxy"])


def _auth_and_plan(request: Request, endpoint_path: str, payload: dict[str, Any]) -> tuple[dict[str, Any], Any, dict[str, Any], str]:
    st = request.app.state.storage
    ss = request.app.state.snapshot_store
    snap = ensure_snapshot(ss, st)
    raw_tok = request.headers.get("authorization") or request.headers.get("x-api-key")
    client = authenticate_client_token(snap, raw_tok)
    if not client:
        raise HTTPException(status_code=401, detail="Invalid or disabled client token")
    profile = build_request_profile(endpoint_path, payload)
    plan = prepare_execution_plan(snap, st, str(client["id"]), profile)
    client_proto = resolve_client_protocol(endpoint_path)
    return client, profile, plan, client_proto


async def _handle_chat_or_messages(request: Request, endpoint_path: str) -> Any:
    payload = await request.json()
    client, profile, plan, client_proto = _auth_and_plan(request, endpoint_path, payload)
    st = request.app.state.storage
    headers = dict(request.headers)
    if payload.get("stream"):
        max_streams = request.app.state.settings.stream_max_concurrency
        gen = run_upstream_stream(
            st, plan=plan, profile=profile, client_id=str(client["id"]),
            client_protocol=client_proto, payload=payload, headers=headers,
            max_concurrent_streams=max_streams,
        )
        return StreamingResponse(gen, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
    code, body = await run_upstream_non_stream(
        st, plan=plan, profile=profile, client_id=str(client["id"]),
        client_protocol=client_proto, payload=payload, headers=headers,
    )
    return JSONResponse(status_code=code, content=body)


@router.post("/v1/chat/completions")
async def proxy_chat_completions(request: Request) -> Any:
    return await _handle_chat_or_messages(request, "/v1/chat/completions")


@router.post("/v1/messages")
async def proxy_anthropic_messages(request: Request) -> Any:
    return await _handle_chat_or_messages(request, "/v1/messages")


@router.post("/v1/responses")
async def proxy_responses(request: Request) -> Any:
    return await _handle_chat_or_messages(request, "/v1/responses")


@router.post("/v1/images/generations")
@router.post("/v1/embeddings")
async def proxy_media_or_embeddings(request: Request) -> Any:
    payload = await request.json()
    ep = request.url.path
    client, profile, plan, client_proto = _auth_and_plan(request, ep, payload)
    code, body = await run_upstream_non_stream(
        request.app.state.storage, plan=plan, profile=profile,
        client_id=str(client["id"]), client_protocol=client_proto, payload=payload,
    )
    return JSONResponse(status_code=code, content=body)


@router.get("/v1/models")
async def list_router_models(request: Request) -> dict[str, Any]:
    snap = ensure_snapshot(request.app.state.snapshot_store, request.app.state.storage)
    models = sorted({str(leg.get("model_id") or "") for leg in snap.legs.values() if leg.get("model_id")})
    return {"object": "list", "data": [{"id": m, "object": "model"} for m in models], "active_streams": active_stream_count()}
