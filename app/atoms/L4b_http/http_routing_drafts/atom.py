"""[ATOM] L4b_http/http_routing_drafts — HTTP endpoints for routing drafts CRUD, ops, validate, simulate, commit
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, draft_id, JSON body -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.repo_routing_drafts import opt_int, req_str
from app.atoms.L2_domain.draft_ops_engine import apply_draft_op, create_draft, discard_draft
from app.atoms.L2_domain.draft_verify_commit import diff_draft, validate_draft
from app.atoms.L4b_http.http_agent_auth import (
    parse_opt_args,
    run_commit_rw,
    run_sim_ro,
    wrap_routing_repo_call,
)
from app.atoms.L4b_http.http_health_sse import audit_mutation, require_control_ctx, run_ro, run_rw

router = APIRouter()


@router.post("/api/routing/drafts")
def api_post_create_draft(request: Request, body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.DRAFT_WRITE)
    bv = wrap_routing_repo_call(opt_int, body.get("base_version"), "base_version")
    res = run_rw(request, lambda tx: create_draft(tx, ctx, base_version=bv), refresh=False)
    did = str(res.get("draft_id") or res.get("id") or "")
    audit_mutation(request, ctx, "create_draft", "draft", did, {"base_version": bv})
    return res


@router.get("/api/routing/drafts/{draft_id}/diff")
def api_get_draft_diff(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.DRAFT_READ)
    return run_ro(request, lambda rx: diff_draft(rx, draft_id, ctx=ctx).to_dict())


@router.post("/api/routing/drafts/{draft_id}/ops")
def api_post_draft_op(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.DRAFT_WRITE)
    tool = wrap_routing_repo_call(req_str, body.get("tool"), "tool")
    args = parse_opt_args(body.get("args"))
    res = run_rw(request, lambda tx: apply_draft_op(tx, ctx, draft_id, tool, args), refresh=False)
    audit_mutation(request, ctx, f"draft_op:{tool}", "draft", draft_id)
    return res


@router.post("/api/routing/drafts/{draft_id}/validate")
def api_post_draft_validate(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.DRAFT_READ)
    return run_ro(request, lambda rx: validate_draft(rx, draft_id, ctx=ctx).to_dict())


@router.post("/api/routing/drafts/{draft_id}/simulate")
def api_post_draft_simulate(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return run_sim_ro(request, require_control_ctx(request, Permission.DRAFT_READ), draft_id, body)


@router.post("/api/routing/drafts/{draft_id}/commit")
def api_post_draft_commit(request: Request, draft_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    return run_commit_rw(request, require_control_ctx(request, Permission.DRAFT_COMMIT), draft_id, body)


@router.delete("/api/routing/drafts/{draft_id}")
def api_delete_draft(request: Request, draft_id: str) -> dict[str, Any]:
    ctx = require_control_ctx(request, Permission.DRAFT_WRITE)
    res = run_rw(request, lambda tx: discard_draft(tx, ctx, draft_id), refresh=False)
    audit_mutation(request, ctx, "discard_draft", "draft", draft_id)
    return res
