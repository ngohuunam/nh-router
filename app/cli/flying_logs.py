"""Console-less native log window: pythonw -m app.cli.flying_logs."""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from app.atoms.L4a_cli.cli_flying_app import run_flying_logs
from app.atoms.L4a_cli.cli_flying_native import NativeLaunchError
from app.config import get_settings


def _show_error(message: str) -> None:
    if sys.stderr is not None:
        print(message, file=sys.stderr)
        return
    if os.name == "nt":
        try:
            ctypes.windll.user32.MessageBoxW(0, message, "NH Router flying logs", 0x10)
        except (AttributeError, OSError):
            return


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nh-router-flying-logs", description="NH Router floating log window")
    parser.add_argument("--url", default=None, help="Router base URL (default: daemon discovery/settings)")
    parser.add_argument("--db", type=Path, default=None, help="Deprecated; use --url")
    parser.add_argument("--version", action="version", version=f"NH Router v{get_settings().version}")
    ns = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if ns.db is not None:
        _show_error("--db is deprecated; use --url for the live router")
        return 2
    try:
        return run_flying_logs(ns.url)
    except NativeLaunchError as exc:
        _show_error(str(exc))
        return 7


if __name__ == "__main__":
    raise SystemExit(main())
