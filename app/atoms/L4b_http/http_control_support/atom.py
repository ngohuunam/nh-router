"""[ATOM] L4b_http/http_control_support — Shared HTTP state accessors, RBAC/CSRF guard, error mapper, RO/RW wrappers
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, callback fn -> Outputs: JSON/dict or HTTPException
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.crypto_aead import CryptoError, redact_secrets
from app.atoms.L0_foundation.principal_auth import (
    ControlPlanePermissionError, InvocationContext, Permission,
    SseTicketStore, build_ui_admin_context, require_permission,
)
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore, get_default_store
from app.atoms.L1_persistence.sqlite_tx import SqliteTxError, read_transaction, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import SseHub
from app.atoms.L3_protocol_bridge.log_event_pipeline import audit_control_mutation, record_http_rejection
from app.config import get_settings

LOGGER = logging.getLogger(__name__)
_BLOCKED_LOCAL_HDRS = ("authorization", "x-api-key", "x-goog-api-key", "x-agent-id", "x-agent-token")
_EXC_HTTP = (
    (CryptoError, 500), (PermissionError, 403), (LookupError, 404), ((ValueError, TypeError, OverflowError), 400), (SqliteTxError, 503),
)
def no_store_json(data: Any, status_code: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status_code, headers={"Cache-Control": "no-store"})

def get_db_path(request: Request) -> Path | str:
    return getattr(request.app.state, "db_path", None) or get_settings().db_path

def diag_db_path(request: Request) -> Path | str | None:
    app = request.scope.get("app") if hasattr(request, "scope") else getattr(request, "app", None)
    db = getattr(getattr(app, "state", None), "db_path", None) if app is not None else None
    p = db or get_settings().db_path
    return p if (str(p) == ":memory:" or (isinstance(p, str) and p.startswith("file:")) or Path(p).exists()) else None

def get_snapshot_store(request: Request) -> SnapshotStore:
    return getattr(request.app.state, "snapshot_cache", None) or get_default_store()

def get_sse_hub(request: Request) -> SseHub:
    if (hub := getattr(request.app.state, "sse_hub", None)) is None:
        hub = request.app.state.sse_hub = SseHub()
    return hub

def get_sse_tickets(request: Request) -> SseTicketStore:
    if (st := getattr(request.app.state, "sse_tickets", None)) is None:
        st = request.app.state.sse_tickets = SseTicketStore()
    return st

def to_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    st = getattr(exc, "http_status", None)
    code = st if isinstance(st, int) and not isinstance(st, bool) else next((c for t, c in _EXC_HTTP if isinstance(exc, t)), 500)
    if code >= 500 and code != 503:
        LOGGER.exception("Unhandled control-plane error: %s", redact_secrets(str(exc) or type(exc).__name__))
        return HTTPException(status_code=code, detail="Internal server error")
    msg = redact_secrets(str(exc) or type(exc).__name__)
    errs = getattr(exc, "errors", None)
    detail: Any = {"errors": [redact_secrets(str(e)) for e in errs], "message": msg} if errs else msg
    return HTTPException(status_code=code, detail=detail)

def require_control_ctx(request: Request, permission: Permission | str | None = None) -> InvocationContext:
    try:
        if not os.environ.get("NH_ADMIN_TOKEN", "").strip() and any(h in request.headers for h in _BLOCKED_LOCAL_HDRS):
            raise ControlPlanePermissionError(
                "External auth headers rejected when NH_ADMIN_TOKEN is unset", principal="proxy_client", permission="ui:admin",
            )
        ctx = build_ui_admin_context(request.headers, method=request.method, client_host=request.client.host if request.client else None)
        if permission is not None:
            require_permission(ctx, permission)
        return ctx
    except Exception as exc:
        http_exc = to_http_error(exc)
        if http_exc.status_code in (401, 403):
            record_http_rejection(
                db_path=diag_db_path(request), status_code=http_exc.status_code, event_code="NH_HTTP_CTRL_REJECTED",
                source="http_control_support", message=str(http_exc.detail),
                path=getattr(getattr(request, "url", None), "path", ""), method=getattr(request, "method", ""),
            )
        raise http_exc from exc

def audit_mutation(
    request: Request, ctx: InvocationContext, action: str, target_type: str, target_id: str = "", summary: Any = None,
) -> None:
    audit_control_mutation(db_path=diag_db_path(request), actor=f"{ctx.principal}:{ctx.actor_id}",
                           action=action, target_type=target_type, target_id=target_id, summary=summary)

def emit_sse_event(request: Request, event: str, data: Mapping[str, Any] | None = None) -> int:
    return get_sse_hub(request).broadcast(event, data)

def run_ro(request: Request, fn: Callable[[Any], Any]) -> Any:
    try:
        with read_transaction(get_db_path(request)) as rx:
            return fn(rx)
    except Exception as exc:
        raise to_http_error(exc) from exc

def run_rw(request: Request, fn: Callable[[Any], Any], *, refresh: bool = True, sse_event: str | None = None) -> Any:
    try:
        db_path = get_db_path(request)
        with transaction(db_path) as tx:
            res = fn(tx)
        if refresh:
            snap = get_snapshot_store(request).refresh_snapshot_from_db(db_path, force=True)
            if sse_event:
                emit_sse_event(request, sse_event, {"routing_version": snap.version, "catalog_revision": snap.catalog_rev})
        elif sse_event:
            emit_sse_event(request, sse_event, {})
        return res
    except Exception as exc:
        raise to_http_error(exc) from exc
