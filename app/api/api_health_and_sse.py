"""Thin Health, SSE Events (10s heartbeat + single-use ticket) & Dual-Mode Reload Adapter (<= 120 lines)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.adapters.upstream import active_stream_count
from app.api.deps import build_ctx

router = APIRouter(tags=["health-sse"])


async def broadcast_sse_event(app_state: Any, event_type: str, data: dict[str, Any]) -> None:
    payload = f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    for q in list(app_state.sse_subscribers):
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass


@router.get("/health")
async def health_check(request: Request) -> dict[str, Any]:
    snap = request.app.state.snapshot_store.get()
    return {
        "status": "ok",
        "version": request.app.state.version,
        "routing_version": snap.version if snap else 0,
        "catalog_revision": snap.catalog_revision if snap else 0,
        "active_streams": active_stream_count(),
    }


@router.post("/api/sse/ticket")
async def issue_sse_ticket(request: Request) -> dict[str, str]:
    build_ctx(request, is_write=True)
    return {"ticket": request.app.state.sse_tickets.issue()}


@router.get("/api/events")
async def sse_events(request: Request, ticket: str = Query(default="")) -> StreamingResponse:
    if not request.app.state.sse_tickets.consume(ticket):
        raise HTTPException(status_code=403, detail="Invalid or expired SSE ticket")
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    request.app.state.sse_subscribers.add(q)

    async def event_stream() -> AsyncIterator[str]:
        try:
            yield 'event: connected\ndata: {"ok":true}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=10.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            request.app.state.sse_subscribers.discard(q)

    return StreamingResponse(event_stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/api/internal/reload-snapshot")
async def reload_snapshot(request: Request) -> dict[str, Any]:
    token = request.headers.get("x-daemon-token") or ""
    expected = request.app.state.settings.daemon_control_token
    if not expected or token != expected:
        raise HTTPException(status_code=403, detail="Invalid daemon control token")
    snap = request.app.state.snapshot_store.rebuild_from_storage(request.app.state.storage)
    await broadcast_sse_event(request.app.state, "snapshot_reloaded", {"version": snap.version, "catalog_revision": snap.catalog_revision})
    return {"ok": True, "version": snap.version, "catalog_revision": snap.catalog_revision}
