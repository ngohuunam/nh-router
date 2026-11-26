"""[ATOM] L4b_http/http_catalog_legs — HTTP endpoints for leg create, patch, and delete
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, leg_id, JSON payload -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_catalog_clients as _repo
from app.atoms.L2_domain.capability_and_gate import validate_time_windows
from app.atoms.L2_domain.error_script_engine import validate_error_script
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator
from app.atoms.L4b_http.http_catalog_validation import normalize_leg_error_script_body
from app.atoms.L4b_http.http_health_sse import audit_mutation, require_control_ctx, run_rw, to_http_error

router = APIRouter()


def _chk_es(es: Any) -> None:
    if errs := validate_error_script(es)[0]:
        raise _repo.CatalogValidationError("; ".join(errs))


def non_empty_patch(body: dict[str, Any]) -> dict[str, Any]:
    if not body:
        raise to_http_error(_repo.CatalogValidationError("Patch body cannot be empty"))
    return body


@router.post("/api/legs")
def post_leg(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    if not str(body.get("name") or "").strip():
        body["name"] = body.get("model_id")

    def _create(tx: Any) -> dict[str, Any]:
        data = normalize_leg_error_script_body(body)
        if "enabled" in data:
            data["enabled"] = _repo.parse_catalog_bool(data["enabled"], "enabled")
        if not (pid := str(data.get("provider_id") or "").strip()):
            raise _repo.CatalogValidationError("provider_id is required")
        prov = _repo.get_provider(tx, pid)
        caps_val = make_catalog_caps_validator(
            str(data.get("model_id") or ""),
            base_layers=(prov["protocol_capabilities"],),
        )
        leg = _repo.create_leg(
            tx, data, caps_validator=caps_val,
            time_windows_validator=validate_time_windows, error_script_validator=_chk_es,
        )
        if src_leg := str(data.get("copy_keys_from_leg_id") or "").strip():
            _repo.clone_leg_credentials_from_leg(tx, leg["id"], src_leg)
            return _repo.get_leg(tx, leg["id"])
        src_creds = data.get("copy_from_cred_ids")
        if isinstance(src_creds, list) and src_creds:
            for cid in src_creds:
                if clean_cid := str(cid or "").strip():
                    _repo.clone_leg_credential(tx, leg["id"], clean_cid)
            return _repo.get_leg(tx, leg["id"])
        return leg

    res = run_rw(request, _create, sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "create_leg", "leg", str(res.get("id") or ""), {"provider_id": body.get("provider_id")})
    return res


@router.patch("/api/legs/{leg_id}")
def patch_leg(request: Request, leg_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    non_empty_patch(body)

    def _upd(tx: Any) -> dict[str, Any]:
        cur = _repo.get_leg(tx, leg_id, include_credentials=False)
        data = normalize_leg_error_script_body(body, cur_leg=cur)
        if "enabled" in data:
            data["enabled"] = _repo.parse_catalog_bool(data["enabled"], "enabled")
        prov = _repo.get_provider(tx, cur["provider_id"])
        for mx, al in (("max_context", "allow_context_up_to"), ("max_output", "allow_output_up_to")):
            if mx in data and al not in data:
                new_mx = _repo.parse_catalog_int(data[mx], mx)
                cur_al, cur_mx = int(cur[al]), int(cur[mx])
                data[al] = new_mx if cur_al == cur_mx else min(cur_al, new_mx)
        if "capabilities" in data and "catalog_capabilities" not in data and "catalog_capabilities_json" not in data:
            if isinstance(raw_caps := data["capabilities"], dict):
                cat_caps = dict(cur.get("catalog_capabilities") or {})
                for ck, cv in raw_caps.items():
                    if isinstance(cv, dict) and isinstance(cv.get("supported"), bool):
                        prev = cat_caps.get(ck)
                        cat_caps[ck] = {**(prev if isinstance(prev, dict) else {}), "supported": cv["supported"]}
                data["catalog_capabilities"] = cat_caps
        caps_val = make_catalog_caps_validator(
            str(data.get("model_id") or cur["model_id"]),
            base_layers=(prov["protocol_capabilities"],),
        )
        return _repo.update_leg(
            tx, leg_id, data, caps_validator=caps_val,
            time_windows_validator=validate_time_windows, error_script_validator=_chk_es,
        )

    res = run_rw(request, _upd, sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "update_leg", "leg", leg_id, {"fields": sorted(body)})
    return res


@router.delete("/api/legs/{leg_id}")
def remove_leg(request: Request, leg_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    run_rw(request, lambda tx: _repo.delete_leg(tx, leg_id), sse_event="snapshot_reloaded")
    audit_mutation(request, ctx, "delete_leg", "leg", leg_id)
    return {"ok": True, "deleted": True, "leg_id": leg_id}
