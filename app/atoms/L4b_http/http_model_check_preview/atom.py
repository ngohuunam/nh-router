"""[ATOM] L4b_http/http_model_check_preview — Build safe model-check previews
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: request, plan and listing callback -> Outputs: preview response
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from typing import Any

from fastapi import Request

from app.atoms.L1_persistence.repo_catalog_creds import get_credential_secret_for_runtime
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4b_http.http_control_support import get_db_path, no_store_json


async def preview_data(request: Request, body: Mapping[str, Any], ctx: Any,
                       helpers: Any, list_models: Callable[..., Awaitable[Any]]) -> Any:
    plan, view = helpers.current_plan(request, body)
    if plan.blocked:
        return no_store_json({"error": "invalid_plan", "errors": list(plan.errors)}, 422)
    if len(plan.targets) > 200:
        return no_store_json({"error": "too_many_items", "message": "A model check job supports at most 200 items"}, 422)
    complete, warnings = None, []
    if plan.scope == "leg_model":
        target = plan.targets[0]
        if target.status == "queued":
            leg, provider = view["legs_by_id"][target.leg_id], view["providers_by_id"][target.provider_id]
            if target.credential_id:
                with read_transaction(get_db_path(request)) as rx:
                    cred, secret = get_credential_secret_for_runtime(rx, target.credential_id)
            elif provider.get("extra", {}).get("auth_optional") is True:
                cred, secret = {"id": "", "leg_id": target.leg_id, "cred_type": "api_key"}, ""
            else:
                raise ValueError("No eligible credential for model listing")
            catalog = await list_models(provider, leg, cred, secret)
            complete = catalog.listing_complete
            if not catalog.models:
                warnings.append("provider returned no model IDs")
            plan = replace(plan, targets=tuple(replace(target, model_id=model) for model in catalog.models))
        else:
            complete, warnings = "unknown", ["no eligible credential for model listing"]
    items = [helpers.safe_item(target) for target in plan.targets]
    payload = {"scope": body.get("scope"), "target_id": plan.target_id, "source": plan.source,
               "revision": plan.revision, "draft_id": plan.draft_id, "leg_id": body.get("leg_id"),
               "template_id": body.get("template_id"), "expected_version": body.get("expected_version"),
               "expected_revision": body.get("expected_revision"), "cred_id": body.get("cred_id"),
               "include_disabled": plan.include_disabled, "items": items,
               "listing_complete": complete, "warnings": warnings}
    record = helpers.store(request).create_preview(helpers.owner(ctx), payload, current_revision=plan.revision)
    return no_store_json({"preview_id": record.id, "expires_at": record.expires_at,
                          "scope": record.payload["scope"], "source": plan.source, "revision": plan.revision,
                          "listing_complete": complete, "items": items, "request_count": len(items), "warnings": warnings})
