"""[ATOM] L4b_http/http_backup_apply — Bound admin restore apply adapter
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, token, digest, revision -> Outputs: restore receipt
"""
from __future__ import annotations

import asyncio
import json
import secrets
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.atoms.L0_foundation.principal_rbac import Permission
from app.atoms.L2_domain.backup_coordination import RestoreCoordinator
from app.atoms.L2_domain.backup_restore_flow import RestoreFlowError, apply_restore
from app.atoms.L4b_http.http_backup_preflight.atom import _store
from app.atoms.L4b_http.http_control_support import (
    audit_mutation, emit_sse_event, get_db_path, get_snapshot_store,
    no_store_json, require_control_ctx, to_http_error,
)
from app.config import get_settings

router = APIRouter()


def _admin(request: Request):
    ctx = require_control_ctx(request, Permission.CLIENT_MUTATE)
    if ctx.principal != "ui_admin":
        raise HTTPException(403, "Backup administration requires UI admin identity")
    return ctx


async def _apply_body(request: Request) -> dict:
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > 16 * 1024:
            raise HTTPException(413, "Apply request is too large")
        chunks.append(chunk)
    raw = b"".join(chunks)
    def unique(pairs):
        body = {}
        for key, value in pairs:
            if key in body:
                raise ValueError("Duplicate JSON field")
            body[key] = value
        return body
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(400, "Apply request must be valid JSON") from exc
    fields = {"preflight_token", "archive_sha256", "target_revision", "confirm_digest"}
    if not isinstance(body, dict) or set(body) != fields or any(not isinstance(body[key], str) for key in fields):
        raise HTTPException(400, "Apply request fields are invalid")
    return body


@router.post("/api/backup/apply")
async def apply_backup(request: Request):
    ctx = _admin(request)
    body = await _apply_body(request)
    store = _store(request)
    with store.lock:
        store.purge(time.time())
        pending = store.pending
        if pending is None or not secrets.compare_digest(pending.token, body["preflight_token"]):
            raise HTTPException(409, "Preflight is missing, expired, or already consumed")
        if pending.principal != ctx.principal or pending.actor != ctx.actor_id:
            raise HTTPException(403, "Preflight belongs to another administrator")
        digest = pending.preflight.archive_sha256
        if any(not secrets.compare_digest(body[key], digest) for key in ("archive_sha256", "confirm_digest")):
            raise HTTPException(409, "Archive digest confirmation does not match preflight")
        if body["target_revision"] != pending.preflight.target_revision:
            raise HTTPException(409, "Target revision does not match preflight")
        if pending.applying:
            raise HTTPException(409, "Restore is already in progress")
        pending.applying = True
    db_path = get_db_path(request)
    settings = get_settings()
    data_dir = Path(getattr(request.app.state, "data_dir", settings.data_dir))
    coordinator = getattr(request.app.state, "backup_coordinator", None) or RestoreCoordinator(db_path)
    try:
        receipt = await asyncio.to_thread(apply_restore, pending.payload, pending.preflight,
            target_db=db_path, data_dir=data_dir, principal=f"{ctx.principal}:{ctx.actor_id}",
            operation_id=uuid.uuid4().hex, coordinator=coordinator, snapshot_store=get_snapshot_store(request),
            journal_path=Path(getattr(request.app.state, "backup_journal_path", data_dir / "backup_restore_journal.json")))
    except Exception as exc:
        with store.lock:
            if store.pending is pending:
                store.pending = None
        if isinstance(exc, RestoreFlowError) and exc.code in {"target_revision_stale", "preflight_stale", "preflight_expired"}:
            raise HTTPException(409, exc.code) from exc
        raise to_http_error(exc) from exc
    with store.lock:
        if store.pending is pending:
            store.pending = None
    result = {"operation_id": receipt.operation_id, "archive_sha256": receipt.archive_sha256,
        "persisted": receipt.persisted, "runtime_synced": receipt.runtime_synced,
        "recovery_required": receipt.recovery_required, "log_preserved": receipt.log_preserved,
        "browser_pending": receipt.browser_pending, "browser_failed": receipt.browser_failed}
    if receipt.persisted:
        audit_mutation(request, ctx, "apply_backup_restore", "backup", receipt.operation_id,
            {"archive_sha256": receipt.archive_sha256, "runtime_synced": receipt.runtime_synced})
        emit_sse_event(request, "backup_restore_committed", {"operation_id": receipt.operation_id,
            "archive_sha256": receipt.archive_sha256, "runtime_synced": receipt.runtime_synced})
    return no_store_json(result)
