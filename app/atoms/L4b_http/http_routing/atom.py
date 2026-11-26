"""[ATOM] L4b_http/http_routing — HTTP endpoints for live routing state, version undo, and ⌘K assistant ask
Layer: L4b_http
CLI: none | Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Tx: none | Inputs: FastAPI Request, JSON payloads -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_routing_drafts import opt_int, req_str
from app.atoms.L2_domain.assistant_ask_nl import ask_natural_language
from app.atoms.L2_domain.draft_ops_engine import get_route_state
from app.atoms.L2_domain.draft_verify_commit import undo_version
from app.atoms.L4b_http.http_agent_auth import run_sim_ro, wrap_routing_repo_call
from app.atoms.L4b_http.http_agent_gateway import router as agent_router
from app.atoms.L4b_http.http_health_sse import audit_mutation, get_db_path, require_control_ctx, run_ro, run_rw, to_http_error
from app.atoms.L4b_http.http_routing_drafts import router as drafts_router

router = APIRouter()
router.include_router(drafts_router)
router.include_router(agent_router)


@router.get("/api/routing/state")
def api_get_routing_state(
    request: Request,
    template_id: str | None = Query(default=None),
    template: str | None = Query(default=None),
) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.STATE_READ)
    return run_ro(request, lambda rx: get_route_state(rx, template_id=template_id, template=template, ctx=ctx))


@router.post("/api/routing/simulate")
def api_post_routing_simulate(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return run_sim_ro(request, require_control_ctx(request, Permission.STATE_READ), None, body)


@router.post("/api/routing/undo")
def api_post_routing_undo(request: Request, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.VERSION_UNDO)
    tv = wrap_routing_repo_call(opt_int, body.get("target_version"), "target_version")
    res = run_rw(
        request,
        lambda tx: undo_version(tx, ctx, target_version=tv, publish_ram=False).to_dict(),
        sse_event="routing_committed",
    )
    audit_mutation(request, ctx, "undo_version", "routing", str(res.get("version", "")), {"target_version": tv})
    return res


@router.post("/api/assistant/ask")
def api_post_assistant_ask(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.ASSISTANT_ASK)
    prompt = wrap_routing_repo_call(req_str, body.get("prompt"), "prompt")
    try:
        return ask_natural_language(get_db_path(request), prompt, ctx=ctx).to_dict()
    except Exception as exc:
        raise to_http_error(exc) from exc
