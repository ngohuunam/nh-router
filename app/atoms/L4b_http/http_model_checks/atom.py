"""[ATOM] L4b_http/http_model_checks — Authenticated model-check preview and job API
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request and JSON -> Outputs: safe preview/job JSON
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L3_protocol_bridge.upstream_model_catalog import list_upstream_models
from app.atoms.L3_protocol_bridge.upstream_model_probe import check_model_http
from app.atoms.L4b_http.http_control_support import no_store_json, require_control_ctx
from app.atoms.L4b_http.http_model_check_jobs import atom as jobs
from app.atoms.L4b_http.http_model_check_preview import atom as preview_jobs
from app.atoms.L4b_http.http_model_check_start import atom as start_jobs

router = APIRouter()


@router.post("/api/model-checks/preview")
async def preview(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    try:
        return await preview_jobs.preview_data(request, body, ctx, jobs, list_upstream_models)
    except Exception as exc:
        raise start_jobs.mapped_error(exc) from exc


@router.post("/api/model-checks")
async def start(request: Request, body: dict[str, Any] = Body(...)) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    try:
        return await start_jobs.start_data(request, body, ctx, jobs, check_model_http)
    except Exception as exc:
        raise start_jobs.mapped_error(exc) from exc


@router.get("/api/model-checks/{job_id}")
def get_job(request: Request, job_id: str) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_READ)
    try:
        return no_store_json(jobs.job_json(jobs.store(request).get_job(jobs.owner(ctx), job_id)))
    except Exception as exc:
        raise start_jobs.mapped_error(exc) from exc


@router.get("/api/model-checks")
def list_jobs(request: Request, active: bool = False) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_READ)
    records = jobs.store(request).list_jobs(jobs.owner(ctx), active_only=active)
    return no_store_json({"jobs": [jobs.job_json(job) for job in records]})


@router.post("/api/model-checks/{job_id}/cancel")
async def cancel(request: Request, job_id: str) -> JSONResponse:
    ctx = require_control_ctx(request, Permission.CATALOG_MUTATE)
    store, who = jobs.store(request), jobs.owner(ctx)
    try:
        job = store.cancel_job(who, job_id)
        if job.status == "cancelling":
            from app.atoms.L3_protocol_bridge.model_check_coordinator import cancel_model_check_task
            await cancel_model_check_task(request.app.state.model_check_tasks.get(job_id))
        return no_store_json(jobs.job_json(store.get_job(who, job_id)))
    except Exception as exc:
        raise start_jobs.mapped_error(exc) from exc
