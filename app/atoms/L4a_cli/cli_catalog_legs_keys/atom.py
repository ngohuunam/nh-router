"""[ATOM] L4a_cli/cli_catalog_legs_keys — CLI handlers for leg CRUD/stats and credential add/test/reveal/delete
Layer: L4a_cli
CLI: nhctl leg|key | Tool: get_leg_stats
Tx: owner | Inputs: Namespace, InvocationContext, DbPath -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
from contextlib import closing
from typing import Any

from protocol_bridge import ProtocolBridgeError

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogNotFoundError, CatalogValidationError, add_leg_credential, create_leg, delete_leg,
    delete_leg_credential, get_credential_secret_for_runtime, get_leg, get_provider,
    parse_catalog_int, reveal_api_key, update_credential_status, update_leg, update_leg_credential,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.capability_and_gate import validate_time_windows
from app.atoms.L2_domain.draft_ops_engine import get_leg_stats, list_catalog
from app.atoms.L2_domain.error_script_custom_rules import reset_cred_failures
from app.atoms.L2_domain.error_script_engine import validate_error_script
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import validate_probe_timeout
from app.atoms.L3_protocol_bridge.outbound_translator import OutboundCredentialError, build_probe_request, extract_probe_models
from app.atoms.L4a_cli.cli_catalog_providers import _collect, _http_get_json, _parse_bool
from app.atoms.L4a_cli.cli_catalog_validation import normalize_cli_leg_error_script
from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION, CliCommandError, CliResult, notify_daemon_reload, open_cli_db


def _chk_es_strict(es: Any) -> None:
    if errs := validate_error_script(es)[0]:
        raise CatalogValidationError("; ".join(errs))


def _cmd_leg_list(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        legs = list_catalog(conn, ctx=ctx)["legs"]
    if ns.provider_id:
        legs = [lg for lg in legs if lg["provider_id"] == ns.provider_id]
    return CliResult(data={"legs": legs}, command="leg list")


def _cmd_leg_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    scalars = (
        "id", "provider_id", "name", "model_id", "max_context", "allow_context_up_to",
        "max_output", "allow_output_up_to", "max_requests_per_turn", "allow_requests_per_turn",
        "turn_limit_scope", "error_script_preset",
    )
    jsons = (
        "capabilities_json", "catalog_capabilities_json", "protocol_capabilities_json",
        "time_windows_json", "error_script_json", "pricing_json", "antigravity_config_json",
    )
    data = _collect(ns, scalars, jsons)
    data.setdefault("name", data["model_id"])
    if ns.enabled is not None:
        data["enabled"] = _parse_bool(ns.enabled)
    data = normalize_cli_leg_error_script(data)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            prov = get_provider(tx, str(data["provider_id"]))
            caps_val = make_catalog_caps_validator(str(data["model_id"]), base_layers=(prov["protocol_capabilities"],))
            leg = create_leg(
                tx, data, caps_validator=caps_val,
                time_windows_validator=validate_time_windows, error_script_validator=_chk_es_strict,
            )
    return CliResult(
        data={"leg": leg, **notify_daemon_reload()},
        next_suggested_commands=[f"nhctl key add --leg {leg['id']} --label Primary --secret <KEY> --json"],
        command="leg add",
    )


def _cmd_leg_update(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    scalars = (
        "name", "model_id", "max_context", "allow_context_up_to", "max_output",
        "allow_output_up_to", "max_requests_per_turn", "allow_requests_per_turn",
        "turn_limit_scope", "error_script_preset",
    )
    jsons = (
        "capabilities_json", "catalog_capabilities_json", "protocol_capabilities_json",
        "time_windows_json", "error_script_json", "pricing_json", "antigravity_config_json",
    )
    patch = _collect(ns, scalars, jsons)
    if ns.enabled is not None:
        patch["enabled"] = _parse_bool(ns.enabled)
    if not patch:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "At least one update flag is required")
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            cur = get_leg(tx, ns.leg_id, include_credentials=False)
            patch = normalize_cli_leg_error_script(patch, conn=tx, leg_id=ns.leg_id)
            for mx, al in (("max_context", "allow_context_up_to"), ("max_output", "allow_output_up_to")):
                if mx in patch and al not in patch:
                    new_mx = parse_catalog_int(patch[mx], mx)
                    cur_al, cur_mx = int(cur[al]), int(cur[mx])
                    patch[al] = new_mx if cur_al == cur_mx else min(cur_al, new_mx)
            has_caps = "capabilities" in patch or "capabilities_json" in patch
            has_cat = "catalog_capabilities" in patch or "catalog_capabilities_json" in patch
            if has_caps and not has_cat:
                raw_caps = patch["capabilities"] if "capabilities" in patch else patch["capabilities_json"]
                if isinstance(raw_caps, dict):
                    cat_caps = dict(cur.get("catalog_capabilities") or {})
                    for ck, cv in raw_caps.items():
                        if isinstance(cv, dict) and isinstance(cv.get("supported"), bool):
                            prev_entry = cat_caps.get(ck)
                            cat_caps[ck] = {**(prev_entry if isinstance(prev_entry, dict) else {}), "supported": cv["supported"]}
                    patch["catalog_capabilities"] = cat_caps
            prov = get_provider(tx, cur["provider_id"])
            caps_val = make_catalog_caps_validator(
                str(patch.get("model_id") or cur["model_id"]),
                base_layers=(prov["protocol_capabilities"],),
            )
            leg = update_leg(
                tx, ns.leg_id, patch, caps_validator=caps_val,
                time_windows_validator=validate_time_windows, error_script_validator=_chk_es_strict,
            )
    return CliResult(data={"leg": leg, **notify_daemon_reload()}, command="leg update")


def _cmd_leg_delete(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            delete_leg(tx, ns.leg_id)
    return CliResult(data={"deleted": True, "leg_id": ns.leg_id, **notify_daemon_reload()}, command="leg delete")


def _cmd_leg_stats(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        data = get_leg_stats(conn, ns.leg_id, window=ns.window, ctx=ctx)
    return CliResult(data=data, command="leg stats")


def _cmd_key_add(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    scalars = (
        "id", "cred_type", "label", "secret", "oauth_email", "oauth_refresh_token",
        "oauth_expires_at", "status", "sort_order", "max_requests_per_turn",
        "allow_requests_per_turn", "turn_limit_scope",
    )
    data = _collect(ns, scalars, ())
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            cred = add_leg_credential(tx, ns.leg_id, data)
    return CliResult(data={"credential": cred, **notify_daemon_reload()}, command="key add")


def _cmd_key_update(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    scalars = ("label", "status", "sort_order", "max_requests_per_turn", "allow_requests_per_turn", "turn_limit_scope")
    patch = _collect(ns, scalars, ())
    if not patch:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "At least one update flag is required")
    if "status" in patch:
        st_val = "" if isinstance(patch["status"], bool) else str(patch["status"] or "").strip().lower()
        if st_val not in {"active", "disabled"}:
            raise CliCommandError(
                EXIT_VALIDATION,
                "VALIDATION_ERROR",
                f"Invalid key status: {patch['status']!r}; expected active|disabled",
            )
        patch["status"] = st_val
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            cred = update_leg_credential(tx, ns.cred_id, patch)
    if patch.get("status") == "active":
        reset_cred_failures(ns.cred_id)
    return CliResult(data={"credential": cred, **notify_daemon_reload()}, command="key update")


def _try_cli_reactivate_after_probe(tx: Any, cred_id: str, prior_status: str) -> tuple[bool, bool]:
    try:
        fresh, _ = get_credential_secret_for_runtime(tx, cred_id)
    except CatalogNotFoundError:
        return False, False
    cur_st = str(fresh.get("status") or "active").strip().lower()
    if cur_st == "active":
        if str(fresh.get("last_error") or "").strip():
            update_credential_status(tx, cred_id, last_error="")
            return False, True
        return False, False
    if cur_st == "disabled" and prior_status != "disabled":
        return False, False
    update_leg_credential(tx, cred_id, {"status": "active"})
    return True, False


def _cmd_key_test(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    try:
        timeout_s = validate_probe_timeout(ns.timeout)
    except ValueError as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", str(exc)) from exc
    with closing(open_cli_db()) as conn:
        with read_transaction(conn) as rx:
            cr, secret = get_credential_secret_for_runtime(rx, ns.cred_id)
            prov = get_provider(rx, get_leg(rx, cr["leg_id"], include_credentials=False)["provider_id"])
    try:
        url, hdrs = build_probe_request(prov, secret, cred_type=str(cr.get("cred_type") or "api_key"), require_secret=True)
    except (OutboundCredentialError, ProtocolBridgeError, ValueError) as exc:
        msg = redact_secrets(str(exc), known_secrets=(secret,) if secret else ())
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", msg, known_secrets=(secret,) if secret else ()) from exc
    body, ms = _http_get_json(url, hdrs, timeout_s, secret)
    models = extract_probe_models(body)
    reset_cred_failures(ns.cred_id)
    prior_st = str(cr.get("status") or "active").strip().lower()
    prior_err = str(cr.get("last_error") or "").strip()
    reactivated, cleared_err = False, False
    if prior_st != "active" or prior_err:
        with closing(open_cli_db()) as conn:
            with transaction(conn) as tx:
                reactivated, cleared_err = _try_cli_reactivate_after_probe(tx, ns.cred_id, prior_st)
    return CliResult(
        data={
            "ok": True, "reactivated": reactivated, "cred_id": ns.cred_id, "leg_id": cr["leg_id"],
            "models": models, "models_count": len(models), "latency_ms": ms,
            **(notify_daemon_reload() if (reactivated or cleared_err) else {}),
        },
        command="key test",
    )


def _cmd_key_reveal(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            secret = reveal_api_key(tx, ctx, ns.cred_id, confirmed=bool(ns.confirmed))
    return CliResult(data={"cred_id": ns.cred_id, "secret": secret}, command="key reveal")


def _cmd_key_delete(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    require_permission(ctx, Permission.CATALOG_MUTATE)
    with closing(open_cli_db()) as conn:
        with transaction(conn) as tx:
            delete_leg_credential(tx, ns.cred_id)
    return CliResult(data={"deleted": True, "cred_id": ns.cred_id, **notify_daemon_reload()}, command="key delete")
