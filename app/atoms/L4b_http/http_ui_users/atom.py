"""[ATOM] L4b_http/http_ui_users — HTTP endpoints for UI user profiles and client_id ownership
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, JSON payloads -> Outputs: JSONResponse
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence.ui_users_store import (
    create_ui_user,
    delete_ui_user,
    load_ui_users,
    rename_ui_user,
    set_client_owner,
)
from app.atoms.L4b_http.http_control_support import (
    audit_mutation,
    no_store_json,
    require_control_ctx,
    to_http_error,
)
from app.config import get_settings

router = APIRouter()


def _store_path(request: Request) -> Path:
    return getattr(request.app.state, "ui_users_path", None) or get_settings().ui_users_path


@router.get("/api/ui/users")
def get_ui_users(request: Request) -> JSONResponse:
    require_control_ctx(request, Permission.STATE_READ)
    try:
        return no_store_json(load_ui_users(_store_path(request)))
    except Exception as exc:
        raise to_http_error(exc) from exc


@router.post("/api/ui/users")
def post_ui_user(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    try:
        user, store = create_ui_user(_store_path(request), body.get("name", ""), body.get("id"))
    except Exception as exc:
        raise to_http_error(exc) from exc
    audit_mutation(request, ctx, "create_ui_user", "ui_user", user["id"], {"name": user["name"]})
    return no_store_json({"user": user, **store})


@router.patch("/api/ui/users/{user_id}")
def patch_ui_user(request: Request, user_id: str, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    try:
        user, store = rename_ui_user(_store_path(request), user_id, body.get("name", ""))
    except Exception as exc:
        raise to_http_error(exc) from exc
    audit_mutation(request, ctx, "rename_ui_user", "ui_user", user["id"], {"name": user["name"]})
    return no_store_json({"user": user, **store})


@router.delete("/api/ui/users/{user_id}")
def remove_ui_user(request: Request, user_id: str) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    try:
        store = delete_ui_user(_store_path(request), user_id)
    except Exception as exc:
        raise to_http_error(exc) from exc
    audit_mutation(request, ctx, "delete_ui_user", "ui_user", user_id)
    return no_store_json(store)


@router.patch("/api/ui/client-owners/{client_id}")
def patch_client_owner(request: Request, client_id: str, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    if "user_id" not in body:
        raise to_http_error(ValueError("user_id is required"))
    uid = body.get("user_id")
    try:
        store = set_client_owner(_store_path(request), client_id, uid)
    except Exception as exc:
        raise to_http_error(exc) from exc
    audit_mutation(request, ctx, "set_client_owner", "client", client_id, {"user_id": uid or ""})
    return no_store_json(store)
