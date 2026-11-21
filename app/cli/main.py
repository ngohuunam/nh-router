"""CLI Facade `nhctl` — Parser gốc, JSON Envelope, Exit Codes & Dual-Mode Notify (<= 100 dòng)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from app.cli.cli_atoms import (
    cli_clients,
    cli_dashboard_and_ask,
    cli_draft_leg_and_assign_ops,
    cli_draft_template_ops,
    cli_draft_verify_and_commit,
    cli_legs_and_keys,
    cli_logs_and_turns,
    cli_providers_and_wallets,
    cli_state_and_schema,
)
from app.cli.cli_atoms.cli_state_and_schema import (
    build_cli_runtime,
    emit_json_error,
    emit_json_ok,
    map_exception_to_exit_code,
)
from app.core.auth_atoms.invocation_context import InvocationContext, PrincipalType


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nhctl", description="NH Router Agent-First CLI")
    parser.add_argument("--db", dest="db_path", default=None, help="Đường dẫn SQLite DB")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Xuất JSON envelope chuẩn")
    parser.add_argument("--principal", default=os.environ.get("NH_CLI_DEFAULT_PRINCIPAL", "ui_admin"))
    parser.add_argument("--actor", default="cli:local")

    sub = parser.add_subparsers(dest="group")
    cli_state_and_schema.register_commands(sub)
    cli_draft_template_ops.register_commands(sub)
    cli_draft_leg_and_assign_ops.register_commands(sub)
    cli_draft_verify_and_commit.register_commands(sub)
    cli_providers_and_wallets.register_commands(sub)
    cli_legs_and_keys.register_commands(sub)
    cli_clients.register_commands(sub)
    cli_logs_and_turns.register_commands(sub)
    cli_dashboard_and_ask.register_commands(sub)
    return parser


def run_cli(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    as_json = ("--json" in raw_argv) or (os.environ.get("NH_OUTPUT", "").lower() == "json")
    clean_argv = [a for a in raw_argv if a != "--json"]
    parser = _build_parser()
    try:
        ns = parser.parse_args(clean_argv)
    except SystemExit as exc:
        code = 0 if exc.code in (0, None) else 2
        if code != 0 and as_json:
            emit_json_error("cli.parse", 2, "Sai cú pháp tham số CLI")
        return code

    if not getattr(ns, "handler", None):
        if as_json:
            emit_json_error("cli.help", 2, "Thiếu lệnh con; chạy `nhctl --help` hoặc `nhctl schema --json`")
            return 2
        parser.print_help()
        return 0

    principal: PrincipalType = ns.principal  # type: ignore[assignment]
    ctx = InvocationContext(principal=principal, actor_id=ns.actor, csrf_verified=(principal == "ui_admin"))
    storage, snapshot_store = build_cli_runtime(Path(ns.db_path) if ns.db_path else None)
    try:
        result = ns.handler(ns, storage, snapshot_store, ctx)
        emit_json_ok(ns, storage, ctx, result, as_json=as_json or ns.as_json)
        return 0
    except Exception as exc:
        exit_code, payload = map_exception_to_exit_code(exc)
        emit_json_error(getattr(ns, "cmd_name", "cli"), exit_code, str(exc), details=payload, as_json=as_json or ns.as_json, actor=ctx.actor_id)
        return exit_code
    finally:
        storage.close()
