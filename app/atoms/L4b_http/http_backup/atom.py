"""[ATOM] L4b_http/http_backup — Admin backup download
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request -> Outputs: no-store ZIP response
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from app.atoms.L0_foundation.principal_rbac import Permission
from app.atoms.L4b_http.http_control_support import get_db_path, require_control_ctx, to_http_error
from app.atoms.L1_persistence.backup_snapshot import export_backup
from app.config import get_settings

router = APIRouter()


def _admin(request: Request, permission: Permission = Permission.CATALOG_READ) -> None:
    ctx = require_control_ctx(request, permission)
    if ctx.principal != "ui_admin":
        raise HTTPException(403, "Backup administration requires UI admin identity")


@router.get("/api/backup/export")
async def download_backup(request: Request) -> Response:
    _admin(request)
    db_path = get_db_path(request)
    data_dir = Path(getattr(request.app.state, "data_dir", get_settings().data_dir))
    try:
        archive = await asyncio.to_thread(export_backup, db_path, data_dir)
    except Exception as exc:
        raise to_http_error(exc) from exc
    return Response(archive, media_type="application/zip", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="nh-router-backup.zip"',
        "Content-Length": str(len(archive)),
    })


@router.post("/api/backup/export")
async def download_portable_backup(request: Request) -> Response:
    _admin(request, Permission.KEY_REVEAL)
    db_path = get_db_path(request)
    settings = get_settings()
    data_dir = Path(getattr(request.app.state, "data_dir", settings.data_dir))
    try:
        archive = await asyncio.to_thread(
            export_backup, db_path, data_dir, portable=True, key=settings.secret_key or None,
        )
    except Exception as exc:
        raise to_http_error(exc) from exc
    return Response(archive, media_type="application/zip", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="nh-router-portable-backup.zip"',
        "Content-Length": str(len(archive)),
    })
