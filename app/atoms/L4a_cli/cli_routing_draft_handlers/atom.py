"""[ATOM] L4a_cli/cli_routing_draft_handlers — CLI handlers for state, draft ops, verify, simulate, commit, apply, undo
Layer: L4a_cli
CLI: nhctl state|draft|version | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import json
from contextlib import closing
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, require_draft_access, require_tool_permission
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError, get_draft
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.draft_ops_engine import apply_draft_op, create_draft, get_route_state
from app.atoms.L2_domain.draft_verify_commit import commit_draft, diff_draft, undo_version, validate_draft
from app.atoms.L2_domain.routing_selector import simulate
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_NOT_FOUND,
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    notify_daemon_reload,
    open_cli_db,
)

_DRAFT_OP_KEYS: dict[str, tuple[str, ...]] = {
    "create_template": ("template_id", "name"),
    "clone_template": ("source", "new_id", "name"),
    "rename_template": ("template_id", "name"),
    "reorder_templates": ("order",),
    "delete_template": ("template_id",),
    "assign_template": ("client", "request_type", "template"),
    "set_route_policy": ("client", "request_type", "policies"),
    "stage_client_changes": ("client", "name", "delete"),
    "add_leg": ("template", "leg", "pos"),
    "remove_leg": ("template", "leg"),
    "move_leg": ("template", "leg", "pos"),
    "set_attribute": ("leg", "template", "attr", "value", "expected_revision"),
    "set_error_script": ("leg", "preset", "rules_json", "expected_revision"),
    "discard_draft": (),
}


def _parse_json_arg(raw: str, flag_name: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid JSON for {flag_name}: {exc}") from exc


def _cmd_state_show(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = get_route_state(conn, template_id=ns.template, ctx=ctx)
    return CliResult(
        data=data,
        next_suggested_commands=[f"nhctl draft create --base-version {data['version']} --json"],
        command="state show",
    )


def _cmd_draft_create(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = create_draft(conn, ctx, base_version=ns.base_version)
    did = data["draft_id"]
    return CliResult(
        data=data,
        next_suggested_commands=[f"nhctl draft validate {did} --json", f"nhctl draft diff {did} --json"],
        command="draft create",
    )


def _cmd_draft_op(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    args = {k: v for k in _DRAFT_OP_KEYS[ns.tool_id] if (v := getattr(ns, k, None)) is not None}
    if ns.tool_id == "set_route_policy":
        args["policies"] = _parse_json_arg(ns.policies, "--policies-json")
        if not isinstance(args["policies"], list):
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "--policies-json must be a JSON array")
    with closing(open_cli_db()) as conn:
        data = apply_draft_op(conn, ctx, ns.draft_id, ns.tool_id, args)
    nxt = (
        ["nhctl state show --json"]
        if ns.tool_id == "discard_draft"
        else [f"nhctl draft validate {ns.draft_id} --json", f"nhctl draft diff {ns.draft_id} --json"]
    )
    return CliResult(data=data, next_suggested_commands=nxt, command=ns.command_name)


def _cmd_draft_validate(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = validate_draft(conn, ns.draft_id, ctx=ctx).to_dict()
    return CliResult(
        data=data,
        next_suggested_commands=[
            f"nhctl draft simulate {ns.draft_id} --template <tid> --json",
            f"nhctl draft diff {ns.draft_id} --json",
        ],
        command="draft validate",
    )


def _cmd_draft_simulate(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_tool_permission(ctx, "simulate")
    failures = _parse_json_arg(ns.failures_json, "--failures-json") if ns.failures_json is not None else None
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            d = get_draft(rx, ns.draft_id)
            require_draft_access(ctx, d.owner_principal, mutate=False)
            if d.status != "open":
                raise RoutingConflictError(f"Draft {ns.draft_id} is {d.status}, expected 'open'")
            res = simulate(
                rx,
                draft_id=ns.draft_id,
                client=ns.client,
                template=ns.template,
                requested_model=ns.model,
                request_type=ns.request_type,
                has_tool=bool(ns.has_tool),
                estimated_context_tokens=ns.context_tokens,
                requested_max_output=ns.max_output,
                simulated_failures=failures,
                at_utc=getattr(ns, "at_utc", None),
                turn_request_count=int(getattr(ns, "turn_requests", 0) or 0),
                turn_limit_scope=getattr(ns, "turn_limit_scope", None),
            )
    return CliResult(
        data=res.to_dict(),
        next_suggested_commands=[f"nhctl draft diff {ns.draft_id} --json"],
        command="draft simulate",
    )


def _cmd_draft_diff(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = diff_draft(conn, ns.draft_id, ctx=ctx).to_dict()
    cmd = f"nhctl draft commit {ns.draft_id} --base-version {data['base_version']} --revision {data['draft_revision']} --json"
    return CliResult(data=data, next_suggested_commands=[cmd], command="draft diff")


def _cmd_draft_commit(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = commit_draft(
            conn,
            ctx,
            ns.draft_id,
            base_version=ns.base_version,
            draft_revision=ns.revision,
            summary=ns.summary,
        ).to_dict()
    return CliResult(
        data={**data, **notify_daemon_reload()},
        next_suggested_commands=["nhctl state show --json"],
        command="draft commit",
    )


def _cmd_draft_apply(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_tool_permission(ctx, "create_draft")
    if ns.commit:
        require_tool_permission(ctx, "commit")
    p = Path(ns.file)
    if not p.exists():
        raise CliCommandError(EXIT_NOT_FOUND, "FILE_NOT_FOUND", f"Plan file not found: {ns.file}")
    if not p.is_file():
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Plan path is not a file: {ns.file}")
    try:
        plan = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Failed to read plan JSON: {exc}") from exc
    if not isinstance(plan, dict) or not isinstance((ops := plan.get("ops")), list):
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "Plan JSON must be an object with an 'ops' list")
    for idx, op in enumerate(ops):
        if not isinstance(op, dict) or not isinstance(op.get("tool"), str) or not op["tool"].strip():
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid op[{idx}]: missing 'tool' string")
        if op.get("args") is not None and not isinstance(op["args"], dict):
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid op[{idx}]: 'args' must be an object")

    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            base_ver = ns.base_version if ns.base_version is not None else plan.get("base_version")
            if base_ver is None:
                base_ver = get_route_state(tx, ctx=ctx)["version"]
            created = create_draft(tx, ctx, base_version=base_ver)
            did, rev = created["draft_id"], created["draft_revision"]
            for op in ops:
                rev = apply_draft_op(tx, ctx, did, op["tool"].strip(), op.get("args") or {})["draft_revision"]
            val = validate_draft(tx, did, ctx=ctx)
            diff = diff_draft(tx, did, ctx=ctx)
            if ns.commit:
                eff_sum = ns.summary if ns.summary is not None else str(plan.get("summary") or "")
                c_res = commit_draft(
                    tx,
                    ctx,
                    did,
                    base_version=created["base_version"],
                    draft_revision=rev,
                    summary=eff_sum,
                )

    if ns.commit:
        out = {
            **c_res.to_dict(),
            "committed": True,
            "ops_applied": len(ops),
            "validation": val.to_dict(),
            "diff": diff.to_dict(),
            **notify_daemon_reload(),
        }
        return CliResult(data=out, next_suggested_commands=["nhctl state show --json"], command="draft apply")
    out = {
        "committed": False,
        "draft_id": did,
        "base_version": created["base_version"],
        "draft_revision": rev,
        "ops_applied": len(ops),
        "validation": val.to_dict(),
        "diff": diff.to_dict(),
    }
    nxt = f"nhctl draft commit {did} --base-version {created['base_version']} --revision {rev} --json"
    return CliResult(data=out, next_suggested_commands=[nxt], command="draft apply")


def _cmd_version_undo(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = undo_version(conn, ctx, target_version=ns.target_version).to_dict()
    return CliResult(
        data={**data, **notify_daemon_reload()},
        next_suggested_commands=["nhctl state show --json"],
        command="version undo",
    )


def _add(
    grp: Any,
    common: argparse.ArgumentParser,
    name: str,
    handler: Any,
    cmd: str,
    *opts: tuple[tuple[str, ...], dict[str, Any]],
    tool: str | None = None,
    has_id: bool = True,
) -> None:
    p = grp.add_parser(name, parents=[common])
    if has_id:
        p.add_argument("draft_id")
    for flags, kw in opts:
        p.add_argument(*flags, **kw)
    p.set_defaults(handler=handler, command_name=cmd, **({"tool_id": tool} if tool else {}))
