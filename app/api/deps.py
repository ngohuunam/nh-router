"""Shared HTTP dependency helpers for thin API adapters (no SQL, no business logic)."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import HTTPException, Request

from app.core.auth_atoms.csrf_and_ticket_guard import verify_same_origin_headers
from app.core.auth_atoms.invocation_context import ControlPlanePermissionError, InvocationContext
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ConflictError, NotFoundError


def build_ctx(request: Request, *, is_write: bool = False) -> InvocationContext:
    settings = request.app.state.settings
    csrf_ok = verify_same_origin_headers(
        request.headers.get("origin"),
        request.headers.get("referer"),
        request.headers.get("sec-fetch-site"),
        settings.local_origin_regex,
    )
    if is_write and not csrf_ok:
        raise HTTPException(status_code=403, detail="Cross-origin write rejected (CSRF/Same-Origin)")
    agent_id = request.headers.get("x-agent-caller")
    if agent_id:
        return InvocationContext(principal="external_agent", actor_id=agent_id.strip()[:64], csrf_verified=csrf_ok)
    return InvocationContext(principal="ui_admin", actor_id="web-ui", csrf_verified=csrf_ok)


def run_guarded(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except ControlPlanePermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except BadParamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
