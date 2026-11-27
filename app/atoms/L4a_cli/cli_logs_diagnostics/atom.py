"""[ATOM] L4a_cli/cli_logs_diagnostics — Read-only CLI subcommands for request trace bundles, diagnostic events, and system events
Layer: L4a_cli
CLI: nhctl logs trace|diagnostics|system | Tool: none
Tx: none | Inputs: CLI args, RO SQLite DB -> Outputs: CliResult envelopes
"""
from __future__ import annotations

import argparse
from contextlib import closing
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    get_request_diagnostics_bundle,
    query_diagnostic_events,
    query_system_events,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4a_cli.cli_logs_filters import (
    add_diagnostic_filter_flags,
    add_system_filter_flags,
    extract_diagnostic_filters,
    extract_system_filters,
    non_neg_int,
    pos_int,
    validate_severity,
)
from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_NOT_FOUND,
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    open_cli_ro_db,
)

_COMPACT_DIAG_KEYS = (
    "id", "ts_utc", "severity", "category", "event_code", "source", "attempt_no", "field", "message_redacted",
)
_COMPACT_ATT_KEYS = (
    "attempt_no", "attempt_uid", "leg_id", "provider_id", "attempt_kind",
    "status_code", "error_class", "error_code", "recovered",
)


def _compact_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    req = bundle.get("request")
    compact_req = (
        {
            k: req.get(k)
            for k in (
                "request_id", "trace_id", "session_id", "turn_id", "client_id", "provider_id",
                "leg_id", "model_id", "outcome_category", "status_code", "final_error_class",
                "latency_ms", "cost_vnd", "warning_count", "drift_count",
            )
        }
        if isinstance(req, dict)
        else None
    )
    return {
        "request": compact_req,
        "request_id": bundle.get("request_id", ""),
        "trace_id": bundle.get("trace_id", ""),
        "attempts": [{k: a.get(k) for k in _COMPACT_ATT_KEYS if k in a} for a in bundle.get("attempts", [])],
        "diagnostics": [{k: d.get(k) for k in _COMPACT_DIAG_KEYS if k in d} for d in bundle.get("diagnostics", [])],
        "summary": bundle.get("summary", {}),
    }


def _cmd_logs_trace(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    sev = validate_severity(getattr(ns, "min_severity", ""), "--min-severity")
    lim = pos_int(getattr(ns, "limit", 200), "--limit")
    target = str(ns.target_id or "").strip()
    if not target:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "target_id cannot be empty")
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            bundle = get_request_diagnostics_bundle(rx, target, min_severity=sev, limit=lim)
    if bundle is None:
        raise CliCommandError(EXIT_NOT_FOUND, "LOG_NOT_FOUND", f"No request or diagnostics found for: {target}")
    data = _compact_bundle(bundle) if (getattr(ns, "compact", False) and not getattr(ns, "full", False)) else bundle
    req = bundle.get("request") or {}
    return CliResult(
        data=data,
        command="logs trace",
        next_suggested_commands=["nhctl logs diagnostics --json"],
        text=(
            f"trace target={target} status={req.get('status_code', '-')} "
            f"attempts={len(bundle.get('attempts', []))} diagnostics={len(bundle.get('diagnostics', []))}"
        ),
    )


def _cmd_logs_diagnostics(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = pos_int(ns.page, "--page"), pos_int(ns.limit, "--limit")
    off = non_neg_int(ns.offset, "--offset") if ns.offset is not None else None
    flt = extract_diagnostic_filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_diagnostic_events(rx, page=pg, page_size=lim, limit=lim, offset=off, **flt)
    return CliResult(data=data, command="logs diagnostics", text=f"diagnostics total={data['total']} page={pg}")


def _cmd_logs_system(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.LOGS_READ)
    pg, lim = pos_int(ns.page, "--page"), pos_int(ns.limit, "--limit")
    off = non_neg_int(ns.offset, "--offset") if ns.offset is not None else None
    flt = extract_system_filters(ns)
    with closing(open_cli_ro_db()) as conn:
        with read_transaction(conn) as rx:
            data = query_system_events(rx, page=pg, page_size=lim, limit=lim, offset=off, **flt)
    return CliResult(data=data, command="logs system", text=f"system events total={data['total']} page={pg}")


def register_diag_commands(logs_sub: Any, common: argparse.ArgumentParser) -> None:
    lt = logs_sub.add_parser("trace", parents=[common])
    lt.add_argument("target_id", help="request_id or trace_id")
    lt.add_argument("--min-severity", default="")
    lt.add_argument("--limit", type=int, default=200)
    lt.add_argument("--compact", action="store_true")
    lt.add_argument("--full", action="store_true")
    lt.set_defaults(handler=_cmd_logs_trace, command_name="logs trace")

    ld = logs_sub.add_parser("diagnostics", parents=[common])
    add_diagnostic_filter_flags(ld)
    ld.set_defaults(handler=_cmd_logs_diagnostics, command_name="logs diagnostics")

    ls = logs_sub.add_parser("system", parents=[common])
    add_system_filter_flags(ls)
    ls.set_defaults(handler=_cmd_logs_system, command_name="logs system")
