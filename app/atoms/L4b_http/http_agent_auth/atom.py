"""[ATOM] L4b_http/http_agent_auth — Agent authentication for /api/agent/tool gateway
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, tool name -> Outputs: InvocationContext
"""
from __future__ import annotations

import hmac
import os
from typing import Any

from fastapi import Request

from app.atoms.L0_foundation.principal_auth import (
    ControlPlanePermissionError,
    InvocationContext,
    _hdr,
    is_loopback_client,
    require_tool_permission,
    validate_agent_id,
    verify_same_origin_csrf,
)
from app.atoms.L1_persistence.repo_routing_drafts import req_str
from app.atoms.L3_protocol_bridge.log_event_pipeline import record_http_rejection
from app.atoms.L4b_http.http_health_sse import diag_db_path, to_http_error
from app.atoms.L4b_http.http_routing_sim import wrap_routing_repo_call

_AGENT_BLOCKED_HDRS = ("x-api-key", "x-goog-api-key")


def _perm_err(msg: str, principal: str, permission: str) -> Any:
    return to_http_error(ControlPlanePermissionError(msg, principal=principal, permission=permission))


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
            record_http_rejection(
                db_path=diag_db_path(request),
                status_code=http_exc.status_code,
                event_code="NH_HTTP_CTRL_REJECTED",
                source="http_agent_auth",
                message=str(http_exc.detail),
                path=getattr(getattr(request, "url", None), "path", ""),
                method=getattr(request, "method", ""),
            )
        raise http_exc from exc
