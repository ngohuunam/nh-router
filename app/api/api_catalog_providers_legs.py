"""Thin Catalog API Adapter: Providers, Legs, Credentials, Reveal & Probe (<= 120 lines)."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Body, Request

from app.api.deps import build_ctx, run_guarded
from app.core.catalog_atoms import (
    catalog_credential_crud, catalog_leg_crud, catalog_provider_crud,
    probe_remote_models_and_health, probe_topup_wallet,
)
from app.db.db_atoms.crypto_aead import decrypt_secret
from app.db.db_atoms.repo_legs_and_credentials import get_credential, get_leg, list_credentials_for_leg, list_legs
from app.db.db_atoms.repo_providers_and_wallets import get_provider

router = APIRouter(tags=["catalog"])


@router.get("/api/providers")
async def api_list_providers(request: Request) -> dict[str, Any]:
    ctx = build_ctx(request)
    return {"providers": run_guarded(lambda: catalog_provider_crud.list_providers_direct(request.app.state.storage, ctx))}

@router.post("/api/providers")
async def api_create_provider(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_provider_crud.create_provider_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, body))

@router.patch("/api/providers/{provider_id}")
async def api_update_provider(request: Request, provider_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_provider_crud.update_provider_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, provider_id, body))

@router.delete("/api/providers/{provider_id}")
async def api_delete_provider(request: Request, provider_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_provider_crud.delete_provider_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, provider_id))

@router.post("/api/providers/{provider_id}/probe")
async def api_probe_provider(request: Request, provider_id: str) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    with request.app.state.storage.read_conn() as conn:
        prov, legs = get_provider(conn, provider_id), list_legs(conn, provider_id)
        creds = list_credentials_for_leg(conn, legs[0]["id"]) if legs else []
    if not prov or not creds:
        return {"ok": False, "error": "provider_or_credential_missing"}
    raw_key = decrypt_secret(creds[0]["secret_ciphertext"])
    return {"ok": True, "balance": await probe_topup_wallet.probe_provider_balance(prov, raw_key), "models": await probe_remote_models_and_health.probe_remote_models(prov, raw_key)}


@router.get("/api/legs")
async def api_list_legs(request: Request) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        return {"legs": list_legs(conn)}


@router.post("/api/legs")
async def api_create_leg(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_leg_crud.create_leg_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, body))


@router.patch("/api/legs/{leg_id}")
async def api_update_leg(request: Request, leg_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_leg_crud.update_leg_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, leg_id, body))


@router.delete("/api/legs/{leg_id}")
async def api_delete_leg(request: Request, leg_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_leg_crud.delete_leg_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, leg_id))


@router.get("/api/legs/{leg_id}/keys")
async def api_list_leg_keys(request: Request, leg_id: str) -> dict[str, Any]:
    build_ctx(request)
    with request.app.state.storage.read_conn() as conn:
        rows = list_credentials_for_leg(conn, leg_id)
    for r in rows:
        r.pop("secret_ciphertext", None)
        r.pop("oauth_refresh_ciphertext", None)
    return {"keys": rows}


@router.post("/api/legs/{leg_id}/keys")
async def api_add_leg_key(request: Request, leg_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_credential_crud.add_credential_direct(
        request.app.state.storage, request.app.state.snapshot_store, ctx, leg_id,
        str(body.get("cred_type") or "api_key"), str(body.get("label") or "Key"),
        str(body.get("secret") or ""), str(body.get("oauth_email") or ""),
    ))


@router.delete("/api/keys/{cred_id}")
async def api_delete_key(request: Request, cred_id: str) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_credential_crud.delete_credential_direct(request.app.state.storage, request.app.state.snapshot_store, ctx, cred_id))


@router.post("/api/keys/{cred_id}/reveal")
async def api_reveal_key(request: Request, cred_id: str, body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    ctx = build_ctx(request, is_write=True)
    return run_guarded(lambda: catalog_credential_crud.reveal_credential_secret(request.app.state.storage, ctx, cred_id, confirmed=bool(body.get("confirmed", False))))


@router.post("/api/keys/{cred_id}/test")
async def api_test_key(request: Request, cred_id: str) -> dict[str, Any]:
    build_ctx(request, is_write=True)
    with request.app.state.storage.read_conn() as conn:
        cred = get_credential(conn, cred_id)
        leg = get_leg(conn, cred["leg_id"]) if cred else None
        prov = get_provider(conn, leg["provider_id"]) if leg else None
    if not cred or not leg or not prov:
        return {"ok": False, "error": "credential_not_found"}
    return await probe_topup_wallet.probe_key_wallet(prov, leg, decrypt_secret(cred["secret_ciphertext"]))
