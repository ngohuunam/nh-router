"""Thin Dashboard Metrics, Logs (Request & Turn Views), Tags & Export API Adapter (<= 120 lines)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.deps import build_ctx
from app.db.db_atoms.repo_dashboard_metrics import query_dashboard_summary
from app.db.db_atoms.repo_logs_query_and_turns import (
    get_request_detail_with_attempts,
    query_requests_paginated,
    query_turns_paginated,
)
from app.db.db_atoms.repo_tags_and_export import add_log_tag, export_logs_content

router = APIRouter(tags=["dashboard-logs"])


@router.get("/api/dashboard/metrics")
async def api_dashboard_metrics(request: Request, window_seconds: int = Query(default=86400)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return query_dashboard_summary(conn, window_seconds=window_seconds)


@router.get("/api/logs/requests")
async def api_logs_requests(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, le=100),
    outcome: str | None = Query(default=None),
    client_id: str | None = Query(default=None),
    provider_id: str | None = Query(default=None),
    leg_id: str | None = Query(default=None),
    request_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, Any]:
    build_ctx(request)
    filters = {k: v for k, v in {
        "outcome_category": outcome, "client_id": client_id, "provider_id": provider_id,
        "leg_id": leg_id, "request_type": request_type, "q": q,
    }.items() if v is not None}
    with request.app.state.storage.read_conn() as conn:
        return query_requests_paginated(conn, filters=filters, page=page, page_size=page_size)


@router.get("/api/logs/turns")
async def api_logs_turns(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, le=100),
) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return query_turns_paginated(conn, filters={}, page=page, page_size=page_size)


@router.get("/api/logs/requests/{request_id}")
async def api_logs_request_detail(request: Request, request_id: str) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        detail = get_request_detail_with_attempts(conn, request_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Request log not found")
    return detail


@router.post("/api/logs/requests/{request_id}/tags")
async def api_add_request_tag(request: Request, request_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    tag = str(body.get("tag") or "").strip()
    if not tag:
        raise HTTPException(status_code=400, detail="Tag is required")
    with request.app.state.storage.transaction() as conn:
        created = add_log_tag(conn, "request", request_id, tag, int(body.get("color_index") or 0))
    return {"ok": True, "tag": created}


@router.get("/api/logs/export")
async def api_export_logs(request: Request, format: str = Query(default="jsonl"), view: str = Query(default="requests")) -> Response:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        content = export_logs_content(conn, filters={}, view=view, fmt=format)
    media = "text/csv" if format == "csv" else "application/x-ndjson"
    return Response(content=content, media_type=media)
