"""[ATOM] cli/cli_atoms/cli_clients — Lệnh CLI quản trị Clients & Token.
CLI: nhctl client list|add|toggle|rotate-token|delete | Tool: none | Spec: UI-SPEC.md §15
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.cli.cli_atoms.cli_state_and_schema import notify_daemon_reload_if_running
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.catalog_atoms.catalog_client_crud import (
    create_client_direct,
    delete_client_direct,
    list_clients_for_admin,
    rotate_client_token_direct,
    toggle_client_direct,
)
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def register_commands(subparsers: Any) -> None:
    p_cli = subparsers.add_parser("client", help="Quản trị Clients")
    sub = p_cli.add_subparsers(dest="subcmd")

    p_list = sub.add_parser("list")
    p_list.set_defaults(cmd_name="client.list", handler=lambda ns, st, ss, ctx: {"clients": list_clients_for_admin(st, ctx)})

    p_add = sub.add_parser("add")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--text-template", default="tpl-chuan")
    def _h_add(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = create_client_direct(st, ss, ctx, ns.name, ns.text_template)
        notify_daemon_reload_if_running(st)
        return res
    p_add.set_defaults(cmd_name="client.add", handler=_h_add)

    p_tog = sub.add_parser("toggle")
    p_tog.add_argument("--id", required=True)
    p_tog.set_defaults(cmd_name="client.toggle", handler=lambda ns, st, ss, ctx: toggle_client_direct(st, ss, ctx, ns.id))

    p_rot = sub.add_parser("rotate-token")
    p_rot.add_argument("--id", required=True)
    p_rot.set_defaults(cmd_name="client.rotate_token", handler=lambda ns, st, ss, ctx: rotate_client_token_direct(st, ss, ctx, ns.id))

    p_del = sub.add_parser("delete")
    p_del.add_argument("--id", required=True)
    p_del.set_defaults(cmd_name="client.delete", handler=lambda ns, st, ss, ctx: delete_client_direct(st, ss, ctx, ns.id))
