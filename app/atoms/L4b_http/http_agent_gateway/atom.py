"""[ATOM] L4b_http/http_agent_gateway — External agent 22-tool HTTP gateway (/api/agent/tool)
Layer: L4b_http
CLI: none | Tool: get_route_state, list_catalog, get_leg_stats, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Tx: none | Inputs: FastAPI Request, tool name, args dict -> Outputs: dict
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request

from app.atoms.L1_persistence.repo_routing_drafts import opt_int, opt_str, req_str
from app.atoms.L2_domain.draft_ops_engine import (
    apply_draft_op,
    create_draft,
    get_leg_stats,
    get_route_state,
    list_catalog,
)
from app.atoms.L2_domain.draft_verify_commit import diff_draft, undo_version, validate_draft
from app.atoms.L4b_http.http_agent_auth import (
    parse_opt_args,
    require_agent_ctx,
    run_commit_rw,
    run_sim_ro,
    wrap_routing_repo_call,
)
from app.atoms.L4b_http.http_health_sse import audit_mutation, run_ro, run_rw

router = APIRouter()


@router.post("/api/agent/tool")
@router.post("/api/agent/tools")
def api_post_agent_tool(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = require_agent_ctx(request, body.get("tool"))
    tool = wrap_routing_repo_call(req_str, body.get("tool"), "tool")
    args = parse_opt_args(body.get("args"))
    if tool == "get_route_state":
        tid = wrap_routing_repo_call(opt_str, args.get("template_id"), "template_id")
        tpl = wrap_routing_repo_call(opt_str, args.get("template"), "template")
        return run_ro(request, lambda rx: get_route_state(rx, template_id=tid, template=tpl, ctx=ctx))
    if tool == "list_catalog":
        return run_ro(request, lambda rx: list_catalog(rx, ctx=ctx))
    if tool == "get_leg_stats":
        raw_lid = args.get("leg_id") if args.get("leg_id") is not None else args.get("leg")
        lid = wrap_routing_repo_call(req_str, raw_lid, "leg_id")
        win = args["window_seconds"] if "window_seconds" in args else args.get("window", 86400)
        return run_ro(request, lambda rx: get_leg_stats(rx, lid, win, ctx=ctx))
    if tool == "create_draft":
        bv = wrap_routing_repo_call(opt_int, args.get("base_version"), "base_version")
        did_opt = wrap_routing_repo_call(opt_str, args.get("draft_id"), "draft_id")
        res = run_rw(request, lambda tx: create_draft(tx, ctx, base_version=bv, draft_id=did_opt), refresh=False)
        audit_mutation(request, ctx, "create_draft", "draft", str(res.get("draft_id") or res.get("id") or ""), {"base_version": bv})
        return res
    if tool in ("undo_version", "undo"):
        tv = wrap_routing_repo_call(opt_int, args.get("target_version"), "target_version")
        res = run_rw(
            request,
            lambda tx: undo_version(tx, ctx, target_version=tv, publish_ram=False).to_dict(),
            sse_event="routing_committed",
        )
        audit_mutation(request, ctx, "undo_version", "routing", str(res.get("version", "")), {"target_version": tv})
        return res
    did = wrap_routing_repo_call(req_str, args.get("draft_id"), "draft_id")
    if tool == "validate":
        return run_ro(request, lambda rx: validate_draft(rx, did, ctx=ctx).to_dict())
    if tool == "diff":
        return run_ro(request, lambda rx: diff_draft(rx, did, ctx=ctx).to_dict())
    if tool == "simulate":
        return run_sim_ro(request, ctx, did, args)
    if tool == "commit":
        return run_commit_rw(request, ctx, did, args)
    res = run_rw(request, lambda tx: apply_draft_op(tx, ctx, did, tool, args), refresh=False)
    audit_mutation(request, ctx, f"draft_op:{tool}", "draft", did)
    return res
