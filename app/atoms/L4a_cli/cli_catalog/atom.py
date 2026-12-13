"""[ATOM] L4a_cli/cli_catalog — CLI parser registration for catalog, providers, legs, and credentials
Layer: L4a_cli
CLI: nhctl catalog|provider|leg|key | Tool: list_catalog, get_leg_stats
Tx: none | Inputs: subparsers, common ArgumentParser -> Outputs: None
"""
from __future__ import annotations

import argparse
from typing import Any

from app.atoms.L4a_cli.cli_catalog_legs_keys import (
    _cmd_key_add,
    _cmd_key_delete,
    _cmd_key_reveal,
    _cmd_key_test,
    _cmd_key_update,
    _cmd_leg_add,
    _cmd_leg_delete,
    _cmd_leg_list,
    _cmd_leg_stats,
    _cmd_leg_update,
)
from app.atoms.L4a_cli.cli_catalog_providers import (
    _cmd_catalog_detect_local,
    _cmd_catalog_list,
    _cmd_provider_add,
    _cmd_provider_delete,
    _cmd_provider_list,
    _cmd_provider_probe,
    _cmd_provider_update,
)


def _add_prov_flags(p: argparse.ArgumentParser, req: bool) -> None:
    p.add_argument("--name", required=req)
    p.add_argument("--prefix", required=req)
    p.add_argument("--base-url", required=req)
    p.add_argument("--protocol", required=req)
    p.add_argument("--auth-mode", default="api_key" if req else None)
    p.add_argument("--billing-mode", default="topup" if req else None)
    opts = (
        ("status", str),
        ("balance-api-path", str),
        ("poll-interval-sec", int),
        ("topup-url", str),
        ("manage-url", str),
        ("plan-name", str),
        ("quota-unit", str),
        ("quota-limit", float),
        ("reset-day", int),
        ("max-requests-per-turn", str),
        ("allow-requests-per-turn", str),
        ("turn-limit-scope", str),
        ("ua-mode", str),
        ("user-agent", str),
        ("extra-json", str),
    )
    for f, t in opts:
        p.add_argument(f"--{f}", type=t, default=None)
    recovery = p.add_mutually_exclusive_group()
    recovery.add_argument("--buffered-stream-recovery", dest="buffered_stream_recovery", action="store_true")
    recovery.add_argument("--no-buffered-stream-recovery", dest="buffered_stream_recovery", action="store_false")
    recovery.set_defaults(buffered_stream_recovery=None)
    p.add_argument("--headers-json", "--extra-headers-json", dest="extra_headers_json", default=None)
    p.add_argument(
        "--turn-limit-patterns-json", "--turn-limit-error-patterns-json",
        dest="turn_limit_error_patterns_json", default=None,
    )
    p.add_argument(
        "--protocol-caps-json",
        "--protocol-capabilities-json",
        dest="protocol_capabilities_json",
        default=None,
    )


def _add_leg_flags(p: argparse.ArgumentParser, req: bool) -> None:
    p.add_argument("--name", default=None)
    p.add_argument("--enabled", default="true" if req else None)
    opts = (
        ("max-context", int),
        ("allow-context-up-to", int),
        ("max-output", int),
        ("allow-output-up-to", int),
        ("max-requests-per-turn", str),
        ("allow-requests-per-turn", str),
        ("turn-limit-scope", str),
        ("capabilities-json", str),
        ("catalog-capabilities-json", str),
        ("time-windows-json", str),
        ("error-script-preset", str),
        ("error-script-json", str),
        ("pricing-json", str),
    )
    for f, t in opts:
        p.add_argument(f"--{f}", type=t, default=None)
    p.add_argument(
        "--protocol-caps-json",
        "--protocol-capabilities-json",
        dest="protocol_capabilities_json",
        default=None,
    )
    p.add_argument(
        "--antigravity-json",
        "--antigravity-config-json",
        dest="antigravity_config_json",
        default=None,
    )


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    cat = subparsers.add_parser("catalog", parents=[common], help="Inspect full catalog").add_subparsers(
        dest="catalog_cmd",
        parser_class=pcls,
    )
    cat.add_parser("list", parents=[common]).set_defaults(handler=_cmd_catalog_list, command_name="catalog list")
    cdl = cat.add_parser("detect-local", parents=[common])
    cdl.add_argument("--timeout", type=float, default=1.5)
    cdl.add_argument("--add", action="store_true")
    cdl.add_argument("--antigravity", action="store_true")
    cdl.set_defaults(handler=_cmd_catalog_detect_local, command_name="catalog detect-local")

    pr = subparsers.add_parser("provider", parents=[common], help="Manage providers").add_subparsers(
        dest="provider_cmd",
        parser_class=pcls,
    )
    pr.add_parser("list", parents=[common]).set_defaults(handler=_cmd_provider_list, command_name="provider list")
    pa = pr.add_parser("add", aliases=["create"], parents=[common])
    pa.add_argument("--id", default=None)
    _add_prov_flags(pa, True)
    pa.set_defaults(handler=_cmd_provider_add, command_name="provider add")
    pu = pr.add_parser("update", parents=[common])
    pu.add_argument("provider_id")
    _add_prov_flags(pu, False)
    pu.set_defaults(handler=_cmd_provider_update, command_name="provider update")
    pd = pr.add_parser("delete", parents=[common])
    pd.add_argument("provider_id")
    pd.set_defaults(handler=_cmd_provider_delete, command_name="provider delete")
    pp = pr.add_parser("probe", parents=[common])
    pp.add_argument("provider_id")
    pp.add_argument("--cred-id", default=None)
    pp.add_argument("--timeout", type=float, default=10.0)
    pp.set_defaults(handler=_cmd_provider_probe, command_name="provider probe")

    lg = subparsers.add_parser("leg", parents=[common], help="Manage legs").add_subparsers(
        dest="leg_cmd",
        parser_class=pcls,
    )
    ll = lg.add_parser("list", parents=[common])
    ll.add_argument("--provider", "--provider-id", dest="provider_id", default=None)
    ll.set_defaults(handler=_cmd_leg_list, command_name="leg list")
    la = lg.add_parser("add", parents=[common])
    la.add_argument("--id", default=None)
    la.add_argument("--provider", "--provider-id", dest="provider_id", required=True)
    la.add_argument("--model", "--model-id", dest="model_id", required=True)
    _add_leg_flags(la, True)
    la.set_defaults(handler=_cmd_leg_add, command_name="leg add")
    lu = lg.add_parser("update", parents=[common])
    lu.add_argument("leg_id")
    lu.add_argument("--model", "--model-id", dest="model_id", default=None)
    _add_leg_flags(lu, False)
    lu.set_defaults(handler=_cmd_leg_update, command_name="leg update")
    ld = lg.add_parser("delete", parents=[common])
    ld.add_argument("leg_id")
    ld.set_defaults(handler=_cmd_leg_delete, command_name="leg delete")
    ls = lg.add_parser("stats", parents=[common])
    ls.add_argument("leg_id")
    ls.add_argument("--window", default="86400")
    ls.set_defaults(handler=_cmd_leg_stats, command_name="leg stats")

    ky = subparsers.add_parser("key", parents=[common], help="Manage credentials").add_subparsers(
        dest="key_cmd",
        parser_class=pcls,
    )
    ka = ky.add_parser("add", parents=[common])
    ka.add_argument("--id", default=None)
    ka.add_argument("--leg", "--leg-id", dest="leg_id", required=True)
    ka.add_argument("--type", "--cred-type", dest="cred_type", default="api_key")
    ka.add_argument("--label", required=True)
    ka.add_argument("--secret", required=True)
    ka.add_argument("--oauth-email", default=None)
    ka.add_argument("--oauth-refresh-token", default=None)
    ka.add_argument("--oauth-expires-at", type=float, default=None)
    ka.add_argument("--status", default=None)
    ka.add_argument("--sort-order", type=int, default=None)
    ka.add_argument("--max-requests-per-turn", default=None)
    ka.add_argument("--allow-requests-per-turn", default=None)
    ka.add_argument("--turn-limit-scope", default=None)
    ka.set_defaults(handler=_cmd_key_add, command_name="key add")
    ku = ky.add_parser("update", parents=[common])
    ku.add_argument("cred_id")
    ku.add_argument("--label", default=None)
    ku.add_argument("--status", default=None)
    ku.add_argument("--sort-order", type=int, default=None)
    ku.add_argument("--max-requests-per-turn", default=None)
    ku.add_argument("--allow-requests-per-turn", default=None)
    ku.add_argument("--turn-limit-scope", default=None)
    ku.set_defaults(handler=_cmd_key_update, command_name="key update")
    kt = ky.add_parser("test", parents=[common])
    kt.add_argument("cred_id")
    kt.add_argument("--timeout", type=float, default=10.0)
    kt.set_defaults(handler=_cmd_key_test, command_name="key test")
    kr = ky.add_parser("reveal", parents=[common])
    kr.add_argument("cred_id")
    kr.add_argument("--confirm", "--confirmed", dest="confirmed", action="store_true")
    kr.set_defaults(handler=_cmd_key_reveal, command_name="key reveal")
    kd = ky.add_parser("delete", parents=[common])
    kd.add_argument("cred_id")
    kd.set_defaults(handler=_cmd_key_delete, command_name="key delete")
