"""[ATOM] L4a_cli/cli_logs_ask — CLI commands for logs query/facets/tag/export, dashboard metrics, and NL ask
Layer: L4a_cli
CLI: nhctl logs|dashboard|ask | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_logs_metrics import (
    add_log_tag, export_logs, get_request_detail, query_dashboard_metrics,
    query_log_facets, query_request_logs, query_turn_logs, query_turn_requests, remove_log_tag,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.assistant_ask_nl import ask_natural_language
from app.atoms.L4a_cli.cli_logs_diagnostics import register_diag_commands
from app.atoms.L4a_cli.cli_logs_filters import (
    add_request_filter_flags, extract_request_filters, extract_sort_and_turn_opts,
    non_neg_int, pos_int, validate_severity,
)
from app.atoms.L4a_cli.cli_logs_sessions import extract_session_opts, register_session_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_NOT_FOUND, EXIT_VALIDATION, CliCommandError, CliResult, open_cli_db, open_cli_ro_db,
)


def _cmd_logs_requests(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = pos_int(ns.page, "--page"), pos_int(ns.limit, "--limit")
    flt = extract_request_filters(ns)
    opts = extract_sort_and_turn_opts(ns, turn_view=False)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_request_logs(rx, page=pg, page_size=lim, **opts, **flt)
    return CliResult(
        data=data,
        next_suggested_commands=["nhctl logs show <request_id> --json"],
        command="logs requests",
    )


def _cmd_logs_turns(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = pos_int(ns.page, "--page"), pos_int(ns.limit, "--limit")
    flt = extract_request_filters(ns)
    opts = extract_sort_and_turn_opts(ns, turn_view=True)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_turn_logs(rx, page=pg, page_size=lim, **opts, **flt)
    return CliResult(data=data, command="logs turns")


def _cmd_logs_facets(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    top_n = pos_int(ns.top_n, "--top-n")
    flt = extract_request_filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_log_facets(rx, top_n=top_n, **flt)
    return CliResult(data=data, text=f"facets total={data['total']}", command="logs facets")


def _cmd_logs_turn_requests(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    off = non_neg_int(ns.offset, "--offset")
    lim = pos_int(ns.limit, "--limit")
    flt = extract_request_filters(ns)
    extra = {k: v for k, v in flt.items() if k not in ("session_id", "turn_id")}
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_turn_requests(rx, ns.session_id, ns.turn_id, offset=off, limit=lim, **extra)
    cnt = data["turn_totals"]["cnt"]
    return CliResult(data=data, text=f"turn {ns.session_id}/{ns.turn_id} requests={cnt}", command="logs turn-requests")


def _cmd_logs_show(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            detail = get_request_detail(rx, ns.request_id)
    if detail is None:
        raise CliCommandError(EXIT_NOT_FOUND, "LOG_NOT_FOUND", f"Request log not found: {ns.request_id}")
    return CliResult(
        data=detail,
        next_suggested_commands=[f"nhctl logs tag {ns.request_id} --tag <label> --json"],
        command="logs show",
    )


def _cmd_logs_tag(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_TAG)
    tag = str(ns.tag or "").strip()
    if not tag:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "--tag cannot be empty")
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            if ns.target_type == "request" and get_request_detail(tx, ns.request_id) is None:
                raise CliCommandError(EXIT_NOT_FOUND, "LOG_NOT_FOUND", f"Request log not found: {ns.request_id}")
            if ns.remove:
                removed = remove_log_tag(tx, ns.request_id, tag, target_type=ns.target_type)
                data: dict[str, Any] = {
                    "action": "removed", "target_id": ns.request_id, "target_type": ns.target_type,
                    "tag": tag, "removed": removed,
                }
            else:
                data = {"action": "added", "tag": add_log_tag(tx, ns.request_id, tag, target_type=ns.target_type)}
    return CliResult(data=data, command="logs tag")


def _cmd_logs_export(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_EXPORT)
    max_rows = pos_int(ns.max_rows, "--max-rows")
    flt = extract_request_filters(ns)
    if ns.view in ("requests", "turns"):
        opts = extract_sort_and_turn_opts(ns, turn_view=(ns.view == "turns"))
        opts.pop("include_summary", None)
        exp_kwargs: dict[str, Any] = {**flt, **opts}
    elif ns.view == "sessions":
        opts = extract_session_opts(ns)
        opts.pop("include_summary", None)
        exp_kwargs = {**flt, **opts}
    else:
        exp_kwargs = {
            **flt,
            "severity": validate_severity(getattr(ns, "severity", ""), "--severity"),
            "min_severity": validate_severity(getattr(ns, "min_severity", ""), "--min-severity"),
            "category": str(getattr(ns, "category", "") or ""),
            "event_code": str(getattr(ns, "event_code", "") or ""),
            "source": str(getattr(ns, "source", "") or ""),
            "component": str(getattr(ns, "component", "") or ""),
            "request_id": str(getattr(ns, "request_id", "") or ""),
        }
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            raw = export_logs(rx, fmt=ns.format, view=ns.view, max_rows=max_rows, **exp_kwargs)
    nbytes = len(raw.encode("utf-8"))
    if ns.out:
        Path(ns.out).write_text(raw, encoding="utf-8")
        return CliResult(
            data={"format": ns.format, "view": ns.view, "out": str(ns.out), "bytes": nbytes},
            text=f"Exported {ns.view} ({ns.format}, {nbytes} bytes) to {ns.out}",
            command="logs export",
        )
    return CliResult(
        data={"format": ns.format, "view": ns.view, "bytes": nbytes, "content": raw},
        text=raw if raw else "\n",
        command="logs export",
    )


def _cmd_dashboard_metrics(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.DASHBOARD_READ)
    win = pos_int(ns.window, "--window")
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_dashboard_metrics(rx, window_seconds=win)
    return CliResult(data=data, command="dashboard metrics")


def _cmd_ask(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.ASSISTANT_ASK)
    prompt = " ".join(ns.prompt)
    eff_actor = ctx.actor_id if ctx.principal in ("external_agent", "internal_assistant") else "assistant:cmdk"
    with closing(open_cli_db()) as conn:
        res = ask_natural_language(conn, prompt, actor_id=eff_actor, ctx=ctx)
    nxt = (
        [f"nhctl draft validate {res.draft_id} --json", f"nhctl draft diff {res.draft_id} --json"]
        if res.draft_id
        else []
    )
    return CliResult(data=res.to_dict(), next_suggested_commands=nxt, text=res.message, command="ask")


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    lg = subparsers.add_parser("logs", parents=[common], help="Query and export logs").add_subparsers(
        dest="logs_cmd", parser_class=pcls,
    )
    lr = lg.add_parser("requests", parents=[common])
    lr.add_argument("--limit", type=int, default=50)
    lr.add_argument("--page", type=int, default=1)
    add_request_filter_flags(lr, include_sort=True)
    lr.set_defaults(handler=_cmd_logs_requests, command_name="logs requests")

    lt = lg.add_parser("turns", parents=[common])
    lt.add_argument("--limit", type=int, default=20)
    lt.add_argument("--page", type=int, default=1)
    add_request_filter_flags(lt, include_sort=True, include_turn_opts=True)
    lt.set_defaults(handler=_cmd_logs_turns, command_name="logs turns")

    lf = lg.add_parser("facets", parents=[common])
    lf.add_argument("--top-n", type=int, default=50)
    add_request_filter_flags(lf)
    lf.set_defaults(handler=_cmd_logs_facets, command_name="logs facets")

    ltr = lg.add_parser("turn-requests", parents=[common])
    ltr.add_argument("session_id")
    ltr.add_argument("turn_id")
    ltr.add_argument("--offset", type=int, default=0)
    ltr.add_argument("--limit", type=int, default=10)
    add_request_filter_flags(ltr)
    ltr.set_defaults(handler=_cmd_logs_turn_requests, command_name="logs turn-requests")

    ls = lg.add_parser("show", parents=[common])
    ls.add_argument("request_id")
    ls.set_defaults(handler=_cmd_logs_show, command_name="logs show")

    ltag = lg.add_parser("tag", parents=[common])
    ltag.add_argument("request_id")
    ltag.add_argument("--tag", required=True)
    ltag.add_argument("--remove", action="store_true")
    ltag.add_argument("--target-type", choices=("request", "turn"), default="request")
    ltag.set_defaults(handler=_cmd_logs_tag, command_name="logs tag")

    lex = lg.add_parser("export", parents=[common])
    lex.add_argument("--format", choices=("jsonl", "csv", "json"), default="jsonl")
    lex.add_argument("--view", choices=("requests", "turns", "sessions", "diagnostics", "system"), default="requests")
    lex.add_argument("--max-rows", type=int, default=10000)
    lex.add_argument("--out", default=None)
    lex.add_argument("--severity", default="")
    lex.add_argument("--min-severity", default="")
    lex.add_argument("--category", default="")
    lex.add_argument("--event-code", "--code", dest="event_code", default="")
    lex.add_argument("--source", default="")
    lex.add_argument("--component", default="")
    lex.add_argument("--request-id", default="")
    lex.add_argument("--session-scope", choices=("requests", "sessions"), default="requests")
    lex.add_argument("--min-session-requests", type=int, default=None)
    lex.add_argument("--min-session-cost-vnd", default=None)
    add_request_filter_flags(lex, include_sort=True, include_turn_opts=True)
    lex.set_defaults(handler=_cmd_logs_export, command_name="logs export")
    register_session_commands(lg, common)
    register_diag_commands(lg, common)

    db = subparsers.add_parser("dashboard", parents=[common], help="Dashboard metrics").add_subparsers(
        dest="dash_cmd", parser_class=pcls,
    )
    dm = db.add_parser("metrics", parents=[common])
    dm.add_argument("--window", type=int, default=86400)
    dm.set_defaults(handler=_cmd_dashboard_metrics, command_name="dashboard metrics")

    ak = subparsers.add_parser("ask", parents=[common], help="Natural language draft assistant")
    ak.add_argument("prompt", nargs="+")
    ak.set_defaults(handler=_cmd_ask, command_name="ask")
