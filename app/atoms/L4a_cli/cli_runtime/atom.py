"""[ATOM] L4a_cli/cli_runtime — Agent-First CLI parser builder, submodule registration, and run_cli entrypoint
Layer: L4a_cli
CLI: nhctl map|schema|doctor|serve | Tool: none
Tx: none | Inputs: argv -> Outputs: tuple[int, dict] | int
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections.abc import Callable, Sequence
from typing import Any

from app.atoms.L4a_cli.cli_runtime_core import (
    CLI_ADMIN_CONTEXT,
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_INTERNAL,
    EXIT_NETWORK,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    _extract_argv_secrets,
    _HelpExit,
    _NhArgumentParser,
    get_cli_context,
    is_json_mode,
    make_envelope,
    map_exception_to_exit,
    notify_daemon_reload,
    open_cli_db,
    open_cli_ro_db,
)
from app.atoms.L4a_cli.cli_system_commands import _cmd_doctor, _cmd_map, _cmd_schema, _cmd_serve

_SUBMODULE_MODULES = (
    "app.atoms.L4a_cli.cli_catalog",
    "app.atoms.L4a_cli.cli_clients",
    "app.atoms.L4a_cli.cli_antigravity",
    "app.atoms.L4a_cli.cli_oauth_chatgpt",
    "app.atoms.L4a_cli.cli_routing_draft",
    "app.atoms.L4a_cli.cli_logs_ask",
    "app.atoms.L4a_cli.cli_tray_app",
    "app.atoms.L4a_cli.cli_flying_app",
    "app.atoms.L4a_cli.cli_model_checks",
    "app.atoms.L4a_cli.cli_backup",
)
_CLI_EXTENSIONS: list[Callable[[Any, argparse.ArgumentParser], None]] = []


def register_cli_extension(fn: Callable[[Any, argparse.ArgumentParser], None]) -> None:
    if fn not in _CLI_EXTENSIONS:
        _CLI_EXTENSIONS.append(fn)


def build_parser() -> argparse.ArgumentParser:
    common = _NhArgumentParser(add_help=False)
    common.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Output structured JSON envelope",
    )
    root = _NhArgumentParser(prog="nhctl", parents=[common], description="NH Router Agent-First CLI")
    subs = root.add_subparsers(dest="top_command", parser_class=_NhArgumentParser)
    subs.add_parser("map", parents=[common], help="Scan micro-atoms and status").set_defaults(
        handler=_cmd_map,
        command_name="map",
    )
    subs.add_parser("schema", parents=[common], help="Emit CLI JSON schema").set_defaults(
        handler=lambda _ns, _c: _cmd_schema(root),
        command_name="schema",
    )
    subs.add_parser("doctor", parents=[common], help="Check runtime environment").set_defaults(
        handler=_cmd_doctor,
        command_name="doctor",
    )
    p_srv = subs.add_parser("serve", parents=[common], help="Start FastAPI server")
    p_srv.add_argument("--host", default=None)
    p_srv.add_argument("--port", type=int, default=None)
    p_srv.set_defaults(handler=_cmd_serve, command_name="serve")
    for mod_name in _SUBMODULE_MODULES:
        try:
            mod = importlib.import_module(mod_name)
        except ModuleNotFoundError as exc:
            if exc.name == mod_name:
                continue
            raise
        reg = getattr(mod, "register_commands", None)
        if callable(reg):
            reg(subs, common)
    for ext in _CLI_EXTENSIONS:
        ext(subs, common)
    return root


def run_cli(argv: Sequence[str] | None = None, *, emit: bool = True) -> tuple[int, dict[str, Any]]:
    args_list = list(sys.argv[1:] if argv is None else argv)
    json_mode = is_json_mode(args_list)
    cmd_label = " ".join([t for t in args_list if not t.startswith("-")][:2]) or "nhctl"
    parser = build_parser()
    try:
        ns = parser.parse_args(args_list)
        cmd_label = getattr(ns, "command_name", None) or cmd_label
        handler = getattr(ns, "handler", None)
        if handler is None:
            if not args_list:
                raise _HelpExit(parser.format_help())
            raise CliCommandError(EXIT_VALIDATION, "INVALID_ARGS", "Missing subcommand; pass --help for usage")
        json_mode = json_mode or is_json_mode(ns)
        res = handler(ns, get_cli_context())
        env = make_envelope(True, res.command or cmd_label, res.data, None, res.next_suggested_commands)
        if emit:
            out_txt = (
                json.dumps(env, ensure_ascii=False, default=str)
                if json_mode
                else (res.text or json.dumps(res.data, ensure_ascii=False, default=str))
            )
            print(out_txt)
        return EXIT_OK, env
    except _HelpExit as exc:
        env = make_envelope(True, "help", {"help": exc.message})
        if emit:
            print(json.dumps(env, ensure_ascii=False) if json_mode else exc.message.rstrip("\n"))
        return EXIT_OK, env
    except Exception as exc:
        code_exit, err_code, err_msg = map_exception_to_exit(exc, known_secrets=_extract_argv_secrets(args_list))
        env = make_envelope(False, cmd_label, None, {"code": err_code, "message": err_msg}, [])
        if emit:
            if json_mode:
                print(json.dumps(env, ensure_ascii=False))
            else:
                print(f"ERROR ({code_exit}) [{err_code}]: {err_msg}", file=sys.stderr)
        return code_exit, env


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run_cli(argv, emit=True)[0]
    except KeyboardInterrupt:
        return 0
