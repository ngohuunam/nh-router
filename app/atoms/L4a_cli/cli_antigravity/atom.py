"""[ATOM] L4a_cli/cli_antigravity — CLI commands for Antigravity BYOM surface status, sync, and unsync
Layer: L4a_cli
CLI: nhctl antigravity | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
from contextlib import closing
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_antigravity_settings import (
    ensure_antigravity_client,
    get_antigravity_settings,
    update_antigravity_settings,
)
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.antigravity_surface_sync import (
    apply_antigravity_sync,
    get_antigravity_sync_status,
    remove_antigravity_sync,
)
from app.atoms.L4a_cli.cli_runtime import CliResult, notify_daemon_reload, open_cli_db
from app.config import get_settings


def _cmd_status(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    cfg = get_settings()
    port = int(ns.port) if ns.port is not None else int(cfg.port)
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            ag_cfg = get_antigravity_settings(rx)
            snap = rebuild_snapshot_from_db(rx)
    status = get_antigravity_sync_status(snap, router_port=port, data_dir=cfg.data_dir)
    return CliResult(data={"settings": ag_cfg, **status}, command="antigravity status")


def _cmd_sync(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    cfg = get_settings()
    port = int(ns.port) if ns.port is not None else int(cfg.port)
    patch: dict[str, Any] = {}
    if ns.client_id is not None:
        patch["client_id"] = ns.client_id
    if ns.unlock_orchestrator is not None:
        patch["unlock_orchestrator"] = bool(ns.unlock_orchestrator)
    if ns.model_prefix is not None:
        patch["model_prefix"] = ns.model_prefix
    if ns.ide_settings_path is not None:
        patch["ide_settings_path"] = ns.ide_settings_path
    if ns.cli_settings_path is not None:
        patch["cli_settings_path"] = ns.cli_settings_path

    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            ag_cfg = update_antigravity_settings(tx, patch) if patch else get_antigravity_settings(tx)
            cli_row = ensure_antigravity_client(tx, client_id=str(ag_cfg["client_id"]))
            client_token = str(cli_row["token"])
            snap = rebuild_snapshot_from_db(tx)
        res = apply_antigravity_sync(snap, client_token=client_token, router_port=port, data_dir=cfg.data_dir)
        with transaction(conn) as tx:
            ag_cfg = update_antigravity_settings(tx, {"enabled": True, "client_id": str(cli_row["id"])})

    return CliResult(
        data={"client_id": ag_cfg["client_id"], "settings": ag_cfg, **res, **notify_daemon_reload()},
        command="antigravity sync",
    )


def _cmd_unsync(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    cfg = get_settings()
    port = int(ns.port) if ns.port is not None else int(cfg.port)
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            snap = rebuild_snapshot_from_db(rx)
    res = remove_antigravity_sync(snap, router_port=port, data_dir=cfg.data_dir)
    return CliResult(data=res, command="antigravity unsync")


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    ag = subparsers.add_parser("antigravity", parents=[common], help="Manage Antigravity BYOM surface sync").add_subparsers(
        dest="antigravity_cmd",
        parser_class=pcls,
    )
    st = ag.add_parser("status", parents=[common])
    st.add_argument("--port", type=int, default=None)
    st.set_defaults(handler=_cmd_status, command_name="antigravity status")

    sy = ag.add_parser("sync", parents=[common])
    sy.add_argument("--client", "--client-id", dest="client_id", default=None)
    sy.add_argument("--unlock-orchestrator", dest="unlock_orchestrator", action=argparse.BooleanOptionalAction, default=None)
    sy.add_argument("--model-prefix", default=None)
    sy.add_argument("--ide-settings-path", default=None)
    sy.add_argument("--cli-settings-path", default=None)
    sy.add_argument("--port", type=int, default=None)
    sy.set_defaults(handler=_cmd_sync, command_name="antigravity sync")

    un = ag.add_parser("unsync", parents=[common])
    un.add_argument("--port", type=int, default=None)
    un.set_defaults(handler=_cmd_unsync, command_name="antigravity unsync")
