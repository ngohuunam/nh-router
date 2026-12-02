"""[ATOM] L4a_cli/cli_oauth_chatgpt — CLI commands for ChatGPT Codex OAuth login, auth.json import, usage, and models
Layer: L4a_cli
CLI: nhctl oauth chatgpt | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from contextlib import closing
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.codex_oauth_flow import get_codex_oauth_manager, import_codex_auth_file
from app.atoms.L3_protocol_bridge.codex_quota_client import fetch_codex_models, fetch_codex_usage
from app.atoms.L3_protocol_bridge.codex_token_refresh import load_and_refresh_codex_cred, save_codex_oauth_credential
from app.atoms.L4a_cli.cli_runtime import CliResult, notify_daemon_reload, open_cli_db
from app.config import get_settings


def _cmd_login(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            get_leg(rx, ns.leg_id, include_credentials=False)
    mgr = get_codex_oauth_manager()

    def _on_complete(toks: dict[str, Any]) -> str:
        with closing(open_cli_db()) as conn:
            with transaction(conn) as tx:
                cr = save_codex_oauth_credential(tx, ns.leg_id, toks)
        notify_daemon_reload()
        return str(cr["id"])

    try:
        st = mgr.start(ns.leg_id, on_complete=_on_complete)
    except (RuntimeError, OSError) as exc:
        raise ValueError(str(exc)) from exc
    if st.get("authorize_url"):
        print(f"Complete ChatGPT sign-in: {st['authorize_url']}", file=sys.stderr, flush=True)
        if not ns.no_browser:
            webbrowser.open(str(st["authorize_url"]))
    deadline = time.monotonic() + max(0.0, float(ns.timeout))
    try:
        while time.monotonic() < deadline:
            cur = mgr.status()
            if not cur.get("active"):
                if cur.get("status") != "completed":
                    raise ValueError("ChatGPT OAuth sign-in did not complete")
                return CliResult(data={**cur, **notify_daemon_reload()}, command="oauth chatgpt login")
            time.sleep(0.25)
        raise ValueError("ChatGPT OAuth sign-in timed out")
    finally:
        if mgr.status().get("active") or time.monotonic() >= deadline:
            mgr.cancel()


def _cmd_import_codex(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    parsed = import_codex_auth_file(Path(ns.path) if ns.path else None)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            cred = save_codex_oauth_credential(tx, ns.leg_id, parsed, label=str(ns.label or ""))
    return CliResult(
        data={
            "credential": cred,
            "account_id": parsed["account_id"],
            "plan_type": parsed["plan_type"],
            "email": parsed["email"],
            **notify_daemon_reload(),
        },
        command="oauth chatgpt import-codex",
    )


def _cmd_status(_ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    return CliResult(data=get_codex_oauth_manager().status(), command="oauth chatgpt status")


def _cmd_usage(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    acc, acct_id = load_and_refresh_codex_cred(get_settings().db_path, ns.cred_id)
    usage = fetch_codex_usage(acc, acct_id, cache_key=ns.cred_id, force=bool(ns.force))
    return CliResult(data={"cred_id": ns.cred_id, "usage": usage}, command="oauth chatgpt usage")


def _cmd_models(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_READ)
    acc, acct_id = load_and_refresh_codex_cred(get_settings().db_path, ns.cred_id)
    models = fetch_codex_models(acc, acct_id, cache_key=ns.cred_id, force=bool(ns.force))
    return CliResult(data={"cred_id": ns.cred_id, "models": models}, command="oauth chatgpt models")


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    oa = subparsers.add_parser("oauth", parents=[common], help="OAuth credential management").add_subparsers(
        dest="oauth_provider", parser_class=pcls,
    )
    cg = oa.add_parser("chatgpt", parents=[common], help="ChatGPT Codex OAuth").add_subparsers(
        dest="oauth_cmd", parser_class=pcls,
    )
    lg = cg.add_parser("login", parents=[common])
    lg.add_argument("--leg", "--leg-id", dest="leg_id", required=True)
    lg.add_argument("--no-browser", action="store_true")
    lg.add_argument("--wait", action="store_true", help="Compatibility flag; login always waits for completion")
    lg.add_argument("--timeout", type=float, default=180.0)
    lg.set_defaults(handler=_cmd_login, command_name="oauth chatgpt login")

    im = cg.add_parser("import-codex", parents=[common])
    im.add_argument("--leg", "--leg-id", dest="leg_id", required=True)
    im.add_argument("--path", default=None)
    im.add_argument("--label", default="")
    im.set_defaults(handler=_cmd_import_codex, command_name="oauth chatgpt import-codex")

    cg.add_parser("status", parents=[common]).set_defaults(handler=_cmd_status, command_name="oauth chatgpt status")

    us = cg.add_parser("usage", parents=[common])
    us.add_argument("--cred", "--cred-id", dest="cred_id", required=True)
    us.add_argument("--force", action="store_true")
    us.set_defaults(handler=_cmd_usage, command_name="oauth chatgpt usage")

    md = cg.add_parser("models", parents=[common])
    md.add_argument("--cred", "--cred-id", dest="cred_id", required=True)
    md.add_argument("--force", action="store_true")
    md.set_defaults(handler=_cmd_models, command_name="oauth chatgpt models")
