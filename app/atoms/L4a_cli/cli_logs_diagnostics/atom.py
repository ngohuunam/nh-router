"""[ATOM] L4a_cli/cli_logs_diagnostics — Read-only CLI subcommands for request trace bundles, diagnostic events, and system events
Layer: L4a_cli
CLI: nhctl logs trace|diagnostics|system | Tool: none
Tx: none | Inputs: CLI args, RO SQLite DB -> Outputs: CliResult envelopes
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import math
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    get_request_diagnostics_bundle,
    query_diagnostic_events,
    query_system_events,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_NOT_FOUND,
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    open_cli_ro_db,
)

_SEV_CHOICES = ("DEBUG", "INFO", "WARNING", "ERROR")


def _pos_int(val: int, flag: str) -> int:
    if int(val) <= 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"{flag} must be > 0")
    return int(val)


def _opt_since(raw: Any) -> str | float:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    try:
        num: float | None = float(txt)
    except ValueError:
        num = None
    if num is not None:
        if not math.isfinite(num) or num < 0:
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --since timestamp: {raw!r}")
        return num
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        ts = (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp()
    except ValueError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --since timestamp: {raw!r}") from exc
    if not math.isfinite(ts) or ts < 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --since timestamp: {raw!r}")
    return ts


def _validate_sev(raw: str | None) -> str:
    if not raw or not str(raw).strip():
        return ""
    s = str(raw).strip().upper()
    if s not in _SEV_CHOICES:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --min-severity: {raw!r}")
    return s


def _cmd_logs_trace(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    sev = _validate_sev(getattr(ns, "min_severity", ""))
    target = str(ns.target_id or "").strip()
    if not target:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "target_id cannot be empty")
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            bundle = get_request_diagnostics_bundle(rx, target, min_severity=sev)
    if bundle is None:
        raise CliCommandError(EXIT_NOT_FOUND, "LOG_NOT_FOUND", f"No request or diagnostics found for: {target}")
    req = bundle.get("request") or {}
    return CliResult(
        data=bundle,
        command="logs trace",
        next_suggested_commands=["nhctl logs diagnostics --json"],
        text=(
            f"trace target={target} status={req.get('status_code', '-')} "
            f"attempts={len(bundle.get('attempts', []))} diagnostics={len(bundle.get('diagnostics', []))}"
        ),
    )


def _cmd_logs_diagnostics(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = _pos_int(ns.page, "--page"), _pos_int(ns.limit, "--limit")
    sev = _validate_sev(ns.min_severity)
    since = _opt_since(ns.since)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_diagnostic_events(
                rx, request_id=ns.request_id, trace_id=ns.trace_id, event_code=ns.code,
                category=ns.category, min_severity=sev, since_ts=since, page=pg, page_size=lim,
            )
    return CliResult(data=data, command="logs diagnostics", text=f"diagnostics total={data['total']} page={pg}")


def _cmd_logs_system(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = _pos_int(ns.page, "--page"), _pos_int(ns.limit, "--limit")
    sev = _validate_sev(ns.min_severity)
    since = _opt_since(ns.since)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_system_events(
                rx, event_code=ns.event_code, category=ns.category, component=ns.component,
                min_severity=sev, since_ts=since, page=pg, page_size=lim,
            )
    return CliResult(data=data, command="logs system", text=f"system events total={data['total']} page={pg}")


def register_diag_commands(logs_sub: Any, common: argparse.ArgumentParser) -> None:
    lt = logs_sub.add_parser("trace", parents=[common])
    lt.add_argument("target_id", help="request_id or trace_id")
    lt.add_argument("--min-severity", default="", choices=("", *_SEV_CHOICES))
    lt.set_defaults(handler=_cmd_logs_trace, command_name="logs trace")

    ld = logs_sub.add_parser("diagnostics", parents=[common])
    ld.add_argument("--request-id", default="")
    ld.add_argument("--trace-id", default="")
    ld.add_argument("--code", default="")
    ld.add_argument("--category", default="")
    ld.add_argument("--min-severity", default="", choices=("", *_SEV_CHOICES))
    ld.add_argument("--since", default="")
    ld.add_argument("--limit", type=int, default=50)
    ld.add_argument("--page", type=int, default=1)
    ld.set_defaults(handler=_cmd_logs_diagnostics, command_name="logs diagnostics")

    ls = logs_sub.add_parser("system", parents=[common])
    ls.add_argument("--event-code", default="")
    ls.add_argument("--category", default="")
    ls.add_argument("--component", default="")
    ls.add_argument("--min-severity", default="", choices=("", *_SEV_CHOICES))
    ls.add_argument("--since", default="")
    ls.add_argument("--limit", type=int, default=50)
    ls.add_argument("--page", type=int, default=1)
    ls.set_defaults(handler=_cmd_logs_system, command_name="logs system")
