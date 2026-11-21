"""Thin Routing Studio, Version Undo, Agent Tools & ⌘K Assistant API Adapter (<= 120 lines)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query, Request

from app.api.api_health_and_sse import broadcast_sse_event
from app.api.deps import build_ctx, run_guarded
from app.core.assistant_atoms.run_assistant_draft_flow import handle_natural_command
from app.core.control_plane import dispatch_agent_tool
from app.db.db_atoms.repo_drafts_and_versions import list_routing_versions

router = APIRouter(tags=["studio-agent"])


@router.get("/api/routing/state")
async def get_routing_state(request: Request, template_id: str | None = Query(default=None)) -> dict[str, Any]:
    ctx = build_ctx(request)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "get_route_state", {"template_id": template_id}))


@router.get("/api/routing/catalog")
async def get_routing_catalog(request: Request) -> dict[str, Any]:
    ctx = build_ctx(request)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "list_catalog", {}))


@router.get("/api/routing/versions")
async def get_routing_versions(request: Request, limit: int = Query(default=20, le=100)) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return {"versions": list_routing_versions(conn, limit=limit)}


@router.post("/api/routing/drafts")
async def create_routing_draft(request: Request, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "create_draft", body))


@router.post("/api/routing/drafts/{draft_id}/ops")
async def apply_draft_op(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    tool = str(body.get("tool") or "")
    args = dict(body.get("args") or {})
    args["draft_id"] = draft_id
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, tool, args))


@router.post("/api/routing/drafts/{draft_id}/validate")
async def validate_routing_draft(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "validate", {"draft_id": draft_id}))


@router.post("/api/routing/drafts/{draft_id}/simulate")
async def simulate_routing_draft(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "simulate", {"draft_id": draft_id, "request_profile": body.get("request_profile") or body}))


@router.get("/api/routing/drafts/{draft_id}/diff")
async def diff_routing_draft(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = build_ctx(request)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "diff", {"draft_id": draft_id}))


@router.post("/api/routing/drafts/{draft_id}/commit")
async def commit_routing_draft(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    res = run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "commit", {"draft_id": draft_id, **body}))
    await broadcast_sse_event(request.app.state, "routing_committed", {"version": res.get("version")})
    return res


@router.delete("/api/routing/drafts/{draft_id}")
async def discard_routing_draft(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "discard_draft", {"draft_id": draft_id}))


@router.post("/api/routing/undo")
async def undo_routing_version(request: Request, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    res = run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, "undo_version", body))
    await broadcast_sse_event(request.app.state, "routing_committed", {"version": res.get("version")})
    return res


@router.post("/api/agent/tools")
async def invoke_agent_tool(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    tool = str(body.get("tool") or "")
    args = dict(body.get("args") or {})
    return run_guarded(lambda: dispatch_agent_tool(request.app.state.storage, request.app.state.snapshot_store, ctx, tool, args))


@router.post("/api/assistant/ask")
async def ask_natural_assistant(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    prompt = str(body.get("prompt") or "")
    return run_guarded(lambda: handle_natural_command(request.app.state.storage, request.app.state.snapshot_store, prompt))
