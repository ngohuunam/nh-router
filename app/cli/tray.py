"""Console-less Windows & desktop tray entrypoint for `nh-router-tray` and `pythonw -m app.cli.tray`."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from app.atoms.L4a_cli.cli_tray_app import run_tray
from app.atoms.L4a_cli.cli_tray_platform import configure_tray_logging
from app.config import get_settings


def main(argv: Sequence[str] | None = None) -> int:
    s = get_settings()
    configure_tray_logging(s.data_dir, db_path=s.db_path)
    parser = argparse.ArgumentParser(prog="nh-router-tray", description="NH Router Desktop System Tray")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-autostart", action="store_true")
    parser.add_argument("--open-browser", action="store_true")
    ns = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    auto = False if ns.no_autostart else None
    return run_tray(ns.host, ns.port, auto_start=auto, open_browser=bool(ns.open_browser))


if __name__ == "__main__":
    raise SystemExit(main())
