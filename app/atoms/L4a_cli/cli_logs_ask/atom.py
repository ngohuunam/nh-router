"""[ATOM] L4a_cli/cli_logs_ask — CLI commands for logs query/tag/export, dashboard metrics, and NL ask
Layer: L4a_cli
CLI: nhctl logs|dashboard|ask | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import math
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_logs_metrics import (
    add_log_tag,
    export_logs,
    get_request_detail,
    query_dashboard_metrics,
    query_request_logs,
    query_turn_logs,
    remove_log_tag,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.assistant_ask_nl import ask_natural_language
from app.atoms.L4a_cli.cli_logs_diagnostics import register_diag_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_NOT_FOUND, EXIT_VALIDATION, CliCommandError, CliResult, open_cli_db, open_cli_ro_db,
)


def _pos_int(val: int, flag: str) -> int:
    if int(val) <= 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"{flag} must be > 0")
    return int(val)


def _parse_since_ts(raw: Any) -> float | None:
    s = "" if raw is None else str(raw).strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            v = (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()
        except ValueError as exc:
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --since timestamp: {raw!r}") from exc
    if not math.isfinite(v) or v < 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --since timestamp: {raw!r}")
    return 0.0 if v == 0 else v


def _filters(ns: argparse.Namespace) -> dict[str, Any]:
    cs = str(ns.cache_status or "").strip().lower()
    if cs not in {"", "hit", "miss"}:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --cache-status: {ns.cache_status!r}")
    return {
        "q": str(ns.q or ""),
        "outcome": str(ns.outcome or ""),
        "leg_id": str(ns.leg_id or ""),
        "cache_status": cs,
        "request_type": str(ns.request_type or ""),
        "client_id": str(ns.client_id or ""),
        "tag": str(ns.tag or ""),
        "error_class": str(getattr(ns, "error_class", "") or ""),
        "warning_code": str(getattr(ns, "warning_code", "") or ""),
        "trace_id": str(getattr(ns, "trace_id", "") or ""),
        "since_ts": _parse_since_ts(getattr(ns, "since", "")),
    }


def _add_filter_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--q", default="")
    p.add_argument("--outcome", default="")
    p.add_argument("--leg-id", "--leg", dest="leg_id", default="")
    p.add_argument("--cache-status", default="")
    p.add_argument("--request-type", "--type", dest="request_type", default="")
    p.add_argument("--client", "--client-id", dest="client_id", default="")
    p.add_argument("--tag", default="")
    p.add_argument("--error-class", default="")
    p.add_argument("--warning-code", default="")
    p.add_argument("--trace-id", default="")
    p.add_argument("--since", default="")


def _cmd_logs_requests(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg = _pos_int(ns.page, "--page")
    lim = _pos_int(ns.limit, "--limit")
    flt = _filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_request_logs(rx, page=pg, page_size=lim, **flt)
    return CliResult(
        data=data,
        next_suggested_commands=["nhctl logs show <request_id> --json"],
        command="logs requests",
    )


def _cmd_logs_turns(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg = _pos_int(ns.page, "--page")
    lim = _pos_int(ns.limit, "--limit")
    flt = _filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_turn_logs(rx, page=pg, page_size=lim, **flt)
    return CliResult(data=data, command="logs turns")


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
                    "action": "removed",
                    "target_id": ns.request_id,
                    "target_type": ns.target_type,
                    "tag": tag,
                    "removed": removed,
                }
            else:
                data = {"action": "added", "tag": add_log_tag(tx, ns.request_id, tag, target_type=ns.target_type)}
    return CliResult(data=data, command="logs tag")


def _cmd_logs_export(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_EXPORT)
    max_rows = _pos_int(ns.max_rows, "--max-rows")
    flt = _filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            raw = export_logs(rx, fmt=ns.format, view=ns.view, max_rows=max_rows, **flt)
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
    win = _pos_int(ns.window, "--window")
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
        dest="logs_cmd",
        parser_class=pcls,
    )
    lr = lg.add_parser("requests", parents=[common])
    lr.add_argument("--limit", type=int, default=50)
    lr.add_argument("--page", type=int, default=1)
    _add_filter_flags(lr)
    lr.set_defaults(handler=_cmd_logs_requests, command_name="logs requests")

    lt = lg.add_parser("turns", parents=[common])
    lt.add_argument("--limit", type=int, default=20)
    lt.add_argument("--page", type=int, default=1)
    _add_filter_flags(lt)
    lt.set_defaults(handler=_cmd_logs_turns, command_name="logs turns")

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
    lex.add_argument("--view", choices=("requests", "turns"), default="requests")
    lex.add_argument("--max-rows", type=int, default=10000)
    lex.add_argument("--out", default=None)
    _add_filter_flags(lex)
    lex.set_defaults(handler=_cmd_logs_export, command_name="logs export")
    register_diag_commands(lg, common)

    db = subparsers.add_parser("dashboard", parents=[common], help="Dashboard metrics").add_subparsers(
        dest="dash_cmd",
        parser_class=pcls,
    )
    dm = db.add_parser("metrics", parents=[common])
    dm.add_argument("--window", type=int, default=86400)
    dm.set_defaults(handler=_cmd_dashboard_metrics, command_name="dashboard metrics")

    ak = subparsers.add_parser("ask", parents=[common], help="Natural language draft assistant")
    ak.add_argument("prompt", nargs="+")
    ak.set_defaults(handler=_cmd_ask, command_name="ask")
