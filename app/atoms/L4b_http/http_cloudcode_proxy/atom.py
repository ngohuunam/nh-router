"""[ATOM] L4b_http/http_cloudcode_proxy — CloudCode/AICode proxy routes and local Gemini countTokens/models endpoints
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse | Response | ClosingStreamingResponse
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError
from app.atoms.L3_protocol_bridge.client_model_catalog import ClientModelCatalogError, list_client_models
from app.atoms.L3_protocol_bridge.cloudcode_catalog_injector import estimate_gemini_count_tokens
from app.atoms.L3_protocol_bridge.cloudcode_proxy_upstream import get_cloudcode_upstream_client
from app.atoms.L4b_http.http_health_sse import get_snapshot_store
from app.atoms.L4b_http.http_proxy_auth import (
    ClosingStreamingResponse, ProxyAuthError, authenticate_proxy_client, err_json_response, reject_json_const,
)

router = APIRouter()


@router.get("/v1beta/models")
@router.get("/v1beta/models/")
async def list_gemini_models(request: Request) -> JSONResponse:
    snap = get_snapshot_store(request).get_current_snapshot()
    try:
        cli = authenticate_proxy_client(request, snap, require_enabled=True)
        data = await list_client_models(snap, cli)
    except ProxyAuthError as exc:
        return err_json_response(exc.status_code, str(exc), exc.code)
    except ControlPlanePermissionError as exc:
        return err_json_response(403, str(exc), "permission_denied")
    except ClientModelCatalogError as exc:
        return err_json_response(exc.status_code, str(exc), exc.code)
    return JSONResponse({"models": [
        {"name": f"models/{item['id']}", "supportedGenerationMethods": ["generateContent", "streamGenerateContent", "countTokens"]}
        for item in data
    ]})


@router.post("/v1beta/models/{model:path}:countTokens")
async def count_gemini_tokens(request: Request, model: str) -> JSONResponse:  # noqa: ARG001
    snap = get_snapshot_store(request).get_current_snapshot()
    try:
        authenticate_proxy_client(request, snap, require_enabled=True)
    except ProxyAuthError as exc:
        return err_json_response(exc.status_code, str(exc), exc.code)
    raw = await request.body()
    try:
        payload = json.loads(raw, parse_constant=reject_json_const) if raw else {}
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return err_json_response(400, "Invalid Gemini JSON request body", "invalid_json")
    if not isinstance(payload, dict):
        return err_json_response(400, "JSON request body must be an object", "invalid_json")
    return JSONResponse({"totalTokens": estimate_gemini_count_tokens(payload)})


async def _dispatch_google_upstream(request: Request, *, is_aicode: bool) -> Response:
    snap = get_snapshot_store(request).get_current_snapshot()
    raw = await request.body()
    req_uri = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    client_override = getattr(request.app.state, "cloudcode_client", None)
    cc_client = client_override if client_override is not None else get_cloudcode_upstream_client()
    hdrs = {k: v for k, v in request.headers.items()}
    try:
        res = await cc_client.handle_cloudcode_request(
            method=request.method, path=request.url.path, request_uri=req_uri,
            headers=hdrs, body=raw, snapshot=snap, is_aicode=is_aicode,
        )
    except Exception as exc:
        return JSONResponse({"error": f"upstream error: {exc}"}, status_code=502)
    if res.stream_iter is not None:
        return ClosingStreamingResponse(res.stream_iter, status_code=res.status_code, headers=res.headers)
    return Response(content=res.body or b"", status_code=res.status_code, headers=res.headers)


@router.api_route("/v1internal:{action}", methods=["GET", "POST"])
@router.api_route("/v1internal/{rest:path}", methods=["GET", "POST"])
async def proxy_cloudcode(request: Request, action: str = "", rest: str = "") -> Response:  # noqa: ARG001
    return await _dispatch_google_upstream(request, is_aicode=False)


@router.api_route("/v1alpha:{action}", methods=["GET", "POST"])
@router.api_route("/v1alpha/{rest:path}", methods=["GET", "POST"])
@router.api_route("/v1main:{action}", methods=["GET", "POST"])
@router.api_route("/v1main/{rest:path}", methods=["GET", "POST"])
async def proxy_aicode(request: Request, action: str = "", rest: str = "") -> Response:  # noqa: ARG001
    return await _dispatch_google_upstream(request, is_aicode=True)
