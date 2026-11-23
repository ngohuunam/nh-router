"""Double-click console-less Windows launcher for NH Router System Tray."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.cli.tray import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
