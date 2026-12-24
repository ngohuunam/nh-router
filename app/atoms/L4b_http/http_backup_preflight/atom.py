"""[ATOM] L4b_http/http_backup_preflight — Bounded admin archive upload and bound preflight
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, ZIP bytes -> Outputs: preflight DTO and opaque token
"""
from __future__ import annotations

import asyncio
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.atoms.L0_foundation.principal_rbac import Permission
from app.atoms.L2_domain.backup_preflight import BackupPreflight, preflight_restore
from app.atoms.L4b_http.http_control_support import get_db_path, no_store_json, require_control_ctx, to_http_error
from app.config import get_settings

MAX_UPLOAD = 256 * 1024 * 1024
TTL_SECONDS = 900
router = APIRouter()


@dataclass
class PendingBackup:
    token: str
    payload: bytes
    preflight: BackupPreflight
    principal: str
    actor: str
    expires: float
    applying: bool = False


class BackupPreflightStore:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.pending: PendingBackup | None = None
        self.uploading = False

    def purge(self, now: float) -> None:
        if self.pending and self.pending.expires <= now and not self.pending.applying:
            self.pending = None


def _store(request: Request) -> BackupPreflightStore:
    store = getattr(request.app.state, "backup_preflight_store", None)
    if store is None:
        store = request.app.state.backup_preflight_store = BackupPreflightStore()
    return store


async def _body(request: Request) -> bytes:
    length = request.headers.get("content-length", "")
    if length:
        try:
            if int(length) > MAX_UPLOAD or int(length) < 0:
                raise HTTPException(413, "Backup upload exceeds 256 MiB")
        except ValueError as exc:
            raise HTTPException(400, "Invalid Content-Length") from exc
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_UPLOAD:
            raise HTTPException(413, "Backup upload exceeds 256 MiB")
        chunks.append(chunk)
    if not size:
        raise HTTPException(400, "Backup archive is empty")
    return b"".join(chunks)


def _admin(request: Request):
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    if ctx.principal != "ui_admin":
        raise HTTPException(403, "Backup administration requires UI admin identity")
    return ctx


@router.post("/api/backup/preflight")
async def preflight_backup(request: Request):
    ctx = _admin(request)
    store = _store(request)
    with store.lock:
        store.purge(time.time())
        if store.pending is not None or store.uploading:
            raise HTTPException(429, "A backup preflight is already pending")
        store.uploading = True
    try:
        payload = await _body(request)
        db_path = get_db_path(request)
        data_dir = Path(getattr(request.app.state, "data_dir", get_settings().data_dir))
        owner = f"{ctx.principal}:{ctx.actor_id}"
        try:
            item = await asyncio.to_thread(preflight_restore, payload, target_db=db_path, data_dir=data_dir,
                                           key=get_settings().secret_key or None, principal=owner, ttl_s=TTL_SECONDS)
        except Exception as exc:
            raise to_http_error(exc) from exc
        with store.lock:
            token = secrets.token_urlsafe(32)
            store.pending = PendingBackup(token, payload, item, ctx.principal, ctx.actor_id, time.time() + TTL_SECONDS)
    finally:
        with store.lock:
            store.uploading = False
    body = {"preflight_token": token, "archive_sha256": item.archive_sha256,
            "target_revision": item.target_revision, "expires_at": item.expires_at,
            "coverage": item.coverage, "diff": item.diff, "warnings": list(item.warnings),
            "log_preserved": item.log_preserved, "browser": "absent", "requires_same_key": item.requires_same_key}
    return no_store_json(body)
