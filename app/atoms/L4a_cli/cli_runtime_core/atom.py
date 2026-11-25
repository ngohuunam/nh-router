"""[ATOM] L4a_cli/cli_runtime_core — CLI exit codes, JSON envelope, exceptions, DB open, and daemon reload
Layer: L4a_cli
CLI: none | Tool: none
Tx: owner | Inputs: argv, env, DbPath, Settings -> Outputs: CliResult | dict | tuple
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NoReturn

import httpx

from app.atoms.L0_foundation.crypto_aead import CryptoError, redact_secrets
from app.atoms.L0_foundation.principal_auth import VALID_PRINCIPALS, InvocationContext
from app.atoms.L0_foundation.ssrf_net_guard import SsrfBlockedError
from app.atoms.L1_persistence.schema_ddl import apply_schema, init_database, migrate_schema, seed_defaults
from app.atoms.L1_persistence.sqlite_tx import DbPath, SqliteTxError, open_connection, resolve_db_path, transaction
from app.config import get_settings

EXIT_OK = 0
EXIT_VALIDATION = 2
EXIT_NOT_FOUND = 3
EXIT_CONFLICT = 4
EXIT_AUTH = 5
EXIT_NETWORK = 6
EXIT_INTERNAL = 7

CLI_ADMIN_CONTEXT = InvocationContext("ui_admin", "cli:local", csrf_verified=True)


class CliCommandError(Exception):
    def __init__(
        self, exit_code: int, code: str, message: str, *, details: Any = None, known_secrets: Sequence[str] = (),
    ) -> None:
        super().__init__(message)
        self.exit_code = int(exit_code)
        self.code = str(code)
        self.message = str(message)
        self.details = details
        self.known_secrets = tuple(known_secrets)


class _HelpExit(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True, slots=True)
class CliResult:
    data: Any
    next_suggested_commands: Sequence[str] = ()
    text: str = ""
    command: str | None = None


class _NhArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CliCommandError(EXIT_VALIDATION, "INVALID_ARGS", message)

    def exit(self, status: int = 0, message: str | None = None) -> NoReturn:
        if status == 0:
            raise _HelpExit(message or "")
        msg = (message or f"CLI exited with status {status}").strip()
        raise CliCommandError(EXIT_VALIDATION, "INVALID_ARGS", msg)

    def print_help(self, file: Any = None) -> NoReturn:
        raise _HelpExit(self.format_help())


def make_envelope(
    ok: bool,
    command: str,
    data: Any = None,
    error: dict[str, Any] | None = None,
    next_suggested_commands: Sequence[str] = (),
) -> dict[str, Any]:
    return {
        "ok": bool(ok),
        "command": command,
        "data": data,
        "error": error,
        "next_suggested_commands": list(next_suggested_commands),
    }


def is_json_mode(target: Sequence[str] | argparse.Namespace | None = None) -> bool:
    if os.environ.get("NH_OUTPUT", "").strip().lower() == "json":
        return True
    if isinstance(target, argparse.Namespace):
        return bool(getattr(target, "json", False))
    return "--json" in target if target is not None else False


def get_cli_context() -> InvocationContext:
    raw = os.environ.get("NH_CLI_DEFAULT_PRINCIPAL", "").strip() or "ui_admin"
    if raw == "ui_admin":
        return CLI_ADMIN_CONTEXT
    if raw in VALID_PRINCIPALS:
        return InvocationContext(raw, f"cli:{raw}", csrf_verified=False)  # type: ignore[arg-type]
    raise CliCommandError(EXIT_AUTH, "INVALID_PRINCIPAL", f"Invalid NH_CLI_DEFAULT_PRINCIPAL: {raw!r}")


_SECRET_FLAGS = ("--secret", "--new-token", "--oauth-refresh-token")


def _extract_argv_secrets(argv: Sequence[str]) -> tuple[str, ...]:
    out: list[str] = []
    it = iter(argv)
    for tok in it:
        if tok in _SECRET_FLAGS:
            if (nxt := next(it, None)) is not None and nxt:
                out.append(str(nxt))
            continue
        for fl in _SECRET_FLAGS:
            if tok.startswith(f"{fl}=") and (val := tok.split("=", 1)[1]):
                out.append(val)
                break
    return tuple(out)


def map_exception_to_exit(exc: BaseException, *, known_secrets: Sequence[str] = ()) -> tuple[int, str, str]:
    secs = tuple(dict.fromkeys([*known_secrets, *(getattr(exc, "known_secrets", ()) or ())]))
    if isinstance(exc, CliCommandError):
        return exc.exit_code, exc.code, redact_secrets(exc.message, known_secrets=secs)
    if isinstance(exc, SsrfBlockedError) or isinstance(exc.__cause__, SsrfBlockedError):
        ssrf = exc if isinstance(exc, SsrfBlockedError) else exc.__cause__
        code = str(getattr(ssrf, "code", "") or "SSRF_BLOCKED").upper()
        return EXIT_NETWORK, code, redact_secrets(str(ssrf), known_secrets=secs)
    if isinstance(exc, CryptoError):
        return EXIT_INTERNAL, "CRYPTO_ERROR", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(cli_code := getattr(exc, "cli_exit_code", None), int):
        return cli_code, str(getattr(exc, "code", "ERROR")).upper(), redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, FileNotFoundError):
        return EXIT_NOT_FOUND, "NOT_FOUND", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, (httpx.HTTPError, TimeoutError, ConnectionError)):
        return EXIT_NETWORK, "NETWORK_ERROR", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, (SqliteTxError, sqlite3.Error)):
        return EXIT_INTERNAL, "DB_ERROR", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, (ValueError, TypeError, json.JSONDecodeError)):
        return EXIT_VALIDATION, "VALIDATION_ERROR", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, LookupError):
        return EXIT_NOT_FOUND, "NOT_FOUND", redact_secrets(str(exc), known_secrets=secs)
    if isinstance(exc, PermissionError):
        return EXIT_AUTH, "PERMISSION_DENIED", redact_secrets(str(exc), known_secrets=secs)
    return EXIT_INTERNAL, "INTERNAL_ERROR", redact_secrets(str(exc) or type(exc).__name__, known_secrets=secs)


def open_cli_db(db_path: DbPath | None = None) -> sqlite3.Connection:
    target = resolve_db_path(db_path)
    if target == ":memory:" or (isinstance(target, str) and "mode=memory" in target):
        conn = open_connection(target)
        try:
            with transaction(conn) as tx:
                apply_schema(tx)
                migrate_schema(tx)
                seed_defaults(tx)
        except BaseException:
            conn.close()
            raise
        return conn
    init_database(target)
    return open_connection(target)


def open_cli_ro_db(db_path: DbPath | None = None) -> sqlite3.Connection:
    target = resolve_db_path(db_path)
    if target == ":memory:" or (isinstance(target, str) and "mode=memory" in target):
        return open_cli_db(target)
    if not Path(target).is_file():
        return open_cli_db(":memory:")
    try:
        return open_connection(target, readonly=True)
    except (sqlite3.Error, SqliteTxError, OSError):
        return open_cli_db(":memory:")


def _format_url_host(host: str) -> str:
    h = str(host or "").strip()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    if not h or h in ("0.0.0.0", "::", "*"):
        return "127.0.0.1"
    return f"[{h}]" if ":" in h else h


def _discover_daemon_endpoint(
    s: Any, explicit_port: int | None = None, explicit_host: str | None = None,
) -> tuple[str, int]:
    env_h = (os.environ.get("NH_ROUTER_HOST") or "").strip()
    env_p = (os.environ.get("NH_ROUTER_PORT") or "").strip()
    st_host, st_port = "", None
    try:
        raw = json.loads(s.daemon_state_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            rp = raw.get("port")
            if rp is not None and not isinstance(rp, bool) and 1 <= (p := int(rp)) <= 65535:
                st_port = p
            st_host = str(raw.get("host") or "").strip()
    except (OSError, ValueError, TypeError, OverflowError, json.JSONDecodeError):
        pass
    if explicit_port is not None:
        if isinstance(explicit_port, bool) or not (1 <= int(explicit_port) <= 65535):
            raise ValueError(f"Invalid daemon port: {explicit_port!r}")
        eff_port = int(explicit_port)
    elif env_p:
        eff_port = int(s.port)
    else:
        eff_port = st_port if st_port is not None else int(s.port)
    eff_host = _format_url_host(explicit_host or env_h or st_host or str(getattr(s, "host", "") or ""))
    return eff_host, eff_port


def _discover_daemon_port(s: Any, explicit_port: int | None = None) -> int:
    return _discover_daemon_endpoint(s, explicit_port)[1]


def notify_daemon_reload(
    port: int | None = None,
    daemon_token: str | None = None,
    *,
    timeout_s: float = 1.5,
) -> dict[str, Any]:
    s = get_settings()
    eff_host, eff_port = _discover_daemon_endpoint(s, port)
    eff_tok = s.daemon_control_token if daemon_token is None else daemon_token
    try:
        with httpx.Client(timeout=timeout_s, trust_env=False) as client:
            resp = client.post(
                f"http://{eff_host}:{eff_port}/api/internal/reload-snapshot",
                headers={"X-Daemon-Token": eff_tok},
            )
        if 200 <= resp.status_code < 300:
            return {"daemon_synced": True, "daemon_status": "online"}
        return {"daemon_synced": False, "daemon_status": f"http_{resp.status_code}"}
    except (httpx.HTTPError, OSError):
        return {"daemon_synced": False, "daemon_status": "offline"}
