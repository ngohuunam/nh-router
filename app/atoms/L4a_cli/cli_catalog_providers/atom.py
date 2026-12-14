"""[ATOM] L4a_cli/cli_catalog_providers — CLI handlers and helpers for catalog list and provider CRUD/probe
Layer: L4a_cli
CLI: nhctl catalog|provider | Tool: list_catalog
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import json
import time
from contextlib import closing
from typing import Any

import httpx
from protocol_bridge import ProtocolBridgeError

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogValidationError, create_provider, delete_provider, get_credential_secret_for_runtime,
    get_leg, get_provider, parse_catalog_bool, record_wallet_snapshot, update_provider,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.draft_ops_engine import list_catalog
from app.atoms.L2_domain.stream_migration import provider_stream_notice
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator
from app.atoms.L3_protocol_bridge.local_llm_detector import detect_local_llms_sync, provision_detected_local_llms
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import probe_target_sync, validate_probe_timeout
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundCredentialError, build_probe_request, extract_balance_vnd, extract_probe_models, resolve_balance_probe_target,
)
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_NETWORK, EXIT_VALIDATION, CliCommandError, CliResult, notify_daemon_reload, open_cli_db,
)

_URL_SYNTAX_CODES = frozenset({"blocked_scheme", "missing_host"})
_JSON_DST = {
    "turn_limit_error_patterns_json": "turn_limit_error_patterns",
    "extra_headers_json": "extra_headers",
    "extra_json": "extra",
}
_PROV_SCALARS = (
    "name", "prefix", "base_url", "protocol", "auth_mode", "billing_mode", "status",
    "balance_api_path", "poll_interval_sec", "topup_url", "manage_url", "plan_name",
    "quota_unit", "quota_limit", "reset_day", "max_requests_per_turn", "allow_requests_per_turn",
    "turn_limit_scope", "ua_mode", "user_agent",
)
_PROV_JSONS = ("protocol_capabilities_json", "extra_json", "turn_limit_error_patterns_json", "extra_headers_json")


def _parse_bool(raw: Any) -> bool:
    try:
        return parse_catalog_bool(raw, "enabled")
    except CatalogValidationError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc


def _parse_json(raw: Any, name: str) -> Any:
    if raw is None or not isinstance(raw, str):
        return raw
    if not raw.strip():
        return [] if name in ("time_windows_json", "turn_limit_error_patterns_json") else {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid JSON for {name}: {exc}") from exc


def _collect(ns: argparse.Namespace, scalars: tuple[str, ...], jsons: tuple[str, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {k: getattr(ns, k) for k in scalars if getattr(ns, k, None) is not None}
    for k in jsons:
        if (v := getattr(ns, k, None)) is not None:
            out[_JSON_DST.get(k, k)] = _parse_json(v, k)
    if (recovery := getattr(ns, "buffered_stream_recovery", None)) is not None:
        extra = out.setdefault("extra", {})
        if not isinstance(extra, dict):
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "extra must be an object")
        extra["buffered_stream_recovery"] = recovery
    return out


def _http_get_json(url: str, hdrs: dict[str, str], timeout_s: float, secret: str) -> tuple[Any, float]:
    secrets = (secret,) if secret else ()
    try:
        return probe_target_sync(url, hdrs, timeout_s, secret)
    except httpx.HTTPStatusError as exc:
        raise CliCommandError(EXIT_NETWORK, "UPSTREAM_HTTP_ERROR", str(exc), known_secrets=secrets) from exc
    except httpx.HTTPError as exc:
        raise CliCommandError(
            EXIT_NETWORK,
            "UPSTREAM_NETWORK_ERROR",
            redact_secrets(str(exc), known_secrets=secrets),
            known_secrets=secrets,
        ) from exc
    except SsrfBlockedError:
        raise
    except ValueError as exc:
        raise CliCommandError(
            EXIT_VALIDATION,
            "VALIDATION_ERROR",
            redact_secrets(str(exc), known_secrets=secrets),
            known_secrets=secrets,
        ) from exc


def _cmd_catalog_list(_ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = list_catalog(conn, ctx=ctx)
    return CliResult(data=data, next_suggested_commands=["nhctl state show --json"], command="catalog list")


def _cmd_catalog_detect_local(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    add = bool(ns.add)
    require_permission(ctx, Permission.CATALOG_MUTATE if add else Permission.CATALOG_READ)
    detected = detect_local_llms_sync(float(ns.timeout or 1.5))
    out: dict[str, Any] = {"ok": True, "detected": detected, "count": len(detected)}
    if add and detected:
        with closing(open_cli_db()) as conn:
            with transaction(conn) as tx:
                out.update(provision_detected_local_llms(tx, detected, enable_antigravity=bool(ns.antigravity)))
        out.update(notify_daemon_reload())
    return CliResult(data=out, command="catalog detect-local")


def _cmd_provider_list(_ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        providers = list_catalog(conn, ctx=ctx)["providers"]
    return CliResult(
        data={"providers": providers},
        next_suggested_commands=["nhctl leg list --json"],
        command="provider list",
    )


def _cmd_provider_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    data = _collect(ns, ("id", *_PROV_SCALARS), _PROV_JSONS)
    try:
        with closing(open_cli_db()) as conn:
            with transaction(conn) as tx:
                prov = create_provider(tx, data, caps_validator=make_catalog_caps_validator())
    except CatalogValidationError as exc:
        cause = exc.__cause__
        if isinstance(cause, SsrfBlockedError) and cause.code not in _URL_SYNTAX_CODES:
            raise
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    return CliResult(
        data={"provider": provider_stream_notice(prov), **notify_daemon_reload()},
        next_suggested_commands=[f"nhctl leg add --provider {prov['id']} --model <model> --json"],
        command="provider add",
    )


def _cmd_provider_update(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    patch = _collect(ns, _PROV_SCALARS, _PROV_JSONS)
    if not patch:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "At least one update flag is required")
    try:
        with closing(open_cli_db()) as conn:
            with transaction(conn) as tx:
                prov = update_provider(tx, ns.provider_id, patch, caps_validator=make_catalog_caps_validator())
    except CatalogValidationError as exc:
        cause = exc.__cause__
        if isinstance(cause, SsrfBlockedError) and cause.code not in _URL_SYNTAX_CODES:
            raise
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    return CliResult(data={"provider": provider_stream_notice(prov), **notify_daemon_reload()}, command="provider update")


def _cmd_provider_delete(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            delete_provider(tx, ns.provider_id)
    return CliResult(
        data={"deleted": True, "provider_id": ns.provider_id, **notify_daemon_reload()},
        command="provider delete",
    )


def _cmd_provider_probe(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    try:
        timeout_s = validate_probe_timeout(ns.timeout)
    except ValueError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            prov, secret, cred_type = get_provider(rx, ns.provider_id), "", "api_key"
            if ns.cred_id:
                cr, secret = get_credential_secret_for_runtime(rx, ns.cred_id)
                if get_leg(rx, cr["leg_id"], include_credentials=False)["provider_id"] != ns.provider_id:
                    raise CliCommandError(
                        EXIT_VALIDATION,
                        "VALIDATION_ERROR",
                        f"Credential {ns.cred_id} does not belong to {ns.provider_id}",
                    )
                cred_type = str(cr.get("cred_type") or "api_key")
            else:
                row = rx.execute(
                    "SELECT c.id FROM leg_credentials c JOIN legs l ON l.id = c.leg_id WHERE l.provider_id = ? "
                    "ORDER BY CASE WHEN c.cred_type = 'api_key' AND c.status = 'active' THEN 0 "
                    "WHEN c.status = 'active' THEN 1 "
                    "WHEN c.cred_type = 'api_key' AND c.status != 'dead' THEN 2 "
                    "WHEN c.status != 'dead' THEN 3 ELSE 4 END, "
                    "c.sort_order ASC, c.created_at ASC LIMIT 1",
                    (ns.provider_id,),
                ).fetchone()
                if row:
                    cr, secret = get_credential_secret_for_runtime(rx, row[0])
                    cred_type = str(cr.get("cred_type") or "api_key")
        try:
            url, hdrs = build_probe_request(prov, secret, cred_type=cred_type, require_secret=False)
            body, ms = _http_get_json(url, hdrs, timeout_s, secret)
            bal_vnd, bal_err = None, None
            if (bpath := str(prov.get("balance_api_path") or "").strip()):
                try:
                    burl, bhdrs = resolve_balance_probe_target(prov["base_url"], bpath, hdrs)
                    bbody, _ = _http_get_json(burl, bhdrs, timeout_s, secret)
                    bal_vnd = extract_balance_vnd(bbody)
                except (CliCommandError, SsrfBlockedError, httpx.HTTPError, ValueError) as bexc:
                    bal_err = redact_secrets(str(bexc), known_secrets=(secret,) if secret else ())
            now = time.time()
            with transaction(conn) as tx:
                update_provider(tx, ns.provider_id, {"last_ping_status": "ok", "last_ping_ms": ms, "last_ping_at": now}, now=now)
                if bal_vnd is not None:
                    record_wallet_snapshot(tx, ns.provider_id, bal_vnd, note="cli probe", now=now)
            out: dict[str, Any] = {
                "ok": True,
                "provider_id": ns.provider_id,
                "models": extract_probe_models(body),
                "latency_ms": ms,
                **({"balance_vnd": bal_vnd} if bal_vnd is not None else {}),
                **({"balance_error": bal_err} if bal_err is not None else {}),
                **notify_daemon_reload(),
            }
            return CliResult(data=out, command="provider probe")
        except (CliCommandError, SsrfBlockedError):
            with transaction(conn) as tx:
                update_provider(tx, ns.provider_id, {"last_ping_status": "error", "last_ping_ms": None, "last_ping_at": time.time()})
            notify_daemon_reload()
            raise
        except (OutboundCredentialError, ProtocolBridgeError, ValueError) as exc:
            with transaction(conn) as tx:
                update_provider(tx, ns.provider_id, {"last_ping_status": "error", "last_ping_ms": None, "last_ping_at": time.time()})
            notify_daemon_reload()
            msg = redact_secrets(str(exc), known_secrets=(secret,) if secret else ())
            raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", msg) from exc
