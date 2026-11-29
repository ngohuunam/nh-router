"""[ATOM] L4b_http/http_logs_dashboard — HTTP endpoints for dashboard KPIs, request/turn logs, and facets
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, query params -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_logs_metrics as _repo
from app.atoms.L1_persistence.logs_filter_spec import build_order_by
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro, to_http_error
from app.atoms.L4b_http.http_logs_diagnostics import router as diag_router
from app.atoms.L4b_http.http_logs_filter_params import (
    parse_opt_bool_param,
    parse_request_log_filters,
    parse_turn_extras,
)
from app.atoms.L4b_http.http_logs_sessions import router as sessions_router
from app.atoms.L4b_http.http_logs_tags_export import router as tags_router

router = APIRouter()
router.include_router(tags_router)
router.include_router(diag_router)
router.include_router(sessions_router)


@router.get("/api/dashboard/metrics")
def api_get_dashboard_metrics(
    request: Request,
    window_seconds: int = Query(default=86400, ge=1, le=31536000),
    client_id: str = Query(default=""),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.DASHBOARD_READ)
    return run_ro(
        request,
        lambda rx: _repo.query_dashboard_metrics(rx, window_seconds=window_seconds, client_id=client_id),
    )


@router.get("/api/logs/requests")
def api_get_log_requests(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    sort_by: str = "timestamp",
    sort_dir: str = "desc",
    include_summary: str | None = None,
    flt: dict[str, Any] = Depends(parse_request_log_filters),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    inc = bool(parse_opt_bool_param(include_summary, default=True))
    try:
        build_order_by(sort_by, sort_dir, turn_view=False)
    except ValueError as exc:
        raise to_http_error(exc) from exc
    return run_ro(
        request,
        lambda rx: _repo.query_request_logs(
            rx, page=page, page_size=page_size, sort_by=sort_by, sort_dir=sort_dir,
            include_summary=inc, **flt,
        ),
    )


@router.get("/api/logs/turns")
def api_get_log_turns(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    flt: dict[str, Any] = Depends(parse_request_log_filters),
    turn_ext: dict[str, Any] = Depends(parse_turn_extras),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    return run_ro(
        request,
        lambda rx: _repo.query_turn_logs(rx, page=page, page_size=page_size, **turn_ext, **flt),
    )


@router.get("/api/logs/facets")
def api_get_log_facets(
    request: Request,
    top_n: int = Query(default=50, ge=1, le=200),
    flt: dict[str, Any] = Depends(parse_request_log_filters),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    return run_ro(request, lambda rx: _repo.query_log_facets(rx, top_n=top_n, **flt))


@router.get("/api/logs/requests/{request_id}")
def api_get_log_request_detail(request: Request, request_id: str) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)

    def _load(rx: Any) -> dict[str, Any]:
        if (det := _repo.get_request_detail(rx, request_id)) is None:
            raise LookupError(f"Request not found: {request_id}")
        return det

    return run_ro(request, _load)


@router.get("/api/logs/turns/{session_id}/{turn_id}/requests")
def api_get_turn_requests(
    request: Request,
    session_id: str,
    turn_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=200),
    flt: dict[str, Any] = Depends(parse_request_log_filters),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    extra = {k: v for k, v in flt.items() if k not in ("session_id", "turn_id")}
    return run_ro(
        request,
        lambda rx: _repo.get_turn_requests(rx, session_id, turn_id, offset=offset, limit=limit, **extra),
    )
