"""[ATOM] L4b_http/http_catalog_probe — Provider probe HTTP endpoint, timeout validator, and probe context loader
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, provider_id, probe options -> Outputs: dict
"""
from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_catalog_clients as _repo
from app.atoms.L3_protocol_bridge.upstream_http_executor import probe_target_http
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro, run_rw, to_http_error

router = APIRouter()


def parse_probe_timeout(body: Mapping[str, Any]) -> float:
    raw = body.get("timeout", 10.0)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or not (0.0 < float(raw) <= 300.0):
        raise to_http_error(_repo.CatalogValidationError("timeout must be a finite number in (0, 300]"))
    return float(raw)


def load_probe_context(rx: Any, provider_id: str, cred_id: str) -> tuple[dict[str, Any], str, str]:
    prov = _repo.get_provider(rx, provider_id)
    if cred_id:
        cr, sec = _repo.get_credential_secret_for_runtime(rx, cred_id)
        if _repo.get_leg(rx, cr["leg_id"], include_credentials=False)["provider_id"] != provider_id:
            raise _repo.CatalogValidationError(f"Credential {cred_id} does not belong to {provider_id}")
        return prov, sec, str(cr.get("cred_type") or "api_key")
    creds = [c for lg in _repo.list_catalog(rx)["legs"] if lg["provider_id"] == provider_id for c in lg.get("credentials", [])]
    if not creds:
        return prov, "", "api_key"

    def _rank(c: Mapping[str, Any]) -> tuple[int, int, str]:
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

    picked = min(creds, key=_rank)
    return prov, _repo.get_credential_secret_for_runtime(rx, picked["id"])[1], str(picked.get("cred_type") or "api_key")


@router.post("/api/providers/{provider_id}/probe")
async def probe_provider(
    request: Request,
    provider_id: str,
    body: dict[str, Any] = Body(default_factory=dict),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.CATALOG_MUTATE)
    timeout_s = parse_probe_timeout(body)
    prov, secret, ctype = run_ro(
        request,
        lambda rx: load_probe_context(rx, provider_id, str(body.get("cred_id") or "").strip()),
    )
    res = await probe_target_http(prov, secret, ctype, timeout_s, check_balance=True)
    if not res["ok"]:
        run_rw(
            request,
            lambda tx: _repo.update_provider(
                tx,
                provider_id,
                {"last_ping_status": "error", "last_ping_ms": res["latency_ms"], "last_ping_at": time.time()},
            ),
        )
        return {"ok": False, "provider_id": provider_id, "models": [], "latency_ms": res["latency_ms"], "error": res["error"]}
    bal_vnd, bal_err = res["balance_vnd"], res["balance_error"]

    def _ok_tx(tx: Any) -> None:
        now = time.time()
        _repo.update_provider(
            tx,
            provider_id,
            {"last_ping_status": "ok", "last_ping_ms": res["latency_ms"], "last_ping_at": now},
            now=now,
        )
        if bal_vnd is not None:
            _repo.record_wallet_snapshot(tx, provider_id, bal_vnd, note="http probe", now=now)

    run_rw(request, _ok_tx)
    return {
        "ok": True,
        "provider_id": provider_id,
        "models": res["models"],
        "latency_ms": res["latency_ms"],
        **({"balance": bal_vnd, "balance_vnd": bal_vnd} if bal_vnd is not None else {}),
        **({"balance_error": bal_err} if bal_err is not None else {}),
    }
