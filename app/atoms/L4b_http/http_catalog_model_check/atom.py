"""[ATOM] L4b_http/http_catalog_model_check — Kiểm tra model thật của một leg qua POST /api/legs/{leg_id}/check-model
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, leg_id, body {cred_id?, timeout?} -> Outputs: dict kết quả
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_catalog_clients as _repo
from app.atoms.L3_protocol_bridge.upstream_model_probe import check_model_http
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro, to_http_error

router = APIRouter()


def parse_check_timeout(body: Mapping[str, Any]) -> float:
    raw = body.get("timeout", 30.0)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or not (0.0 < float(raw) <= 300.0):
        raise to_http_error(_repo.CatalogValidationError("timeout must be a finite number in (0, 300]"))
    return float(raw)


def _rank_credential(c: Mapping[str, Any]) -> tuple[int, int, str]:
    st, ct = str(c.get("status") or ""), str(c.get("cred_type") or "api_key")
    if ct == "api_key" and st == "active":
        tier = 0
    elif st == "active":
        tier = 1
    elif ct == "api_key" and st != "dead":
        tier = 2
    elif st != "dead":
        tier = 3
    else:
        tier = 4
    return (tier, int(c.get("sort_order", 0)), str(c["id"]))


def load_model_check_context(
    rx: Any, leg_id: str, cred_id: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    leg = _repo.get_leg(rx, leg_id, include_credentials=True)
    prov = _repo.get_provider(rx, leg["provider_id"])
    creds = leg.get("credentials") or []
    if cred_id:
        picked = next((c for c in creds if c.get("id") == cred_id), None)
        if picked is None:
            raise _repo.CatalogValidationError(f"Credential {cred_id} does not belong to leg {leg_id}")
        cr, secret = _repo.get_credential_secret_for_runtime(rx, cred_id)
        return prov, leg, cr, secret
    if not creds:
        raise _repo.CatalogValidationError(f"Leg {leg_id} chưa có credential để kiểm tra model")
    picked = min(creds, key=_rank_credential)
    cr, secret = _repo.get_credential_secret_for_runtime(rx, str(picked["id"]))
    return prov, leg, cr, secret


@router.post("/api/legs/{leg_id}/check-model")
async def check_leg_model(
    request: Request,
    leg_id: str,
    body: dict[str, Any] = Body(default_factory=dict),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.CATALOG_MUTATE)
    timeout_s = parse_check_timeout(body)
    prov, leg, cred, secret = run_ro(
        request,
        lambda rx: load_model_check_context(rx, leg_id, str(body.get("cred_id") or "").strip()),
    )
    res = await check_model_http(prov, leg, cred, secret, timeout_s)
    out: dict[str, Any] = {
        "ok": res["ok"],
        "leg_id": leg_id,
        "provider_id": prov["id"],
        "model_id": str(leg.get("model_id") or ""),
        "protocol": res["protocol"],
        "cred_id": cred["id"],
        "cred_label": str(cred.get("label") or ""),
        "latency_ms": res["latency_ms"],
        "reply": res["reply"],
    }
    if not res["ok"]:
        out["error"] = res["error"]
    return out
