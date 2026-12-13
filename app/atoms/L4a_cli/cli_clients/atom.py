"""[ATOM] L4a_cli/cli_clients — CLI commands for client lifecycle, token rotation, and masking
Layer: L4a_cli
CLI: nhctl client | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing, suppress
from typing import Any

from app.atoms.L0_foundation.principal_auth import (
    InvocationContext,
    Permission,
    has_permission,
    require_permission,
)
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogNotFoundError,
    CatalogValidationError,
    create_client,
    delete_client,
    list_clients,
    rotate_client_token,
    update_client,
)
from app.atoms.L1_persistence.repo_routing_drafts import list_templates
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L1_persistence.ui_users_store import prune_client_owner
from app.atoms.L4a_cli.cli_client_continuity import register_continuity
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    notify_daemon_reload,
    open_cli_db,
)
from app.config import get_settings


def _parse_bool(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    s = str(raw or "").strip().lower()
    if s in {"true", "1", "yes", "on"}:
        return True
    if s in {"false", "0", "no", "off"}:
        return False
    raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid boolean for --enabled: {raw!r}")


def _resolve_template_id(conn: sqlite3.Connection, ref: str) -> str:
    key = ref.strip()
    if not key:
        raise CatalogValidationError("template is required")
    tpls = list_templates(conn)
    for t in tpls:
        if t.id == key:
            return t.id
    for t in tpls:
        if t.name == key:
            return t.id
    raise CatalogNotFoundError(f"Template not found: {key}")


def _cmd_client_list(_ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    if not (
        has_permission(ctx, Permission.CLIENTS_READ_MASKED)
        or has_permission(ctx, Permission.CLIENTS_READ_TOKENS)
    ):
        require_permission(ctx, Permission.CLIENTS_READ_MASKED)
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            rows = list_clients(rx, None)
    return CliResult(
        data={"clients": rows},
        next_suggested_commands=['nhctl client add --name "<Name>" --template <tpl_id> --json'],
        command="client list",
    )


def _cmd_client_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CLIENT_MUTATE)
    name = str(ns.name or "").strip()
    if not name:
        raise CatalogValidationError("name is required")
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            tpl_id = _resolve_template_id(tx, str(ns.template or ""))
            payload: dict[str, Any] = {"name": name, "text_tool_template": tpl_id}
            if ns.id:
                payload["id"] = ns.id
            created = create_client(tx, payload)
    return CliResult(
        data={**created, **notify_daemon_reload()},
        next_suggested_commands=[f"nhctl client toggle {created['id']} --enabled false --json"],
        command="client add",
    )


def _cmd_client_toggle(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CLIENT_MUTATE)
    enabled = _parse_bool(ns.enabled)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            updated = update_client(tx, ns.client_id, {"enabled": enabled})
    return CliResult(data={**updated, **notify_daemon_reload()}, command="client toggle")


def _cmd_client_rotate(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CLIENT_MUTATE)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            rotated = rotate_client_token(tx, ns.client_id)
    return CliResult(data={**rotated, **notify_daemon_reload()}, command="client rotate-token")


def _cmd_client_delete(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CLIENT_MUTATE)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            delete_client(tx, ns.client_id)
    with suppress(OSError):
        prune_client_owner(get_settings().ui_users_path, ns.client_id)
    return CliResult(
        data={"deleted": True, "client_id": ns.client_id, **notify_daemon_reload()},
        command="client delete",
    )


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    cl = subparsers.add_parser("client", parents=[common], help="Manage proxy clients").add_subparsers(
        dest="client_cmd",
        parser_class=pcls,
    )
    cl.add_parser("list", parents=[common]).set_defaults(handler=_cmd_client_list, command_name="client list")
    pa = cl.add_parser("add", parents=[common])
    pa.add_argument("--name", required=True)
    pa.add_argument("--template", required=True)
    pa.add_argument("--id", default=None)
    pa.set_defaults(handler=_cmd_client_add, command_name="client add")
    pt = cl.add_parser("toggle", parents=[common])
    pt.add_argument("client_id")
    pt.add_argument("--enabled", required=True)
    pt.set_defaults(handler=_cmd_client_toggle, command_name="client toggle")
    pr = cl.add_parser("rotate-token", parents=[common])
    pr.add_argument("client_id")
    pr.set_defaults(handler=_cmd_client_rotate, command_name="client rotate-token")
    pd = cl.add_parser("delete", parents=[common])
    pd.add_argument("client_id")
    pd.set_defaults(handler=_cmd_client_delete, command_name="client delete")
    register_continuity(cl, common)
