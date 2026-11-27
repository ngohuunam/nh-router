"""[ATOM] L4a_cli/cli_logs_filters — Shared argparse flag builders and filter parsers for CLI log commands
Layer: L4a_cli
CLI: nhctl logs requests|turns|facets|turn-requests|export|diagnostics|system | Tool: none
Tx: none | Inputs: ArgumentParser, Namespace -> Outputs: validated filter dicts or CliCommandError
"""
from __future__ import annotations

import argparse
from typing import Any

from app.atoms.L0_foundation.log_correlation import parse_time_bound
from app.atoms.L1_persistence.logs_filter_spec import (
    build_order_by,
    build_request_where,
    build_turn_having,
)
from app.atoms.L4a_cli.cli_runtime_core import EXIT_VALIDATION, CliCommandError

SEV_CHOICES: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR")
_REQ_STR_KEYS: tuple[str, ...] = (
    "q", "outcome", "leg_id", "request_type", "client_id", "tag", "error_class", "warning_code",
    "trace_id", "provider_id", "model_id", "template_id", "session_id", "turn_id", "key_fingerprint",
    "src_proto", "dst_proto", "config_version", "status_code", "exclude_outcome", "exclude_client_id",
    "exclude_leg_id", "exclude_error_class", "exclude_status_code", "exclude_tag", "attempt_kind",
    "gate_reason", "script_action", "error_code",
)
_REQ_OPT_KEYS: tuple[str, ...] = (
    "has_failover", "has_drift", "has_warnings", "has_turn_limit", "has_rc11_recovery",
    "protocol_bridged", "exclude_disconnected", "min_latency_ms", "max_latency_ms",
    "min_cost_vnd", "max_cost_vnd", "min_tokens", "max_tokens",
)


def pos_int(val: int, flag: str) -> int:
    if int(val) <= 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"{flag} must be > 0")
    return int(val)


def non_neg_int(val: int, flag: str) -> int:
    if int(val) < 0:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"{flag} must be >= 0")
    return int(val)


def parse_time_flag(raw: Any, flag: str) -> float | None:
    txt = "" if raw is None else str(raw).strip()
    if not txt:
        return None
    try:
        val = parse_time_bound(txt, allow_negative=False)
    except (TypeError, ValueError) as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid {flag} timestamp: {raw!r}") from exc
    return 0.0 if val == 0 else val


def validate_severity(raw: str | None, flag: str = "--min-severity") -> str:
    if not raw or not str(raw).strip():
        return ""
    sev = str(raw).strip().upper()
    if sev not in SEV_CHOICES:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid {flag}: {raw!r}")
    return sev


def add_request_filter_flags(
    p: argparse.ArgumentParser,
    *,
    include_sort: bool = False,
    include_turn_opts: bool = False,
) -> None:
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
    p.add_argument("--until", default="")
    p.add_argument("--provider-id", "--provider", dest="provider_id", default="")
    p.add_argument("--model-id", "--model", dest="model_id", default="")
    p.add_argument("--template-id", "--template", dest="template_id", default="")
    p.add_argument("--session-id", default="")
    p.add_argument("--turn-id", default="")
    p.add_argument("--key-fingerprint", default="")
    p.add_argument("--src-proto", default="")
    p.add_argument("--dst-proto", "--protocol", dest="dst_proto", default="")
    p.add_argument("--config-version", default="")
    p.add_argument("--status-code", default="")
    p.add_argument("--exclude-outcome", default="")
    p.add_argument("--exclude-client-id", default="")
    p.add_argument("--exclude-leg-id", default="")
    p.add_argument("--exclude-error-class", default="")
    p.add_argument("--exclude-status-code", default="")
    p.add_argument("--exclude-tag", default="")
    for bflag in (
        "--has-failover", "--has-drift", "--has-warnings", "--has-turn-limit",
        "--has-rc11-recovery", "--protocol-bridged", "--exclude-disconnected",
    ):
        p.add_argument(bflag, nargs="?", const="true", default=None)
    p.add_argument("--attempt-kind", default="")
    p.add_argument("--gate-reason", default="")
    p.add_argument("--script-action", default="")
    p.add_argument("--error-code", default="")
    p.add_argument("--min-latency-ms", default=None)
    p.add_argument("--max-latency-ms", default=None)
    p.add_argument("--min-cost-vnd", default=None)
    p.add_argument("--max-cost-vnd", default=None)
    p.add_argument("--min-tokens", default=None)
    p.add_argument("--max-tokens", default=None)
    if include_sort:
        p.add_argument("--sort-by", default="timestamp")
        p.add_argument("--sort-dir", default="desc")
        p.add_argument("--no-summary", action="store_true")
    if include_turn_opts:
        p.add_argument("--turn-scope", choices=("requests", "turns"), default="requests")
        p.add_argument("--min-turn-requests", type=int, default=None)
        p.add_argument("--min-turn-cost-vnd", default=None)


def extract_request_filters(ns: argparse.Namespace) -> dict[str, Any]:
    cs = str(getattr(ns, "cache_status", "") or "").strip().lower()
    if cs not in ("", "hit", "miss"):
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --cache-status: {ns.cache_status!r}")
    out: dict[str, Any] = {
        "cache_status": cs,
        "since_ts": parse_time_flag(getattr(ns, "since", ""), "--since"),
        "until_ts": parse_time_flag(getattr(ns, "until", ""), "--until"),
    }
    for key in _REQ_STR_KEYS:
        out[key] = str(getattr(ns, key, "") or "")
    for key in _REQ_OPT_KEYS:
        out[key] = getattr(ns, key, None)
    try:
        build_request_where(**out)
    except (TypeError, ValueError) as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    return out


def extract_sort_and_turn_opts(ns: argparse.Namespace, *, turn_view: bool = False) -> dict[str, Any]:
    sort_by = str(getattr(ns, "sort_by", "timestamp") or "timestamp")
    sort_dir = str(getattr(ns, "sort_dir", "desc") or "desc")
    try:
        build_order_by(sort_by, sort_dir, turn_view=turn_view)
    except ValueError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    opts: dict[str, Any] = {
        "sort_by": sort_by,
        "sort_dir": sort_dir,
        "include_summary": not bool(getattr(ns, "no_summary", False)),
    }
    if turn_view:
        min_req = getattr(ns, "min_turn_requests", None)
        if min_req is not None:
            min_req = pos_int(min_req, "--min-turn-requests")
        min_cost = getattr(ns, "min_turn_cost_vnd", None)
        try:
            build_turn_having(min_req, min_cost)
        except (TypeError, ValueError) as exc:
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
        opts["turn_scope"] = str(getattr(ns, "turn_scope", "requests") or "requests")
        opts["min_turn_requests"] = min_req
        opts["min_turn_cost_vnd"] = None if min_cost in (None, "") else float(min_cost)
    return opts


def add_diagnostic_filter_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--q", default="")
    p.add_argument("--severity", default="")
    p.add_argument("--min-severity", default="")
    p.add_argument("--category", default="")
    p.add_argument("--event-code", "--code", dest="event_code", default="")
    p.add_argument("--source", default="")
    p.add_argument("--request-id", default="")
    p.add_argument("--trace-id", default="")
    p.add_argument("--leg-id", "--leg", dest="leg_id", default="")
    p.add_argument("--provider-id", "--provider", dest="provider_id", default="")
    p.add_argument("--client-id", "--client", dest="client_id", default="")
    p.add_argument("--session-id", default="")
    p.add_argument("--turn-id", default="")
    p.add_argument("--since", default="")
    p.add_argument("--until", default="")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--offset", type=int, default=None)


def add_system_filter_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--q", default="")
    p.add_argument("--severity", default="")
    p.add_argument("--min-severity", default="")
    p.add_argument("--category", default="")
    p.add_argument("--event-code", "--code", dest="event_code", default="")
    p.add_argument("--component", default="")
    p.add_argument("--since", default="")
    p.add_argument("--until", default="")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--page", type=int, default=1)
    p.add_argument("--offset", type=int, default=None)


def extract_diagnostic_filters(ns: argparse.Namespace) -> dict[str, Any]:
    return {
        "q": str(getattr(ns, "q", "") or ""),
        "severity": validate_severity(getattr(ns, "severity", ""), "--severity"),
        "min_severity": validate_severity(getattr(ns, "min_severity", ""), "--min-severity"),
        "category": str(getattr(ns, "category", "") or ""),
        "event_code": str(getattr(ns, "event_code", "") or ""),
        "source": str(getattr(ns, "source", "") or ""),
        "request_id": str(getattr(ns, "request_id", "") or ""),
        "trace_id": str(getattr(ns, "trace_id", "") or ""),
        "leg_id": str(getattr(ns, "leg_id", "") or ""),
        "provider_id": str(getattr(ns, "provider_id", "") or ""),
        "client_id": str(getattr(ns, "client_id", "") or ""),
        "session_id": str(getattr(ns, "session_id", "") or ""),
        "turn_id": str(getattr(ns, "turn_id", "") or ""),
        "since_ts": parse_time_flag(getattr(ns, "since", ""), "--since"),
        "until_ts": parse_time_flag(getattr(ns, "until", ""), "--until"),
    }


def extract_system_filters(ns: argparse.Namespace) -> dict[str, Any]:
    return {
        "q": str(getattr(ns, "q", "") or ""),
        "severity": validate_severity(getattr(ns, "severity", ""), "--severity"),
        "min_severity": validate_severity(getattr(ns, "min_severity", ""), "--min-severity"),
        "category": str(getattr(ns, "category", "") or ""),
        "event_code": str(getattr(ns, "event_code", "") or ""),
        "component": str(getattr(ns, "component", "") or ""),
        "since_ts": parse_time_flag(getattr(ns, "since", ""), "--since"),
        "until_ts": parse_time_flag(getattr(ns, "until", ""), "--until"),
    }
