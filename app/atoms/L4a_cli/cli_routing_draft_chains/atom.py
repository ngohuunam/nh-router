"""[ATOM] L4a_cli/cli_routing_draft_chains — CLI parsers and handlers for draft hook and subchain operations
Layer: L4a_cli
CLI: nhctl draft hook|subchain | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import json
from contextlib import closing
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_template_chains import HOOK_TYPES
from app.atoms.L2_domain.draft_ops_engine import (
    add_hook,
    add_subchain,
    move_hook,
    move_subchain,
    remove_hook,
    remove_subchain,
    update_hook,
)
from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION, CliCommandError, CliResult, open_cli_db


def _parse_opt_json(raw: Any, flag: str) -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw) if raw.strip() else None
    except json.JSONDecodeError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid JSON for {flag}: {exc}") from exc


def _next_cmds(draft_id: str) -> list[str]:
    return [f"nhctl draft validate {draft_id} --json", f"nhctl draft diff {draft_id} --json"]


def _cmd_hook_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    hdrs = _parse_opt_json(getattr(ns, "headers_json", None), "--headers-json")
    with closing(open_cli_db()) as conn:
        data = add_hook(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            hook_type=ns.hook_type,
            mode=ns.mode if ns.mode is not None else "allow",
            time_windows_json=ns.time_windows_json,
            ua_mode=ns.ua_mode,
            user_agent=ns.user_agent,
            headers=hdrs,
            hook_id=ns.hook_id,
            label=ns.label,
            pos=ns.pos,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft hook add")


def _cmd_hook_update(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    kw: dict[str, Any] = {}
    for attr in ("hook_type", "ua_mode", "user_agent", "label", "index", "hook_id", "mode", "time_windows_json"):
        if (val := getattr(ns, attr, None)) is not None:
            kw[attr] = val
    if (raw_h := getattr(ns, "headers_json", None)) is not None:
        kw["headers"] = _parse_opt_json(raw_h, "--headers-json")
    with closing(open_cli_db()) as conn:
        data = update_hook(conn, ctx, ns.draft_id, template_id=ns.template, **kw)
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft hook update")


def _cmd_hook_move(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = move_hook(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            hook_id=ns.hook_id,
            index=ns.index,
            pos=ns.pos,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft hook move")


def _cmd_hook_remove(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = remove_hook(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            hook_id=ns.hook_id,
            index=ns.index,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft hook remove")


def _cmd_subchain_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = add_subchain(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            sub_template_id=ns.sub_template,
            pos=ns.pos,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft subchain add")


def _cmd_subchain_move(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = move_subchain(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            sub_template_id=ns.sub_template,
            index=ns.index,
            pos=ns.pos,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft subchain move")


def _cmd_subchain_remove(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = remove_subchain(
            conn,
            ctx,
            ns.draft_id,
            template_id=ns.template,
            sub_template_id=ns.sub_template,
            index=ns.index,
        )
    return CliResult(data=data, next_suggested_commands=_next_cmds(ns.draft_id), command="draft subchain remove")


def register_chain_commands(dr: Any, common: argparse.ArgumentParser, pcls: type) -> None:
    hk = dr.add_parser("hook", parents=[common], help="Chain hook draft ops").add_subparsers(
        dest="hook_cmd",
        parser_class=pcls,
    )
    ha = hk.add_parser("add", parents=[common])
    ha.add_argument("draft_id")
    ha.add_argument("--template", "--template-id", dest="template", required=True)
    ha.add_argument("--id", "--hook-id", dest="hook_id", default=None)
    ha.add_argument("--hook-type", default="override_ua", help=", ".join(HOOK_TYPES))
    ha.add_argument("--mode", choices=("allow", "block"), default=None)
    ha.add_argument("--time-windows-json", default=None)
    ha.add_argument("--ua-mode", dest="ua_mode", default=None)
    ha.add_argument("--user-agent", dest="user_agent", default=None)
    ha.add_argument("--headers-json", "--headers", dest="headers_json", default=None)
    ha.add_argument("--label", default=None)
    ha.add_argument("--pos", "--position", dest="pos", type=int, default=None)
    ha.set_defaults(handler=_cmd_hook_add, command_name="draft hook add")

    hu = hk.add_parser("update", parents=[common])
    hu.add_argument("draft_id")
    hu.add_argument("--template", "--template-id", dest="template", required=True)
    hu.add_argument("--id", "--hook-id", dest="hook_id", default=None)
    hu.add_argument("--index", type=int, default=None)
    hu.add_argument("--hook-type", default=None, help=", ".join(HOOK_TYPES))
    hu.add_argument("--mode", choices=("allow", "block"), default=None)
    hu.add_argument("--time-windows-json", default=None)
    hu.add_argument("--ua-mode", dest="ua_mode", default=None)
    hu.add_argument("--user-agent", dest="user_agent", default=None)
    hu.add_argument("--headers-json", "--headers", dest="headers_json", default=None)
    hu.add_argument("--label", default=None)
    hu.set_defaults(handler=_cmd_hook_update, command_name="draft hook update")

    hm = hk.add_parser("move", parents=[common])
    hm.add_argument("draft_id")
    hm.add_argument("--template", "--template-id", dest="template", required=True)
    hm.add_argument("--id", "--hook-id", dest="hook_id", default=None)
    hm.add_argument("--index", type=int, default=None)
    hm.add_argument("--pos", "--position", "--to-index", dest="pos", type=int, required=True)
    hm.set_defaults(handler=_cmd_hook_move, command_name="draft hook move")

    hr = hk.add_parser("remove", parents=[common])
    hr.add_argument("draft_id")
    hr.add_argument("--template", "--template-id", dest="template", required=True)
    hr.add_argument("--id", "--hook-id", dest="hook_id", default=None)
    hr.add_argument("--index", type=int, default=None)
    hr.set_defaults(handler=_cmd_hook_remove, command_name="draft hook remove")

    sc = dr.add_parser("subchain", parents=[common], help="Composable sub-chain draft ops").add_subparsers(
        dest="subchain_cmd",
        parser_class=pcls,
    )
    sa = sc.add_parser("add", parents=[common])
    sa.add_argument("draft_id")
    sa.add_argument("--template", "--template-id", dest="template", required=True)
    sa.add_argument("--sub-template", "--sub-template-id", dest="sub_template", required=True)
    sa.add_argument("--pos", "--position", dest="pos", type=int, default=None)
    sa.set_defaults(handler=_cmd_subchain_add, command_name="draft subchain add")

    sm = sc.add_parser("move", parents=[common])
    sm.add_argument("draft_id")
    sm.add_argument("--template", "--template-id", dest="template", required=True)
    sm.add_argument("--sub-template", "--sub-template-id", dest="sub_template", default=None)
    sm.add_argument("--index", type=int, default=None)
    sm.add_argument("--pos", "--position", "--to-index", dest="pos", type=int, required=True)
    sm.set_defaults(handler=_cmd_subchain_move, command_name="draft subchain move")

    sr = sc.add_parser("remove", parents=[common])
    sr.add_argument("draft_id")
    sr.add_argument("--template", "--template-id", dest="template", required=True)
    sr.add_argument("--sub-template", "--sub-template-id", dest="sub_template", default=None)
    sr.add_argument("--index", type=int, default=None)
    sr.set_defaults(handler=_cmd_subchain_remove, command_name="draft subchain remove")
