"""[ATOM] cli/cli_atoms/cli_legs_and_keys — Lệnh CLI quản trị Leg & Credentials.
CLI: nhctl leg add|toggle|delete|stats | nhctl key add|delete|reveal | Tool: get_leg_stats | Spec: UI-SPEC.md §12, §13.2
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.cli.cli_atoms.cli_state_and_schema import notify_daemon_reload_if_running
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.catalog_atoms.catalog_credential_crud import (
    add_credential_direct,
    delete_credential_direct,
    reveal_credential_secret,
)
from app.core.catalog_atoms.catalog_leg_crud import (
    create_leg_direct,
    delete_leg_direct,
    toggle_leg_direct,
)
from app.core.control_plane import dispatch_agent_tool
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def register_commands(subparsers: Any) -> None:
    p_leg = subparsers.add_parser("leg", help="Quản trị Legs (lưu thẳng catalog)")
    l_sub = p_leg.add_subparsers(dest="subcmd")

    p_ladd = l_sub.add_parser("add")
    p_ladd.add_argument("--provider", required=True)
    p_ladd.add_argument("--model", required=True)
    p_ladd.add_argument("--name", default=None)
    p_ladd.add_argument("--id", default=None)
    def _h_ladd(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = create_leg_direct(st, ss, ctx, {"provider_id": ns.provider, "model_id": ns.model, "name": ns.name, "id": ns.id})
        notify_daemon_reload_if_running(st)
        return res
    p_ladd.set_defaults(cmd_name="leg.add", handler=_h_ladd)

    p_ltog = l_sub.add_parser("toggle")
    p_ltog.add_argument("--id", required=True)
    p_ltog.set_defaults(cmd_name="leg.toggle", handler=lambda ns, st, ss, ctx: toggle_leg_direct(st, ss, ctx, ns.id))

    p_ldel = l_sub.add_parser("delete")
    p_ldel.add_argument("--id", required=True)
    p_ldel.set_defaults(cmd_name="leg.delete", handler=lambda ns, st, ss, ctx: delete_leg_direct(st, ss, ctx, ns.id))

    p_lstat = l_sub.add_parser("stats")
    p_lstat.add_argument("--id", required=True)
    p_lstat.add_argument("--window", default="24h")
    p_lstat.set_defaults(cmd_name="leg.stats", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "get_leg_stats", {"leg_id": ns.id, "window": ns.window}))

    p_key = subparsers.add_parser("key", help="Quản trị API Keys & OAuth")
    k_sub = p_key.add_subparsers(dest="subcmd")

    p_kadd = k_sub.add_parser("add")
    p_kadd.add_argument("--leg", required=True)
    p_kadd.add_argument("--secret", required=True)
    p_kadd.add_argument("--label", default="key-1")
    p_kadd.add_argument("--type", dest="cred_type", default="api_key")
    def _h_kadd(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = add_credential_direct(st, ss, ctx, ns.leg, ns.cred_type, ns.label, ns.secret)
        notify_daemon_reload_if_running(st)
        return res
    p_kadd.set_defaults(cmd_name="key.add", handler=_h_kadd)

    p_kdel = k_sub.add_parser("delete")
    p_kdel.add_argument("--id", required=True)
    p_kdel.set_defaults(cmd_name="key.delete", handler=lambda ns, st, ss, ctx: delete_credential_direct(st, ss, ctx, ns.id))

    p_krev = k_sub.add_parser("reveal")
    p_krev.add_argument("--id", required=True)
    p_krev.add_argument("--confirm", action="store_true")
    p_krev.set_defaults(cmd_name="key.reveal", handler=lambda ns, st, ss, ctx: reveal_credential_secret(st, ctx, ns.id, confirmed=ns.confirm))
