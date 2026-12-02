"""[ATOM] L4b_http/http_local_llm — HTTP endpoint for local LLM auto-detection and optional catalog provisioning
Layer: L4b_http
CLI: nhctl catalog detect-local | Tool: none
Tx: none | Inputs: FastAPI Request -> Outputs: JSONResponse
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L3_protocol_bridge.local_llm_detector import detect_local_llms, provision_detected_local_llms
from app.atoms.L4b_http.http_control_support import audit_mutation, no_store_json, require_control_ctx, run_rw

router = APIRouter()


@router.post("/api/catalog/detect-local")
async def catalog_detect_local(request: Request, body: dict[str, Any] = Body(default_factory=dict)) -> JSONResponse:
    add = bool(body.get("add", False))
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE if add else Permission.CATALOG_READ)
    timeout_s = float(body.get("timeout_s", body.get("timeout", 1.5)) or 1.5)
    enable_ag = bool(body.get("antigravity", False))
    detected = await detect_local_llms(timeout_s)
    out: dict[str, Any] = {"ok": True, "detected": detected, "count": len(detected)}
    if add and detected:
        prov_res = run_rw(
            request,
            lambda tx: provision_detected_local_llms(tx, detected, enable_antigravity=enable_ag),
            sse_event="routing_committed",
        )
        out.update(prov_res)
        audit_mutation(
            request, ctx, "detect_local", "catalog", "",
            {"providers": len(prov_res["created_providers"]), "legs": len(prov_res["created_legs"])},
        )
    return no_store_json(out)
