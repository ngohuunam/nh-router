"""[ATOM] L4b_http/http_logs_dashboard — HTTP endpoints for dashboard KPIs and request/turn log queries
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, query params -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_logs_metrics as _repo
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro
from app.atoms.L4b_http.http_logs_diagnostics import router as diag_router
from app.atoms.L4b_http.http_logs_tags_export import build_log_filters, router as tags_router

router = APIRouter()
router.include_router(tags_router)
router.include_router(diag_router)


@router.get("/api/dashboard/metrics")
def api_get_dashboard_metrics(
    request: Request,
    window_seconds: int = Query(default=86400, ge=1, le=31536000),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.DASHBOARD_READ)
    return run_ro(request, lambda rx: _repo.query_dashboard_metrics(rx, window_seconds=window_seconds))


@router.get("/api/logs/requests")
def api_get_log_requests(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    q: str = "",
    outcome: str = "",
    leg_id: str = "",
    cache_status: str = "",
    request_type: str = "",
    client_id: str = "",
    tag: str = "",
    error_class: str = "",
    warning_code: str = "",
    trace_id: str = "",
    since_ts: float | None = Query(default=None),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    flt = build_log_filters(
        q, outcome, leg_id, cache_status, request_type, client_id, tag,
        error_class=error_class, warning_code=warning_code, trace_id=trace_id, since_ts=since_ts,
    )
    return run_ro(request, lambda rx: _repo.query_request_logs(rx, page=page, page_size=page_size, **flt))


@router.get("/api/logs/turns")
def api_get_log_turns(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    q: str = "",
    outcome: str = "",
    leg_id: str = "",
    cache_status: str = "",
    request_type: str = "",
    client_id: str = "",
    tag: str = "",
    error_class: str = "",
    warning_code: str = "",
    trace_id: str = "",
    since_ts: float | None = Query(default=None),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    flt = build_log_filters(
        q, outcome, leg_id, cache_status, request_type, client_id, tag,
        error_class=error_class, warning_code=warning_code, trace_id=trace_id, since_ts=since_ts,
    )
    return run_ro(request, lambda rx: _repo.query_turn_logs(rx, page=page, page_size=page_size, **flt))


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
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    return run_ro(
        request,
        lambda rx: _repo.get_turn_requests(rx, session_id, turn_id, offset=offset, limit=limit),
    )
