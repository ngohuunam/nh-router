"""[ATOM] L4a_cli/cli_model_checks — Execute offline model-check CLI commands
Layer: L4a_cli
CLI: nhctl leg check-models | chain check | model-check status|cancel | Tool: none
Tx: none | Inputs: argparse -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import asyncio
import uuid
from contextlib import closing
from typing import Any, Mapping

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.model_check_job_store import (
    ModelCheckJobStore, StoreConflict, StoreGone, StoreQuotaExceeded,
)
from app.atoms.L1_persistence.repo_catalog_creds import get_credential_secret_for_runtime
from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L1_persistence.repo_catalog_providers import get_provider
from app.atoms.L1_persistence.repo_routing_drafts import get_draft
from app.atoms.L1_persistence.repo_routing_snapshot import get_live_routing_state
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L2_domain.model_check_plan import plan_model_check
from app.atoms.L2_domain.routing_overlay_view import build_live_routing_view
from app.atoms.L3_protocol_bridge.model_check_coordinator import run_model_check_job
from app.atoms.L3_protocol_bridge.upstream_model_catalog import list_upstream_models
from app.atoms.L3_protocol_bridge.upstream_model_probe import check_model_http
from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_CONFLICT, EXIT_NOT_FOUND, EXIT_VALIDATION, CliCommandError, CliResult, open_cli_db,
)

# Offline jobs deliberately live only in this process, like the in-memory store contract.
_STORE = ModelCheckJobStore()


def _owner(ctx: InvocationContext) -> tuple[str, str]:
    return str(ctx.principal), str(ctx.actor_id)


def _safe_target(target: Any) -> dict[str, Any]:
    return {"item_id": f"{target.order}:{target.leg_id}", "order": target.order,
            "occurrence_path": list(target.occurrence_path), "leg_id": target.leg_id,
            "provider_id": target.provider_id, "model_id": target.model_id,
            "cred_id": target.credential_id, "cred_label": target.credential_label,
            "protocol": target.protocol, "status": "skipped" if target.status == "skipped" else "queued",
            "skip_reason": target.skip_reason, "leg_revision": target.leg_revision,
            "key_generation": target.key_generation}


def _plan(ns: argparse.Namespace) -> tuple[Any, Any]:
    source = getattr(ns, "source", "live")
    draft_id = getattr(ns, "draft_id", None)
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            view = build_live_routing_view(rx, draft_id=draft_id if source == "draft" else None)
            if source == "draft":
                if not draft_id:
                    raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "--source draft requires --draft-id")
                revision = get_draft(rx, draft_id).draft_revision
            else:
                revision = get_live_routing_state(rx).version
            if ns.top_command == "leg":
                scope, target_id = "leg_model", ns.leg_id
                cred_id = str(ns.cred_id or "").strip()
                if cred_id:
                    leg = view["legs_by_id"].get(target_id)
                    if leg is None:
                        raise LookupError("leg not found")
                    leg["credentials"] = [c for c in leg.get("credentials", ()) if str(c.get("id")) == cred_id]
            else:
                scope, target_id = "chain", ns.template_id
            expected = getattr(ns, "expected_revision", None)
            if expected is not None and str(expected) != str(revision):
                raise StoreConflict("stale source revision; preview again")
            plan = plan_model_check(view, scope=scope, target_id=target_id, source=source,
                                    revision=revision, draft_id=draft_id, now_ts=__import__("time").time())
    return plan, view


def _preview(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    plan, view = _plan(ns)
    if plan.blocked:
        raise CliCommandError(EXIT_VALIDATION, "INVALID_PLAN", "; ".join(plan.errors))
    items = [_safe_target(target) for target in plan.targets]
    listing_complete = None
    warnings: list[str] = []
    if plan.scope == "leg_model":
        target = plan.targets[0]
        listing_complete = "unknown"
        if target.status == "queued" and target.credential_id:
            with closing(open_cli_db()) as conn:
                with read_transaction(conn) as rx:
                    provider = get_provider(rx, target.provider_id)
                    leg = get_leg(rx, target.leg_id, include_credentials=False)
                    cred, secret = get_credential_secret_for_runtime(rx, target.credential_id)
            try:
                catalog = asyncio.run(list_upstream_models(provider, leg, cred, secret))
            except Exception as exc:
                safe_error = redact_secrets(str(exc), known_secrets=(secret,) if secret else ())
                raise CliCommandError(6, "MODEL_LIST_FAILED", safe_error) from exc
            listing_complete = catalog.listing_complete
            items = [{**items[0], "order": i, "item_id": f"{i}:{target.leg_id}", "model_id": model}
                     for i, model in enumerate(catalog.models)]
            if not items:
                warnings.append("provider returned no model IDs")
        else:
            warnings.append("no eligible credential for model listing")
    owner = _owner(ctx)
    rec = _STORE.create_preview(owner, {"scope": plan.scope, "target_id": plan.target_id,
        "source": plan.source, "revision": plan.revision, "draft_id": plan.draft_id,
        "items": items, "listing_complete": listing_complete, "warnings": warnings})
    data = {"preview_id": rec.id, "scope": plan.scope, "source": plan.source,
            "revision": plan.revision, "listing_complete": listing_complete,
            "items": items, "request_count": len(items), "warnings": warnings}
    data["mode"] = "preview"
    return CliResult(data=data, text=__import__("json").dumps(data, ensure_ascii=False), command=ns.command_name)


def _confirmed(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    if not ns.preview_id:
        raise CliCommandError(EXIT_VALIDATION, "PREVIEW_REQUIRED", "--confirm requires --preview-id from a preview")
    owner = _owner(ctx)
    try:
        preview = _STORE.get_preview(owner, ns.preview_id)
    except StoreGone as exc:
        raise CliCommandError(EXIT_NOT_FOUND, "PREVIEW_NOT_FOUND", "Preview is missing or expired in this process") from exc
    current_plan, _ = _plan(ns)
    if current_plan.revision != preview.payload.get("revision"):
        raise CliCommandError(EXIT_CONFLICT, "STALE_PREVIEW", "Source configuration changed; preview again")
    old_items = list(preview.payload.get("items", ()))
    current_items = [_safe_target(target) for target in current_plan.targets]
    def identity(item: Mapping[str, Any]) -> tuple[Any, ...]:
        return (item.get("leg_id"), item.get("cred_id"), item.get("leg_revision"), item.get("key_generation"))
    if not old_items or {identity(item) for item in old_items} != {identity(item) for item in current_items}:
        raise CliCommandError(EXIT_CONFLICT, "STALE_PREVIEW", "Preview targets changed; preview again")
    try:
        job = _STORE.start_job(
            owner, preview.id, ns.client_run_id or uuid.uuid4().hex,
            current_revision=preview.payload.get("revision"),
        )
    except StoreConflict as exc:
        raise CliCommandError(EXIT_CONFLICT, "JOB_CONFLICT", str(exc)) from exc
    except StoreQuotaExceeded as exc:
        raise CliCommandError(EXIT_CONFLICT, "JOB_QUOTA", str(exc)) from exc

    async def runner(item: Mapping[str, Any]) -> Mapping[str, Any]:
        with closing(open_cli_db()) as conn:
            with read_transaction(conn) as rx:
                leg = dict(get_leg(rx, str(item["leg_id"]), include_credentials=False))
                provider = get_provider(rx, str(item["provider_id"]))
                cred, secret = get_credential_secret_for_runtime(rx, str(item.get("cred_id") or ""))
        leg["model_id"] = str(item.get("model_id") or leg.get("model_id") or "")
        revision_mismatch = int(leg.get("entity_revision", -1)) != int(item.get("leg_revision", -2))
        key_mismatch = int(cred.get("key_generation", -1)) != int(item.get("key_generation", -2))
        if revision_mismatch or key_mismatch:
            return {"ok": False, "error": "credential_stale"}
        return await check_model_http(provider, leg, cred, secret, batch_safe=True)

    try:
        asyncio.run(run_model_check_job(_STORE, owner, job.id, runner))
    except KeyboardInterrupt:
        # asyncio.run cancels the coordinator; persist a terminal cancellation for CLI callers.
        try:
            _STORE.cancel_job(owner, job.id)
        except Exception:
            pass
        done = _STORE.get_job(owner, job.id)
        return CliResult(
            data={"id": done.id, "status": done.status, "revision": done.revision},
            command=ns.command_name,
        )
    done = _STORE.get_job(owner, job.id)
    result = {"id": done.id, "status": done.status, "revision": done.revision, **dict(done.payload)}
    if done.status == "timed_out":
        raise CliCommandError(6, "MODEL_CHECK_TIMEOUT", "Model-check job timed out", details=result)
    if int(done.payload.get("failed", 0)):
        raise CliCommandError(6, "MODEL_CHECK_FAILED", "One or more model checks failed", details=result)
    return CliResult(data=result, command=ns.command_name)


def _run(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    if ns.confirm:
        if not ns.preview_id:
            preview = _preview(ns, ctx)
            ns.preview_id = preview.data["preview_id"]
        return _confirmed(ns, ctx)
    return _preview(ns, ctx)


def _status(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    try:
        job = _STORE.get_job(_owner(ctx), ns.job_id)
    except Exception as exc:
        raise CliCommandError(EXIT_NOT_FOUND, "JOB_NOT_FOUND", "Job is missing or belongs to another owner in this process") from exc
    return CliResult(data={"id": job.id, "status": job.status, "revision": job.revision, **dict(job.payload)}, command=ns.command_name)


def _cancel(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    try:
        job = _STORE.cancel_job(_owner(ctx), ns.job_id)
    except Exception as exc:
        raise CliCommandError(EXIT_NOT_FOUND, "JOB_NOT_FOUND", "Job is missing or belongs to another owner in this process") from exc
    return CliResult(data={"id": job.id, "status": job.status, "revision": job.revision}, command=ns.command_name)


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    leg = subparsers.choices["leg"] if "leg" in subparsers.choices else subparsers.add_parser("leg", parents=[common])
    leg_sub = next(action for action in leg._actions if isinstance(action, argparse._SubParsersAction))
    lp = leg_sub.add_parser("check-models", parents=[common], help="Preview or run text checks for provider models")
    lp.add_argument("leg_id")
    lp.add_argument("--cred-id")
    lp.add_argument("--preview", action="store_true")
    lp.add_argument("--confirm", action="store_true")
    lp.add_argument("--preview-id")
    lp.add_argument("--client-run-id")
    lp.add_argument("--wait", action="store_true", help="Wait for the in-process job to reach a terminal status")
    lp.add_argument("--expected-revision", type=int)
    lp.set_defaults(handler=_run, command_name="leg check-models")
    chain = subparsers.add_parser("chain", parents=[common])
    cs = chain.add_subparsers(dest="chain_command")
    cp = cs.add_parser("check", parents=[common])
    cp.add_argument("template_id")
    cp.add_argument("--source", choices=("live", "draft"), default="live")
    cp.add_argument("--draft-id")
    cp.add_argument("--expected-revision", type=int)
    cp.add_argument("--preview", action="store_true")
    cp.add_argument("--confirm", action="store_true")
    cp.add_argument("--preview-id")
    cp.add_argument("--client-run-id")
    cp.add_argument("--wait", action="store_true", help="Wait for the in-process job to reach a terminal status")
    cp.set_defaults(handler=_run, command_name="chain check")
    mc = subparsers.add_parser("model-check")
    ms = mc.add_subparsers(dest="model_check_command")
    for command, handler in (("status", _status), ("cancel", _cancel)):
        p = ms.add_parser(command, parents=[common])
        p.add_argument("job_id")
        p.set_defaults(handler=handler, command_name=f"model-check {command}")
