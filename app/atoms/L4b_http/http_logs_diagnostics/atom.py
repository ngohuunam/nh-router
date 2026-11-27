"""[ATOM] L4b_http/http_logs_diagnostics — Diagnostic trace, diagnostic events, and system events HTTP routes
Layer: L4b_http
CLI: nhctl logs trace|diagnostics|system | Tool: none
Tx: none | Inputs: FastAPI Request and filter query params -> Outputs: JSONResponse diagnostic bundles/pages
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    get_request_diagnostics_bundle,
    query_diagnostic_events,
    query_system_events,
)
from app.atoms.L4b_http.http_control_support import (
    no_store_json,
    require_control_ctx,
    run_ro,
)
from app.atoms.L4b_http.http_logs_filter_params import (
    parse_diagnostic_filters,
    parse_sev_param,
    parse_system_filters,
)

router = APIRouter(tags=["logs"])


@router.get("/api/logs/requests/{request_id}/diagnostics")
def get_request_diagnostics(
    request: Request,
    request_id: str,
    min_severity: str = "",
    limit: int = Query(default=200, ge=1, le=500),
) -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    sev = parse_sev_param(min_severity, "min_severity")
    res = run_ro(
        request,
        lambda c: get_request_diagnostics_bundle(c, request_id, min_severity=sev, limit=limit),
    )
    if res is None:
        raise HTTPException(status_code=404, detail=f"Diagnostics not found for '{request_id}'")
    return no_store_json(res)


@router.get("/api/logs/diagnostics")
def list_diagnostic_events(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int | None = Query(default=None, ge=0),
    flt: dict[str, Any] = Depends(parse_diagnostic_filters),
) -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    return no_store_json(
        run_ro(
            request,
            lambda c: query_diagnostic_events(
                c, page=page, page_size=page_size, limit=limit, offset=offset, **flt,
            ),
        )
    )


@router.get("/api/logs/system")
def list_system_events(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int | None = Query(default=None, ge=0),
    flt: dict[str, Any] = Depends(parse_system_filters),
) -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    return no_store_json(
        run_ro(
            request,
            lambda c: query_system_events(
                c, page=page, page_size=page_size, limit=limit, offset=offset, **flt,
            ),
        )
    )
