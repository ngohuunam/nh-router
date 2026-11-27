"""[ATOM] L4b_http/http_logs_sessions — HTTP endpoints for session-level log listing and turn drill-down
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, query/path params -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_logs_sessions as _sessions
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro, to_http_error
from app.atoms.L4b_http.http_logs_filter_params import (
    parse_opt_bool_param,
    parse_opt_int_param,
    parse_request_log_filters,
)

router = APIRouter()


def parse_session_extras(
    sort_by: str = "timestamp",
    sort_dir: str = "desc",
    include_summary: str | None = None,
    session_scope: str = "requests",
    min_session_requests: str | None = None,
    min_session_cost_vnd: str | None = None,
) -> dict[str, Any]:
    if session_scope not in ("requests", "sessions"):
        raise to_http_error(ValueError(f"Invalid session_scope: {session_scope!r}"))
    min_req = parse_opt_int_param(min_session_requests, "min_session_requests", min_val=1)
    inc = bool(parse_opt_bool_param(include_summary, default=True))
    try:
        _sessions.build_session_order_by(sort_by, sort_dir)
        _sessions.build_session_having(min_req, min_session_cost_vnd)
    except (TypeError, ValueError) as exc:
        raise to_http_error(exc) from exc
    return {
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "include_summary": inc,
        "session_scope": session_scope,
        "min_session_requests": min_req,
        "min_session_cost_vnd": None if min_session_cost_vnd in (None, "") else float(min_session_cost_vnd),
    }


@router.get("/api/logs/sessions")
def api_get_log_sessions(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    flt: dict[str, Any] = Depends(parse_request_log_filters),
    sess_ext: dict[str, Any] = Depends(parse_session_extras),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    return run_ro(
        request,
        lambda rx: _sessions.query_session_logs(rx, page=page, page_size=page_size, **sess_ext, **flt),
    )


@router.get("/api/logs/sessions/{session_id}/turns")
def api_get_session_turns(
    request: Request,
    session_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=200),
    flt: dict[str, Any] = Depends(parse_request_log_filters),
) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    extra = {k: v for k, v in flt.items() if k != "session_id"}
    return run_ro(
        request,
        lambda rx: _sessions.query_session_turns(rx, session_id, offset=offset, limit=limit, **extra),
    )
