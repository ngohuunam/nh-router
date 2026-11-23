"""Entrypoint for `nhctl` and `python -m app.cli`."""
from __future__ import annotations

import json
import os
import sys

_MISSING_CLI_MODULES = frozenset(
    {"app.atoms", "app.atoms.L4a_cli", "app.atoms.L4a_cli.cli_runtime"}
)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        from app.atoms.L4a_cli.cli_runtime import main as runtime_main
    except ModuleNotFoundError as exc:
        if exc.name not in _MISSING_CLI_MODULES:
            raise
        msg = (
            "nhctl CLI runtime (app.atoms.L4a_cli.cli_runtime) is not implemented yet "
            "(scheduled for Phase 4A)."
        )
        as_json = ("--json" in args) or (os.environ.get("NH_OUTPUT", "").strip().lower() == "json")
        if as_json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "command": "nhctl",
                        "data": None,
                        "error": {"code": "NOT_IMPLEMENTED", "message": msg},
                        "next_suggested_commands": [],
                    },
                    ensure_ascii=False,
                )
            )
        else:
            print(f"ERROR (7): {msg}", file=sys.stderr)
        return 7
    return int(runtime_main(args))


if __name__ == "__main__":
    raise SystemExit(main())
