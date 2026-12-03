"""[ATOM] L4a_cli/cli_flying_app — Isolated floating-log process, single-instance GUI and CLI lifecycle
Layer: L4a_cli
CLI: nhctl flying-logs | Tool: none
Tx: none | Inputs: Path | None -> Outputs: int | CliResult | bool
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from app.atoms.L4a_cli.cli_flying_logs import read_recent_logs
from app.atoms.L4a_cli.cli_flying_native import NativeLaunchError, launch_native, resolve_router_url
from app.atoms.L4a_cli.cli_runtime_core import EXIT_CONFLICT, EXIT_INTERNAL, EXIT_VALIDATION, CliCommandError, CliResult
from app.atoms.L4a_cli.cli_tray_platform import SingleInstanceGuard
from app.config import ROOT_DIR, get_settings


def run_flying_window(fetcher: Any, *, version: str) -> int:
    """Import Tk only in the GUI child, never while building the CLI parser."""
    from app.atoms.L4a_cli.cli_flying_window import run_flying_window as run_window

    return run_window(fetcher, version=version)


class FlyingLogProcess:
    """Own at most one child window; never terminate an externally opened GUI."""

    def __init__(self, url: str | Callable[[], str]) -> None:
        self._url = url
        self._proc: subprocess.Popen | None = None
        self._endpoint: str | None = None
        self._lock = threading.Lock()

    def show(self) -> bool:
        with self._lock:
            endpoint = resolve_router_url(self._url() if callable(self._url) else self._url)
            if self._proc is not None and self._proc.poll() is None and self._endpoint == endpoint:
                return False
            self._close_owned()
            self._proc = launch_native(endpoint)
            self._endpoint = endpoint
            return True

    def close(self) -> None:
        with self._lock:
            self._close_owned()

    def _close_owned(self) -> None:
        """Caller holds the lock; clear ownership even when launch/cleanup fails."""
        proc, self._proc = self._proc, None
        self._endpoint = None
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except (OSError, subprocess.TimeoutExpired):
                return
        except OSError:
            return


def run_legacy_flying_logs(db_path: Path | None = None) -> int:
    """Show metadata from a local DB without starting a server or modifying it."""
    settings = get_settings()
    path = Path(db_path if db_path is not None else settings.db_path).resolve()
    identity = hashlib.sha256(os.path.normcase(str(path)).encode("utf-8")).hexdigest()[:24]
    guard = SingleInstanceGuard(f"NHRouterFlyingLogs-{identity}", lock_dir=settings.data_dir)
    if not guard.acquire():
        return 1
    try:
        return run_flying_window(partial(read_recent_logs, path), version=settings.version)
    finally:
        guard.release()


def run_flying_logs(url: str | None = None) -> int:
    """Launch the native subscriber; native owns the endpoint mutex until exit."""
    return launch_native(url).wait()


def _cmd_flying_logs(ns: argparse.Namespace, _ctx: Any) -> CliResult:
    if ns.db is not None:
        raise CliCommandError(EXIT_VALIDATION, "FLYING_LOGS_DB_DEPRECATED", "--db is deprecated; use --url for the live router")
    try:
        rc = run_flying_logs(ns.url)
    except NativeLaunchError as exc:
        raise CliCommandError(EXIT_INTERNAL, "FLYING_LOGS_START_FAILED", str(exc)) from None
    if rc == 1:
        raise CliCommandError(EXIT_CONFLICT, "FLYING_LOGS_ALREADY_OPEN", "Cửa sổ log nổi đã mở cho endpoint này")
    if rc != 0:
        raise CliCommandError(EXIT_INTERNAL, "FLYING_LOGS_START_FAILED", f"Native flying logs exited with code {rc}")
    return CliResult(data={"exit_code": 0}, text="Đã đóng cửa sổ log nổi")


def register_commands(subs: Any, common: Any) -> None:
    parser = subs.add_parser("flying-logs", parents=[common], help="Open live Req / Prompt / Session logs")
    parser.add_argument("--url", default=None, help="Router base URL (default: daemon discovery/settings)")
    parser.add_argument("--db", type=Path, default=None, help="Deprecated; use --url for the live router")
    parser.set_defaults(handler=_cmd_flying_logs, command_name="flying-logs")
