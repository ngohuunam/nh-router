"""[ATOM] L4b_http/http_model_check_start — Validate previews and start model-check jobs
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: request, preview and callbacks -> Outputs: started job JSON
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from fastapi import Request

from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore, StoreConflict
from app.atoms.L4b_http.http_control_support import no_store_json, to_http_error


async def start_data(request: Request, body: Mapping[str, Any], ctx: Any, helpers: Any,
                     probe: Callable[..., Awaitable[Mapping[str, Any]]]) -> Any:
    who, jobs = helpers.owner(ctx), helpers.store(request)
    record = jobs.get_preview(who, str(body.get("preview_id") or ""))
    payload = record.payload
    validation = {key: payload.get(key) for key in (
        "scope", "source", "draft_id", "leg_id", "template_id", "expected_version",
        "expected_revision", "cred_id", "include_disabled",
    )}
    current, _ = helpers.current_plan(request, validation)
    if current.revision != payload.get("revision"):
        raise StoreConflict("preview source revision changed")
    old = list(payload.get("items", ()))
    now = [helpers.safe_item(target) for target in current.targets]
    if payload.get("scope") == "leg_models":
        def identity(item: Mapping[str, Any]) -> tuple[Any, ...]:
            return (item.get("leg_id"), item.get("cred_id"), item.get("leg_revision"), item.get("key_generation"))
        if not old or {identity(item) for item in old} != {identity(item) for item in now}:
            raise StoreConflict("preview target changed")
    else:
        def identity(item: Mapping[str, Any]) -> tuple[Any, ...]:
            return (item.get("item_id"), item.get("leg_id"), item.get("provider_id"), item.get("model_id"),
                    tuple(item.get("occurrence_path") or ()), item.get("cred_id"), item.get("leg_revision"),
                    item.get("key_generation"), item.get("status"), item.get("skip_reason"))
        if [identity(item) for item in old] != [identity(item) for item in now]:
            raise StoreConflict("preview target changed")
    if len(old) > 200:
        raise ValueError("A model check job supports at most 200 items")
    timeout = body.get("timeout_s", 30.0)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= float(timeout) <= 120:
        raise ValueError("timeout_s must be between 1 and 120 seconds")
    job = jobs.start_job(who, record.id, str(body.get("client_run_id") or ""),
                         current_revision=payload.get("revision"))
    if job.id not in request.app.state.model_check_tasks:
        spawn(request, helpers, jobs, who, job.id, float(timeout), probe)
    return no_store_json(helpers.job_json(job), 202)


def spawn(request: Request, helpers: Any, jobs: ModelCheckJobStore, who: tuple[str, str],
          job_id: str, timeout_s: float, probe: Callable[..., Awaitable[Mapping[str, Any]]]) -> None:
    task = asyncio.create_task(helpers.execute(request, jobs, who, job_id, timeout_s, probe))
    tasks = request.app.state.model_check_tasks
    tasks[job_id] = task
    task.add_done_callback(lambda done: tasks.pop(job_id, None) if tasks.get(job_id) is done else None)


def mapped_error(exc: Exception) -> Exception:
    from fastapi import HTTPException
    from app.atoms.L1_persistence.model_check_job_store import StoreGone, StoreNotFound, StoreQuotaExceeded
    if isinstance(exc, StoreConflict):
        return HTTPException(status_code=409, detail={"code": "stale_preview", "message": str(exc)})
    if isinstance(exc, StoreGone):
        return HTTPException(status_code=410, detail={"code": "preview_expired", "message": str(exc)})
    if isinstance(exc, StoreQuotaExceeded):
        return HTTPException(status_code=429, detail={"code": "job_quota", "message": str(exc)})
    if isinstance(exc, StoreNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    return to_http_error(exc)


async def cancel_tasks(request: Request) -> None:
    tasks = tuple(getattr(request.app.state, "model_check_tasks", {}).values())
    for task in tasks:
        if not task.done():
            task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
