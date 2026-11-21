"""[ATOM] cli/cli_atoms/cli_providers_and_wallets — Lệnh CLI quản trị Provider & ví.
CLI: nhctl provider list|add|update|toggle|delete | Tool: none | Spec: UI-SPEC.md §12, §13.1
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.cli.cli_atoms.cli_state_and_schema import notify_daemon_reload_if_running
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.catalog_atoms.catalog_provider_crud import (
    create_provider_direct,
    delete_provider_direct,
    list_providers_direct,
    toggle_provider_direct,
    update_provider_direct,
)
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def register_commands(subparsers: Any) -> None:
    p_prov = subparsers.add_parser("provider", help="Quản trị Providers (lưu thẳng catalog)")
    sub = p_prov.add_subparsers(dest="subcmd")

    p_list = sub.add_parser("list")
    p_list.set_defaults(cmd_name="provider.list", handler=lambda ns, st, ss, ctx: {"providers": list_providers_direct(st, ctx)})

    p_add = sub.add_parser("add")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--base-url", required=True)
    p_add.add_argument("--prefix", default=None)
    p_add.add_argument("--protocol", default="openai")
    p_add.add_argument("--auth-mode", default="api_key")
    p_add.add_argument("--billing-mode", default="topup")
    def _h_add(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = create_provider_direct(st, ss, ctx, {
            "name": ns.name, "base_url": ns.base_url, "prefix": ns.prefix,
            "protocol": ns.protocol, "auth_mode": ns.auth_mode, "billing_mode": ns.billing_mode,
        })
        notify_daemon_reload_if_running(st)
        return res
    p_add.set_defaults(cmd_name="provider.add", handler=_h_add)

    p_upd = sub.add_parser("update")
    p_upd.add_argument("--id", required=True)
    p_upd.add_argument("--name", default=None)
    p_upd.add_argument("--base-url", default=None)
    def _h_upd(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        fields = {k: v for k, v in (("name", ns.name), ("base_url", ns.base_url)) if v is not None}
        res = update_provider_direct(st, ss, ctx, ns.id, fields)
        notify_daemon_reload_if_running(st)
        return res
    p_upd.set_defaults(cmd_name="provider.update", handler=_h_upd)

    p_tog = sub.add_parser("toggle")
    p_tog.add_argument("--id", required=True)
    def _h_tog(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = toggle_provider_direct(st, ss, ctx, ns.id)
        notify_daemon_reload_if_running(st)
        return res
    p_tog.set_defaults(cmd_name="provider.toggle", handler=_h_tog)

    p_del = sub.add_parser("delete")
    p_del.add_argument("--id", required=True)
    def _h_del(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = delete_provider_direct(st, ss, ctx, ns.id)
        notify_daemon_reload_if_running(st)
        return res
    p_del.set_defaults(cmd_name="provider.delete", handler=_h_del)
