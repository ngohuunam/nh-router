"""[ATOM] L4b_http/http_logs_diagnostics — Diagnostic trace, diagnostic events, and system events HTTP routes
Layer: L4b_http
CLI: nhctl logs trace|diagnostics|system | Tool: none
Tx: none | Inputs: FastAPI Request and filter query params -> Outputs: JSONResponse diagnostic bundles/pages
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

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
    to_http_error,
)

_SEVS = frozenset(("", "DEBUG", "INFO", "WARNING", "ERROR"))
router = APIRouter(tags=["logs"])


def _sev(raw: str) -> str:
    s = str(raw or "").strip().upper()
    if s not in _SEVS:
        raise to_http_error(ValueError(f"Invalid min_severity '{raw}'"))
    return s


def _since(raw: str | None) -> str | float:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    try:
        num: float | None = float(txt)
    except ValueError:
        num = None
    if num is not None:
        if not math.isfinite(num) or num < 0:
            raise to_http_error(ValueError(f"Invalid since_ts '{raw}'"))
        return num
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        ts = (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()
    except ValueError as exc:
        raise to_http_error(ValueError(f"Invalid since_ts '{raw}'")) from exc
    if not math.isfinite(ts) or ts < 0:
        raise to_http_error(ValueError(f"Invalid since_ts '{raw}'"))
    return ts


@router.get("/api/logs/requests/{request_id}/diagnostics")
def get_request_diagnostics(request: Request, request_id: str, min_severity: str = "") -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    sev = _sev(min_severity)
    res = run_ro(request, lambda c: get_request_diagnostics_bundle(c, request_id, min_severity=sev))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Diagnostics not found for '{request_id}'")
    return no_store_json(res)


@router.get("/api/logs/diagnostics")
def list_diagnostic_events(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    request_id: str = "",
    trace_id: str = "",
    event_code: str = "",
    category: str = "",
    min_severity: str = "",
    since_ts: str | None = Query(default=None),
) -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    sev, since = _sev(min_severity), _since(since_ts)
    return no_store_json(run_ro(request, lambda c: query_diagnostic_events(
        c, page=page, page_size=page_size, request_id=request_id, trace_id=trace_id,
        event_code=event_code, category=category, min_severity=sev, since_ts=since,
    )))


@router.get("/api/logs/system")
def list_system_events(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    event_code: str = "",
    category: str = "",
    component: str = "",
    min_severity: str = "",
    since_ts: str | None = Query(default=None),
) -> Any:
    require_control_ctx(request, Permission.LOGS_READ)
    sev, since = _sev(min_severity), _since(since_ts)
    return no_store_json(run_ro(request, lambda c: query_system_events(
        c, page=page, page_size=page_size, event_code=event_code,
        category=category, component=component, min_severity=sev, since_ts=since,
    )))
