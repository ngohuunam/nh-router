"""[ATOM] L4a_cli/cli_logs_sessions — CLI commands for session-level logs and session turn drill-down
Layer: L4a_cli
CLI: nhctl logs sessions|session-turns | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
from contextlib import closing
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_logs_sessions import (
    build_session_having,
    build_session_order_by,
    query_session_logs,
    query_session_turns,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4a_cli.cli_logs_filters import (
    add_request_filter_flags,
    extract_request_filters,
    non_neg_int,
    pos_int,
)
from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION, CliCommandError, CliResult, open_cli_ro_db


def extract_session_opts(ns: argparse.Namespace) -> dict[str, Any]:
    sort_by = str(getattr(ns, "sort_by", "timestamp") or "timestamp")
    sort_dir = str(getattr(ns, "sort_dir", "desc") or "desc")
    scope = str(getattr(ns, "session_scope", "requests") or "requests")
    if scope not in ("requests", "sessions"):
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --session-scope: {scope!r}")
    min_req = getattr(ns, "min_session_requests", None)
    if min_req is not None:
        min_req = pos_int(min_req, "--min-session-requests")
    min_cost = getattr(ns, "min_session_cost_vnd", None)
    try:
        build_session_order_by(sort_by, sort_dir)
        build_session_having(min_req, min_cost)
    except (TypeError, ValueError) as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    return {
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "include_summary": not bool(getattr(ns, "no_summary", False)),
        "session_scope": scope,
        "min_session_requests": min_req,
        "min_session_cost_vnd": None if min_cost in (None, "") else float(min_cost),
    }


def _cmd_logs_sessions(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = pos_int(ns.page, "--page"), pos_int(ns.limit, "--limit")
    flt = extract_request_filters(ns)
    opts = extract_session_opts(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_session_logs(rx, page=pg, page_size=lim, **opts, **flt)
    return CliResult(
        data=data,
        next_suggested_commands=["nhctl logs session-turns <session_id> --json"],
        command="logs sessions",
    )


def _cmd_logs_session_turns(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    off, lim = non_neg_int(ns.offset, "--offset"), pos_int(ns.limit, "--limit")
    flt = extract_request_filters(ns)
    extra = {k: v for k, v in flt.items() if k != "session_id"}
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_session_turns(rx, ns.session_id, offset=off, limit=lim, **extra)
    tc = data["session_totals"]["turn_count"]
    return CliResult(
        data=data,
        text=f"session {ns.session_id} turns={tc}",
        command="logs session-turns",
    )


def register_session_commands(logs_subparsers: Any, common: argparse.ArgumentParser) -> None:
    lsess = logs_subparsers.add_parser("sessions", parents=[common])
    lsess.add_argument("--limit", type=int, default=20)
    lsess.add_argument("--page", type=int, default=1)
    add_request_filter_flags(lsess, include_sort=True)
    lsess.add_argument("--session-scope", choices=("requests", "sessions"), default="requests")
    lsess.add_argument("--min-session-requests", type=int, default=None)
    lsess.add_argument("--min-session-cost-vnd", default=None)
    lsess.set_defaults(handler=_cmd_logs_sessions, command_name="logs sessions")

    lst = logs_subparsers.add_parser("session-turns", parents=[common])
    lst.add_argument("session_id")
    lst.add_argument("--offset", type=int, default=0)
    lst.add_argument("--limit", type=int, default=20)
    add_request_filter_flags(lst)
    lst.set_defaults(handler=_cmd_logs_session_turns, command_name="logs session-turns")
