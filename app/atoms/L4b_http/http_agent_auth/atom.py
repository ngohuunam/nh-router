"""[ATOM] L4b_http/http_agent_auth — Agent authentication, parameter wrappers, simulate and commit helpers
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, draft_id, body Mapping -> Outputs: InvocationContext, dict
"""
from __future__ import annotations

import hmac
import os
from collections.abc import Mapping
from typing import Any

from fastapi import Request

from app.atoms.L0_foundation.principal_auth import (
    ControlPlanePermissionError, InvocationContext, _hdr, is_loopback_client,
    require_draft_access, require_tool_permission, validate_agent_id, verify_same_origin_csrf,
)
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError, RoutingRepoError, get_draft, opt_bool, opt_int, opt_str, req_int, req_str,
)
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L2_domain.routing_selector import simulate
from app.atoms.L3_protocol_bridge.log_event_pipeline import record_http_rejection
from app.atoms.L4b_http.http_health_sse import audit_mutation, diag_db_path, run_ro, run_rw, to_http_error

_AGENT_BLOCKED_HDRS = ("x-api-key", "x-goog-api-key")


def _perm_err(msg: str, principal: str, permission: str) -> Any:
    return to_http_error(ControlPlanePermissionError(msg, principal=principal, permission=permission))


def wrap_routing_repo_call(fn: Any, *a: Any, **kw: Any) -> Any:
    try:
        return fn(*a, **kw)
    except RoutingRepoError as exc:
        raise to_http_error(exc) from exc


def parse_opt_args(v: Any) -> dict[str, Any]:
    if v is None or isinstance(v, Mapping):
        return {} if v is None else dict(v)
    raise to_http_error(RoutingRepoError("args must be an object"))


def require_agent_ctx(request: Request, raw_tool: Any) -> InvocationContext:
    try:
        hdrs = request.headers
        if any(h in hdrs for h in _AGENT_BLOCKED_HDRS):
            raise _perm_err("Proxy API key headers rejected", "proxy_client", "agent:auth")
        ag_tok, adm_tok = os.environ.get("NH_AGENT_TOKEN", "").strip(), os.environ.get("NH_ADMIN_TOKEN", "").strip()
        if ag_tok or adm_tok:
            exp, names = (ag_tok, ("x-agent-token",)) if ag_tok else (adm_tok, ("x-agent-token", "x-admin-token"))
            try:
                vals = [v for v in (_hdr(hdrs, n) for n in names) if v]
                ah = _hdr(hdrs, "authorization")
            except ValueError as exc:
                raise _perm_err("Conflicting agent auth headers", "external_agent", "agent:token") from exc
            if ah.lower().startswith("bearer ") and ah[7:].strip():
                vals.append(ah[7:].strip())
            if len(dict.fromkeys(vals)) > 1:
                raise _perm_err("Conflicting agent auth headers", "external_agent", "agent:token")
            if not vals or not hmac.compare_digest(vals[0].encode("utf-8"), exp.encode("utf-8")):
                raise _perm_err("Valid agent token required", "external_agent", "agent:token")
        else:
            if any(h in hdrs for h in ("authorization", "x-agent-token", "x-admin-token")):
                raise _perm_err("Auth headers rejected in local agent mode", "proxy_client", "agent:auth")
            host = request.client.host if request.client else None
            csrf_ok = verify_same_origin_csrf(hdrs, method="POST", client_host=host, allow_missing_origin=True)
            if not is_loopback_client(host) or not csrf_ok:
                raise _perm_err("Agent endpoint requires local loopback origin", "external_agent", "agent:csrf")
        tool = wrap_routing_repo_call(req_str, raw_tool, "tool")
        ctx = InvocationContext("external_agent", validate_agent_id(hdrs), csrf_verified=True)
        require_tool_permission(ctx, tool)
        return ctx
    except Exception as exc:
        http_exc = to_http_error(exc)
        if http_exc.status_code in (401, 403):
            record_http_rejection(db_path=diag_db_path(request), status_code=http_exc.status_code,
                                  event_code="NH_HTTP_CTRL_REJECTED", source="http_agent_auth", message=str(http_exc.detail),
                                  path=getattr(getattr(request, "url", None), "path", ""), method=getattr(request, "method", ""))
        raise http_exc from exc


def run_sim_ro(request: Request, ctx: InvocationContext, draft_id: str, body: Mapping[str, Any]) -> dict[str, Any]:
    raw_ec = body.get("estimated_context_tokens") if "estimated_context_tokens" in body else body.get("context_tokens")
    raw_mo = body.get("requested_max_output") if "requested_max_output" in body else body.get("max_output")
    ec = wrap_routing_repo_call(opt_int, raw_ec, "estimated_context_tokens")
    mo = wrap_routing_repo_call(opt_int, raw_mo, "requested_max_output")
    raw_trc = body.get("turn_request_count") if "turn_request_count" in body else body.get("turn_requests")
    trc = wrap_routing_repo_call(opt_int, raw_trc, "turn_request_count")
    has_tool = wrap_routing_repo_call(opt_bool, body.get("has_tool"), "has_tool", default=False)
    raw_rt = body.get("request_type") if body.get("request_type") is not None else body.get("type")
    def _sim(rx: Any) -> dict[str, Any]:
        d = get_draft(rx, draft_id)
        require_draft_access(ctx, d.owner_principal, mutate=False)
        if d.status != "open":
            raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
        return simulate(
            rx, draft_id=draft_id, client=body.get("client"), client_id=body.get("client_id"),
            template=body.get("template"), template_id=body.get("template_id"),
            requested_model=body.get("requested_model") or body.get("model"),
            request_type=str(raw_rt or "TEXT_TOOL"), has_tool=has_tool,
            estimated_context_tokens=0 if ec is None else ec, requested_max_output=mo,
            simulated_failures=body.get("simulated_failures"), turn_request_count=0 if trc is None else trc,
        ).to_dict()
    return run_ro(request, _sim)


def run_commit_rw(request: Request, ctx: InvocationContext, draft_id: str, src: Mapping[str, Any]) -> dict[str, Any]:
    bv = wrap_routing_repo_call(req_int, src.get("base_version"), "base_version")
    rev = wrap_routing_repo_call(opt_int, src.get("draft_revision") if "draft_revision" in src else src.get("revision"), "draft_revision")
    summary = wrap_routing_repo_call(opt_str, src.get("summary"), "summary") or ""
    res = run_rw(request, lambda tx: commit_draft(
        tx, ctx, draft_id, base_version=bv, draft_revision=rev, summary=summary, publish_ram=False,
    ).to_dict(), sse_event="routing_committed")
    audit_mutation(request, ctx, "commit_draft", "routing", draft_id, {"version": res.get("version"), "summary": summary})
    return res
