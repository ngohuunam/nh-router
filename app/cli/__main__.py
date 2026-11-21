"""Entrypoint cho `nhctl` và `python -m app.cli` (<= 60 dòng)."""
from __future__ import annotations

import sys

from app.cli.main import run_cli


def main(argv: list[str] | None = None) -> int:
    code = run_cli(argv)
    if __name__ == "__main__":
        raise SystemExit(code)
    return code


if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
