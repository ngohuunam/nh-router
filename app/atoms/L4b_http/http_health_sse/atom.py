"""[ATOM] L4b_http/http_health_sse — Health check, single-use SSE ticket/stream, and internal reload routes
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, X-Daemon-Token, SseHub -> Outputs: dict, StreamingResponse
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import (
    InvocationContext,
    Permission,
    require_daemon_token,
    require_permission,
)
from app.atoms.L3_protocol_bridge.bridge_client_pool import ALLOWED_SSE_EVENTS, SSE_KEEPALIVE_SEC, SseHub
from app.atoms.L3_protocol_bridge.log_event_pipeline import record_http_rejection
from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count
from app.atoms.L4b_http.http_control_support import (
    audit_mutation,
    diag_db_path,
    emit_sse_event,
    get_db_path,
    get_snapshot_store,
    get_sse_hub,
    get_sse_tickets,
    no_store_json,
    require_control_ctx,
    run_ro,
    run_rw,
    to_http_error,
)
from app.atoms.L4b_http.http_proxy_auth import ClosingStreamingResponse
from app.config import get_settings

router = APIRouter()


@router.get("/health")
def get_health(request: Request) -> dict[str, Any]:
    snap = get_snapshot_store(request).get_current_snapshot()
    return {
        "status": "ok",
        "version": get_settings().version,
        "routing_version": snap.version,
        "catalog_revision": snap.catalog_rev,
        "active_streams": get_active_stream_count(),
    }


@router.post("/api/sse/ticket")
def post_sse_ticket(request: Request) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.SSE_TICKET)
    try:
        return no_store_json({"ticket": get_sse_tickets(request).issue(ctx.principal, ctx.actor_id, ctx=ctx)})
    except Exception as exc:
        raise to_http_error(exc) from exc


@router.get("/api/events")
async def get_events(request: Request, ticket: str | None = Query(default=None)) -> ClosingStreamingResponse:
    try:
        rec = get_sse_tickets(request).require_consume(ticket)
        ctx = InvocationContext(rec.principal, rec.actor_id, csrf_verified=True)
        require_permission(ctx, Permission.SSE_STREAM)
    except Exception as exc:
        http_exc = to_http_error(exc)
        if http_exc.status_code in (401, 403):
            record_http_rejection(
                db_path=diag_db_path(request), status_code=http_exc.status_code, event_code="NH_HTTP_SSE_REJECTED",
                source="http_health_sse", message=str(http_exc.detail),
                path=request.url.path, method=request.method,
            )
        raise http_exc from exc
    snap = get_snapshot_store(request).get_current_snapshot()
    init_data = {"routing_version": snap.version, "catalog_revision": snap.catalog_rev, "principal": rec.principal}
    return ClosingStreamingResponse(
        get_sse_hub(request).stream_events(init_data),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/internal/reload-snapshot")
def post_reload_snapshot(
    request: Request,
    x_daemon_token: str | None = Header(default=None, alias="X-Daemon-Token"),
) -> dict[str, Any]:
    try:
        client_host = request.client.host if request.client else ""
        require_daemon_token(x_daemon_token, client_host=client_host)
        snap = get_snapshot_store(request).refresh_snapshot_from_db(get_db_path(request), force=True)
    except Exception as exc:
        http_exc = to_http_error(exc)
        if http_exc.status_code in (401, 403):
            record_http_rejection(
                db_path=diag_db_path(request), status_code=http_exc.status_code, event_code="NH_HTTP_DAEMON_REJECTED",
                source="http_health_sse", message=str(http_exc.detail),
                path=request.url.path, method=request.method,
            )
        raise http_exc from exc
    payload = {"routing_version": snap.version, "catalog_revision": snap.catalog_rev, "source": "internal_reload"}
    emit_sse_event(request, "snapshot_reloaded", payload)
    emit_sse_event(request, "routing_committed", payload)
    return {
        "ok": True,
        "version": snap.version,
        "routing_version": snap.version,
        "catalog_revision": snap.catalog_rev,
    }
