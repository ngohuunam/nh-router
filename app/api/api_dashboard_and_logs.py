"""Thin Dashboard Metrics, Logs (Request & Turn Views), Tags & Export API Adapter (<= 120 lines)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.deps import build_ctx
from app.db.db_atoms import repo_logs_query_and_turns as _logs_repo
from app.db.db_atoms.repo_dashboard_metrics import query_dashboard_summary
from app.db.db_atoms.repo_tags_and_export import add_log_tag, export_logs_content, remove_log_tag

router = APIRouter(tags=["dashboard-logs"])

_LOG_FILTER_KEYS = (
    ("outcome", "result_filter"), ("client_id", "client_id"), ("provider_id", "provider_id"),
    ("leg_id", "leg_id"), ("model_id", "model_id"), ("key_fingerprint", "key_fingerprint"),
    ("request_type", "request_type"), ("error_class", "error_class"),
    ("verification_status", "verification_status"), ("cache_status", "cache_status"), ("q", "q"),
)


def _extract_log_filters(request: Request) -> dict[str, Any]:
    qp = request.query_params
    filters: dict[str, Any] = {dst: val for src, dst in _LOG_FILTER_KEYS if (val := qp.get(src))}
    for tk in ("from_ts", "to_ts"):
        if (val := qp.get(tk)) not in (None, ""):
            filters[tk] = float(val)
    if tags := [t for t in qp.getlist("tag") if t]:
        filters["tags"] = tags
    return filters


def _handle_add_tag(request: Request, target_type: str, target_id: str, body: dict[str, Any]) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    tag = str(body.get("tag") or "").strip()
    if not tag:
        raise HTTPException(status_code=400, detail="Tag is required")
    with request.app.state.storage.transaction() as conn:
        return {"ok": True, "tag": add_log_tag(conn, target_type, target_id, tag, int(body.get("color_index") or 0))}


@router.get("/api/dashboard/metrics")
async def api_dashboard_metrics(request: Request, window_seconds: int = Query(default=86400)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return query_dashboard_summary(conn, window_seconds=window_seconds)


@router.get("/api/logs/requests")
async def api_logs_requests(request: Request, page: int = Query(default=1, ge=1), page_size: int = Query(default=50, le=200)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return _logs_repo.query_requests_paginated(conn, filters=_extract_log_filters(request), page=page, page_size=page_size)


@router.get("/api/logs/turns")
async def api_logs_turns(request: Request, page: int = Query(default=1, ge=1), page_size: int = Query(default=50, le=200)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return _logs_repo.query_turns_paginated(conn, filters=_extract_log_filters(request), page=page, page_size=page_size)


@router.get("/api/logs/turns/{session_id}/{turn_id}/requests")
async def api_logs_turn_children(request: Request, session_id: str, turn_id: str, offset: int = Query(default=0, ge=0), limit: int = Query(default=10, ge=1, le=50)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return _logs_repo.query_turn_children_batch(conn, session_id, turn_id, offset=offset, limit=limit)


@router.get("/api/logs/requests/{request_id}")
async def api_logs_request_detail(request: Request, request_id: str) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        detail = _logs_repo.get_request_detail_with_attempts(conn, request_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Request log not found")
    return detail


@router.get("/api/logs/tags")
async def api_list_log_tags(request: Request) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return {"tags": _logs_repo.list_all_distinct_tags(conn)}


@router.post("/api/logs/requests/{request_id}/tags")
async def api_add_request_tag(request: Request, request_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _handle_add_tag(request, "request", request_id, body)


@router.delete("/api/logs/requests/{request_id}/tags/{tag}")
async def api_remove_request_tag(request: Request, request_id: str, tag: str) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    with request.app.state.storage.transaction() as conn:
        return {"ok": remove_log_tag(conn, "request", request_id, tag)}


@router.post("/api/logs/turns/{session_id}/{turn_id}/tags")
async def api_add_turn_tag(request: Request, session_id: str, turn_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return _handle_add_tag(request, "turn", f"{session_id}::{turn_id}", body)


@router.delete("/api/logs/turns/{session_id}/{turn_id}/tags/{tag}")
async def api_remove_turn_tag(request: Request, session_id: str, turn_id: str, tag: str) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    with request.app.state.storage.transaction() as conn:
        return {"ok": remove_log_tag(conn, "turn", f"{session_id}::{turn_id}", tag)}


@router.get("/api/logs/export")
async def api_export_logs(request: Request, format: str = Query(default="jsonl"), view: str = Query(default="requests")) -> Response:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        content = export_logs_content(conn, filters=_extract_log_filters(request), view=view, fmt=format)
    media = "application/json" if format == "json" else ("text/csv" if format == "csv" else "application/x-ndjson")
    return Response(content=content, media_type=media)
