"""[ATOM] L4b_http/http_model_check_jobs — Shared HTTP model-check job helpers
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: request, plan and job callbacks -> Outputs: safe job state
"""
from __future__ import annotations

import copy
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from fastapi import Request

from app.atoms.L1_persistence.model_check_job_store import (
    ModelCheckJobStore, StoreConflict,
)
from app.atoms.L1_persistence.repo_catalog_creds import get_credential_secret_for_runtime
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L2_domain.model_check_plan import plan_model_check
from app.atoms.L2_domain.routing_overlay_view import build_live_routing_view
from app.atoms.L3_protocol_bridge.model_check_coordinator import run_model_check_job
from app.atoms.L4b_http.http_control_support import get_db_path


def store(request: Request) -> ModelCheckJobStore:
    current = getattr(request.app.state, "model_check_store", None)
    if current is None:
        current = ModelCheckJobStore()
        request.app.state.model_check_store = current
        request.app.state.model_check_tasks = {}
    return current


def owner(ctx: Any) -> tuple[str, str]:
    return str(ctx.principal), str(ctx.actor_id)


def safe_item(target: Any) -> dict[str, Any]:
    return {"item_id": f"{target.order}:{target.leg_id}", "order": target.order,
            "occurrence_path": list(target.occurrence_path), "leg_id": target.leg_id,
            "provider_id": target.provider_id, "model_id": target.model_id,
            "cred_id": target.credential_id, "cred_label": target.credential_label,
            "protocol": target.protocol, "source_revision": target.source_revision,
            "status": "skipped" if target.status == "skipped" else "queued",
            "skip_reason": target.skip_reason, "leg_revision": target.leg_revision,
            "key_generation": target.key_generation}


def current_plan(request: Request, body: Mapping[str, Any]) -> tuple[Any, Any]:
    source = str(body.get("source") or "live")
    draft_id = str(body.get("draft_id") or "").strip() or None
    scope = str(body.get("scope") or "")
    target_id = str(body.get("leg_id") or "") if scope == "leg_models" else str(body.get("template_id") or "")
    with read_transaction(get_db_path(request)) as rx:
        view = build_live_routing_view(rx, draft_id=draft_id if source == "draft" else None)
        revision = int(body.get("expected_revision", -1)) if source == "draft" else int(body.get("expected_version", -1))
        if source == "draft":
            from app.atoms.L1_persistence.repo_routing_drafts import get_draft
            if get_draft(rx, draft_id or "").draft_revision != revision:
                raise StoreConflict("stale draft revision")
        else:
            from app.atoms.L1_persistence.repo_routing_snapshot import get_live_routing_state
            if get_live_routing_state(rx).meta.current_version != revision:
                raise StoreConflict("stale routing version")
        if scope == "leg_models":
            if target_id not in view["legs_by_id"]:
                raise LookupError("leg not found")
            cred_id = str(body.get("cred_id") or "").strip()
            if cred_id:
                view = copy.deepcopy(view)
                leg = view["legs_by_id"][target_id]
                leg["credentials"] = [cred for cred in leg.get("credentials", ())
                                       if str(cred.get("id") or cred.get("cred_id") or "") == cred_id]
        plan = plan_model_check(view, scope="leg_model" if scope == "leg_models" else "chain",
                                target_id=target_id, source=source, revision=revision,
                                draft_id=draft_id, include_disabled=bool(body.get("include_disabled", False)),
                                now_ts=time.time())
    return plan, view


async def execute(request: Request, jobs: ModelCheckJobStore, who: tuple[str, str], job_id: str,
                  timeout_s: float, probe: Callable[..., Awaitable[Mapping[str, Any]]]) -> None:
    job = jobs.get_job(who, job_id)

    async def runner(item: Mapping[str, Any]) -> Mapping[str, Any]:
        with read_transaction(get_db_path(request)) as rx:
            from app.atoms.L1_persistence.repo_catalog_legs import get_leg
            from app.atoms.L1_persistence.repo_catalog_providers import get_provider
            leg = dict(get_leg(rx, str(item["leg_id"]), include_credentials=False))
            provider = get_provider(rx, str(item["provider_id"]))
            cred, secret = get_credential_secret_for_runtime(rx, str(item.get("cred_id") or ""))
        leg["model_id"] = str(item.get("model_id") or leg.get("model_id") or "")
        leg_revision = int(leg.get("entity_revision", -1))
        key_generation = int(cred.get("key_generation", -1))
        if leg_revision != int(item.get("leg_revision", -2)) or key_generation != int(item.get("key_generation", -2)):
            return {"ok": False, "error": "credential_stale", "reply": ""}
        return await probe(provider, leg, cred, secret, timeout_s=timeout_s, batch_safe=True)

    await run_model_check_job(jobs, who, job_id, runner)


def plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): plain(child) for key, child in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(child) for child in value]
    return value


def job_json(job: Any) -> dict[str, Any]:
    return {**plain(job.payload), "id": job.id, "status": job.status, "revision": job.revision,
            "started_at": job.started_at, "expires_at": job.expires_at}

