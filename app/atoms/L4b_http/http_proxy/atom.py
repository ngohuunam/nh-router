"""[ATOM] L4b_http/http_proxy — Data-plane HTTP proxy endpoints for 4x4 LLM bridging, media passthrough, and /v1/models
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, client token, JSON payload -> Outputs: JSONResponse, StreamingResponse
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from app.atoms.L0_foundation.log_correlation import sanitize_trace_id
from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError
from app.atoms.L2_domain.route_policy import iter_route_model_aliases
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.log_event_pipeline import record_http_rejection
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L3_protocol_bridge.stream_log_flusher import BridgedResponse
from app.atoms.L4b_http.http_health_sse import diag_db_path, get_db_path, get_snapshot_store, get_sse_hub
from app.atoms.L4b_http.http_proxy_auth import (
    _AUTH_HDRS_BYTES, ProxyAuthError, authenticate_proxy_client, err_json_response, reject_json_const,
)
from app.atoms.L4b_http.http_proxy_heartbeat import HeartbeatResponse
from app.atoms.L4b_http.http_proxy_response import bridge_failure, proxy_response, read_proxy_body, stream_protocol
from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge
from app.atoms.L4b_http.http_singleflight import singleflight
from app.config import get_settings

_LOCAL_HEADERS = _AUTH_HDRS_BYTES | {b'idempotency-key', b'x-nh-idempotency-key', b'x-nh-singleflight'}
router = APIRouter()


def _reject(request: Request, status: int, msg: str, code: str, ev_code: str) -> JSONResponse:
    trc = sanitize_trace_id(request.headers.get("x-trace-id")) if request.headers.get("x-trace-id") else ""
    record_http_rejection(
        db_path=diag_db_path(request), status_code=status, event_code=ev_code, source="http_proxy",
        message=msg, trace_id=trc, path=getattr(getattr(request, "url", None), "path", ""), method=getattr(request, "method", ""),
    )
    return err_json_response(status, msg, code)

@router.get("/v1/models")
def list_models(request: Request) -> Any:
    snap = get_snapshot_store(request).get_current_snapshot()
    try:
        cli = authenticate_proxy_client(request, snap, require_enabled=True)
    except ProxyAuthError as exc:
        return _reject(request, exc.status_code, str(exc), exc.code, "NH_HTTP_AUTH_REJECTED")
    except ControlPlanePermissionError as exc:
        return _reject(request, 403, str(exc), "permission_denied", "NH_HTTP_AUTH_REJECTED")
    data: list[dict[str, Any]] = []
    seen: set[str] = set()
    for lg in snap.legs_by_id.values():
        prov = snap.providers_by_id.get(lg.provider_id)
        if lg.enabled and prov is not None and prov.status == "active" and lg.model_id and lg.model_id not in seen:
            seen.add(lg.model_id)
            data.append({"id": lg.model_id, "object": "model", "created": int(snap.built_at), "owned_by": prov.name or prov.id})
    for alias in iter_route_model_aliases(snap.route_policies, cli.id, snap.templates_by_id):
        if alias.casefold() not in {mid.casefold() for mid in seen}:
            seen.add(alias)
            data.append({"id": alias, "object": "model", "created": int(snap.built_at), "owned_by": "nh-router"})
    return {"object": "list", "data": data}

@router.post("/v1/chat/completions")
@router.post("/v1/messages")
@router.post("/v1/responses")
@router.post("/v1beta/models/{model:path}:generateContent")
@router.post("/v1beta/models/{model:path}:streamGenerateContent")
@router.post("/v1/images/generations")
@router.post("/v1/videos/generations")
async def proxy_post(request: Request, model: str | None = None) -> Any:  # noqa: ARG001
    started = time.monotonic()
    snap, hub, max_bytes = get_snapshot_store(request).get_current_snapshot(), get_sse_hub(request), get_settings().max_body_size_bytes
    try:
        cli = authenticate_proxy_client(request, snap, require_enabled=False)
    except ProxyAuthError as exc:
        return _reject(request, exc.status_code, str(exc), exc.code, "NH_HTTP_AUTH_REJECTED")
    except ControlPlanePermissionError as exc:
        return _reject(request, 403, str(exc), "permission_denied", "NH_HTTP_AUTH_REJECTED")
    budget = RequestBudget.for_client(cli.id, started, snapshot=snap)
    try:
        chunks = await read_proxy_body(request, max_bytes, budget)
    except TimeoutError:
        return _reject(request, 408, 'Request body timed out', 'request_timeout', 'NH_HTTP_BODY_TIMEOUT')
    if chunks is None:
        return _reject(request, 413, "Request body exceeds max_body_size_bytes", "payload_too_large", "NH_HTTP_BODY_TOO_LARGE")
    try:
        payload = json.loads(bytes(chunks), parse_constant=reject_json_const)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return _reject(request, 400, "Invalid JSON request body", "invalid_json", "NH_HTTP_INVALID_JSON")
    if not isinstance(payload, dict):
        return _reject(request, 400, "JSON request body must be an object", "invalid_json", "NH_HTTP_INVALID_JSON")
    req_id = f"req-{uuid.uuid4().hex}"
    trc_id = sanitize_trace_id(request.headers.get("x-trace-id"), fallback_request_id=req_id)
    err_hdrs = {"x-request-id": req_id, "x-trace-id": trc_id}
    inbound_hdrs = Headers(raw=[(k, v) for k, v in request.headers.raw if k.lower() not in _LOCAL_HEADERS])
    proto = stream_protocol(request.url.path, payload)

    async def operation() -> BridgedResponse:
        try:
            return await bridge_proxy_request(
                endpoint_path=request.url.path, headers=inbound_hdrs, payload=payload, client=cli, snapshot=snap,
                request_id=req_id, db_path=get_db_path(request), snapshot_store=get_snapshot_store(request), continuity=budget,
                on_request_logged=lambda ev: hub.broadcast(str(ev.get('event') or 'request_logged'), ev.get('data')),
            )
        except Exception as exc:
            return bridge_failure(exc, req_id)

    async def dispatch() -> Any:
        if proto and cli.enabled and budget.policy.heartbeat_s > 0:
            return HeartbeatResponse(operation, proto, err_hdrs, budget)
        res = await await_proxy_bridge(request, operation(), on_disconnect=budget.disconnect)
        return proxy_response(res, err_hdrs, budget)

    return await singleflight(request, cli, snap, chunks, bool(proto), err_hdrs, dispatch, remaining=budget.remaining())
