"""[ATOM] L4a_cli/cli_flying_native — Private stdin native executable launch and router endpoint resolution
Layer: L4a_cli
CLI: none | Tool: none
Tx: none | Inputs: str | None -> Outputs: subprocess.Popen | str
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from app.atoms.L4a_cli.cli_runtime_core.atom import _discover_daemon_endpoint
from app.config import ROOT_DIR, get_settings


class NativeLaunchError(RuntimeError):
    """Safe user-facing native launch error without process/config contents."""


def resolve_router_url(url: str | None = None) -> str:
    if url is None:
        host, port = _discover_daemon_endpoint(get_settings())
        url = f"http://{host}:{port}"
    try:
        parts = urlsplit(url.strip())
        if (parts.scheme not in {"http", "https"} or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.query or parts.fragment or parts.port == 0
                or parts.path not in {"", "/"}
                or any(c.isspace() for c in url)):
            raise ValueError("Invalid endpoint")
        host = parts.hostname
        if host in {"0.0.0.0", "::", "*"}:
            host = "127.0.0.1"
        host = f"[{host}]" if ":" in host else host
        port = f":{parts.port}" if parts.port is not None else ""
        return f"{parts.scheme}://{host}{port}{parts.path.rstrip('/')}"
    except (ValueError, TypeError, AttributeError):
        raise NativeLaunchError("Invalid router URL; use --url with an HTTP(S) base URL without credentials or query") from None


def launch_native(url: str | None = None) -> subprocess.Popen:
    endpoint = resolve_router_url(url)
    exe = Path(os.environ.get("NH_FLYING_LOGS_EXE") or
               ROOT_DIR / "desktop" / "flying-logs" / "target" / "release" / "nh-flying-logs.exe").resolve()
    if not exe.is_file():
        raise NativeLaunchError("Native flying logs executable missing; build desktop/flying-logs or set NH_FLYING_LOGS_EXE")
    env = {key: value for key, value in os.environ.items() if key.upper() != "NH_ADMIN_TOKEN"}
    config = {"url": endpoint, "admin_token": os.environ.get("NH_ADMIN_TOKEN", "").strip()}
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = subprocess.Popen(
            [str(exe), "--config-stdin"], cwd=str(ROOT_DIR), stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, env=env,
        )
    except (OSError, ValueError):
        raise NativeLaunchError("Cannot start native flying logs; check the executable build and permissions") from None
    try:
        if proc.stdin is None:
            raise OSError("Missing config pipe")
        try:
            proc.stdin.write((json.dumps(config, ensure_ascii=False) + "\n").encode("utf-8"))
            proc.stdin.flush()
        finally:
            proc.stdin.close()
    except (OSError, ValueError):
        try:
            proc.terminate()
            proc.wait(timeout=2.0)
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
                proc.wait(timeout=2.0)
            except (OSError, subprocess.TimeoutExpired):
                pass
        raise NativeLaunchError("Cannot send private configuration to native flying logs; check the executable version") from None
    return proc
