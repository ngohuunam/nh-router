"""[ATOM] L4a_cli/cli_flying_app — Open the separately installed NH Logs application
Layer: L4a_cli
CLI: nhctl flying-logs | Tool: none
Tx: none | Inputs: environment -> Outputs: Path | CliResult
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from app.atoms.L4a_cli.cli_runtime_core import EXIT_INTERNAL, CliCommandError, CliResult
from app.atoms.L4a_cli.cli_tray_platform import open_path_in_os


class NhLogsOpenError(RuntimeError):
    """Safe user-facing error when the separately installed NH Logs is unavailable."""


def run_flying_logs() -> Path:
    """Open the separately installed NH Logs application from the current user profile."""
    roaming = os.environ.get("APPDATA")
    if not roaming:
        raise NhLogsOpenError("Không xác định được thư mục APPDATA của Windows")
    executable = Path(roaming) / "nh-logs" / "nh-logs.exe"
    if not executable.is_file():
        raise NhLogsOpenError(r"Không tìm thấy %APPDATA%\nh-logs\nh-logs.exe")
    try:
        if not open_path_in_os(executable):
            raise NhLogsOpenError(r"Không mở được %APPDATA%\nh-logs\nh-logs.exe")
    except OSError:
        raise NhLogsOpenError(r"Không mở được %APPDATA%\nh-logs\nh-logs.exe") from None
    return executable


def _cmd_flying_logs(ns: argparse.Namespace, _ctx: Any) -> CliResult:
    try:
        executable = run_flying_logs()
    except NhLogsOpenError as exc:
        raise CliCommandError(EXIT_INTERNAL, "FLYING_LOGS_START_FAILED", str(exc)) from None
    return CliResult(data={"opened": True, "path": str(executable)}, text="Đã mở NH Logs")


def register_commands(subs: Any, common: Any) -> None:
    parser = subs.add_parser("flying-logs", parents=[common], help="Open the installed NH Logs application")
    parser.set_defaults(handler=_cmd_flying_logs, command_name="flying-logs")
