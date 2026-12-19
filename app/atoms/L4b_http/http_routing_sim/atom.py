"""[ATOM] L4b_http/http_routing_sim — Shared HTTP routing repo wrappers, simulation, and commit helpers
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, InvocationContext, draft_id, body Mapping -> Outputs: dict
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from fastapi import Request

from app.atoms.L0_foundation.principal_auth import InvocationContext, require_draft_access
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError,
    RoutingRepoError,
    get_draft,
    opt_bool,
    opt_int,
    opt_str,
    req_int,
)
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L2_domain.routing_selector import simulate
from app.atoms.L4b_http.http_health_sse import audit_mutation, run_ro, run_rw, to_http_error


def wrap_routing_repo_call(fn: Any, *a: Any, **kw: Any) -> Any:
    try:
        return fn(*a, **kw)
    except RoutingRepoError as exc:
        raise to_http_error(exc) from exc


def parse_opt_args(v: Any) -> dict[str, Any]:
    if v is None or isinstance(v, Mapping):
        return {} if v is None else dict(v)
    raise to_http_error(RoutingRepoError("args must be an object"))


def run_sim_ro(
    request: Request,
    ctx: InvocationContext,
    draft_id: str | None,
    body: Mapping[str, Any],
) -> dict[str, Any]:
    raw_ec = body.get("estimated_context_tokens") if "estimated_context_tokens" in body else body.get("context_tokens")
    raw_mo = body.get("requested_max_output") if "requested_max_output" in body else body.get("max_output")
    ec = wrap_routing_repo_call(opt_int, raw_ec, "estimated_context_tokens")
    mo = wrap_routing_repo_call(opt_int, raw_mo, "requested_max_output")
    raw_trc = body.get("turn_request_count") if "turn_request_count" in body else body.get("turn_requests")
    trc = wrap_routing_repo_call(opt_int, raw_trc, "turn_request_count")
    has_tool = wrap_routing_repo_call(opt_bool, body.get("has_tool"), "has_tool", default=False)
    tls = wrap_routing_repo_call(opt_str, body.get("turn_limit_scope"), "turn_limit_scope")
    at_utc = body.get("at_utc")
    if at_utc is not None:
        try:
            if isinstance(at_utc, bool) or not isinstance(at_utc, (int, float)):
                raise ValueError("not a number")
            datetime.fromtimestamp(at_utc, timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise to_http_error(RoutingRepoError("at_utc must be finite, representable UTC epoch seconds")) from exc
    raw_rt = body.get("request_type") if body.get("request_type") is not None else body.get("type")

    def _sim(rx: Any) -> dict[str, Any]:
        if draft_id is not None:
            d = get_draft(rx, draft_id)
            require_draft_access(ctx, d.owner_principal, mutate=False)
            if d.status != "open":
                raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
        return simulate(
            rx,
            draft_id=draft_id,
            client=body.get("client"),
            client_id=body.get("client_id"),
            template=body.get("template"),
            template_id=body.get("template_id"),
            requested_model=body.get("requested_model") or body.get("model"),
            request_type=str(raw_rt or "TEXT_TOOL"),
            has_tool=has_tool,
            estimated_context_tokens=0 if ec is None else ec,
            requested_max_output=mo,
            simulated_failures=body.get("simulated_failures"),
            at_utc=at_utc,
            turn_request_count=0 if trc is None else trc,
            turn_limit_scope=tls,
        ).to_dict()

    return run_ro(request, _sim)


def run_commit_rw(
    request: Request,
    ctx: InvocationContext,
    draft_id: str,
    src: Mapping[str, Any],
) -> dict[str, Any]:
    bv = wrap_routing_repo_call(req_int, src.get("base_version"), "base_version")
    raw_rev = src.get("draft_revision") if "draft_revision" in src else src.get("revision")
    rev = wrap_routing_repo_call(opt_int, raw_rev, "draft_revision")
    summary = wrap_routing_repo_call(opt_str, src.get("summary"), "summary") or ""
    res = run_rw(
        request,
        lambda tx: commit_draft(
            tx,
            ctx,
            draft_id,
            base_version=bv,
            draft_revision=rev,
            summary=summary,
            publish_ram=False,
        ).to_dict(),
        sse_event="routing_committed",
    )
    audit_mutation(request, ctx, "commit_draft", "routing", draft_id, {"version": res.get("version"), "summary": summary})
    return res
