"""[ATOM] L4b_http/http_proxy — Data-plane HTTP proxy endpoints for 4x4 LLM bridging, media passthrough, and /v1/models
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, client token, JSON payload -> Outputs: JSONResponse, StreamingResponse
"""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from app.atoms.L0_foundation.crypto_aead import CryptoError
from app.atoms.L0_foundation.log_correlation import sanitize_trace_id
from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError
from app.atoms.L1_persistence.sqlite_tx import SqliteTxError
from app.atoms.L3_protocol_bridge.log_event_pipeline import record_http_rejection
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L4b_http.http_health_sse import diag_db_path, get_db_path, get_snapshot_store, get_sse_hub
from app.atoms.L4b_http.http_proxy_auth import (
    _AUTH_HDRS_BYTES, ClosingStreamingResponse, ProxyAuthError, authenticate_proxy_client,
    build_proxy_resp_headers, err_json_response, reject_json_const,
)
from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge
from app.config import get_settings

LOGGER = logging.getLogger(__name__)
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
        authenticate_proxy_client(request, snap, require_enabled=True)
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
    return {"object": "list", "data": data}


@router.post("/v1/chat/completions")
@router.post("/v1/messages")
@router.post("/v1/responses")
@router.post("/v1beta/models/{model:path}:generateContent")
@router.post("/v1beta/models/{model:path}:streamGenerateContent")
@router.post("/v1/images/generations")
@router.post("/v1/videos/generations")
async def proxy_post(request: Request, model: str | None = None) -> Any:  # noqa: ARG001
    snap, hub, max_bytes = get_snapshot_store(request).get_current_snapshot(), get_sse_hub(request), get_settings().max_body_size_bytes
    try:
        cli = authenticate_proxy_client(request, snap, require_enabled=False)
    except ProxyAuthError as exc:
        return _reject(request, exc.status_code, str(exc), exc.code, "NH_HTTP_AUTH_REJECTED")
    except ControlPlanePermissionError as exc:
        return _reject(request, 403, str(exc), "permission_denied", "NH_HTTP_AUTH_REJECTED")
    if (cl_hdr := request.headers.get("content-length")) and cl_hdr.isdigit() and int(cl_hdr) > max_bytes:
        return _reject(request, 413, "Request body exceeds max_body_size_bytes", "payload_too_large", "NH_HTTP_BODY_TOO_LARGE")
    chunks, total_bytes = bytearray(), 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            return _reject(request, 413, "Request body exceeds max_body_size_bytes", "payload_too_large", "NH_HTTP_BODY_TOO_LARGE")
        chunks.extend(chunk)
    try:
        payload = json.loads(bytes(chunks), parse_constant=reject_json_const)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return _reject(request, 400, "Invalid JSON request body", "invalid_json", "NH_HTTP_INVALID_JSON")
    if not isinstance(payload, dict):
        return _reject(request, 400, "JSON request body must be an object", "invalid_json", "NH_HTTP_INVALID_JSON")
    req_id = f"req-{uuid.uuid4().hex}"
    trc_id = sanitize_trace_id(request.headers.get("x-trace-id"), fallback_request_id=req_id)
    err_hdrs = {"x-request-id": req_id, "x-trace-id": trc_id}
    inbound_hdrs = Headers(raw=[(k, v) for k, v in request.headers.raw if k.lower() not in _AUTH_HDRS_BYTES])
    monitor = bool(json.loads(get_settings().stream_recovery_policies_json))
    try:
        res = await await_proxy_bridge(request, bridge_proxy_request(
            endpoint_path=request.url.path, headers=inbound_hdrs, payload=payload, client=cli, snapshot=snap,
            request_id=req_id, db_path=get_db_path(request), snapshot_store=get_snapshot_store(request),
            on_request_logged=lambda ev: hub.broadcast(str(ev.get("event") or "request_logged"), ev.get("data")),
        ), monitor=monitor)
    except SqliteTxError:
        return err_json_response(503, "Database temporarily unavailable", "service_unavailable", headers=err_hdrs)
    except CryptoError as exc:
        LOGGER.exception("Proxy crypto error request_id=%s: %s", req_id, type(exc).__name__)
        return err_json_response(500, "Internal server error", "internal_error", headers=err_hdrs)
    except Exception:
        LOGGER.exception("Unhandled proxy error request_id=%s", req_id)
        return err_json_response(500, "Internal server error", "internal_error", headers=err_hdrs)
    hdrs = {**build_proxy_resp_headers(res.headers, req_id, sse=res.is_stream), "x-trace-id": trc_id}
    if not res.ok:
        err_body = res.body or {"error": {"message": "Proxy request failed", "code": res.outcome_category or "proxy_error"}}
        return JSONResponse(err_body, status_code=res.status_code, headers=hdrs)
    if res.is_stream:
        stream_src: Any = res.stream_iter if res.stream_iter is not None else res.chunks
        return ClosingStreamingResponse(
            stream_src, status_code=res.status_code, media_type="text/event-stream", headers=hdrs,
        )
    return JSONResponse(res.body if res.body is not None else {}, status_code=res.status_code, headers=hdrs)
