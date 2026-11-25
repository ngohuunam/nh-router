"""[ATOM] L4a_cli/cli_system_commands — System CLI commands (map, schema, doctor, serve)
Layer: L4a_cli
CLI: nhctl map|schema|doctor|serve | Tool: none
Tx: none | Inputs: Namespace, InvocationContext, ArgumentParser -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
from typing import Any

import httpx
import protocol_bridge

from app.atoms.L0_foundation.crypto_aead import get_aead_key_source
from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_logs_diagnostics import get_logging_doctor_stats
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4a_cli.cli_runtime_core import (
    EXIT_VALIDATION,
    CliCommandError,
    CliResult,
    _discover_daemon_endpoint,
    _discover_daemon_port,
    _format_url_host,
    make_envelope,
)
from app.config import ROOT_DIR, get_settings

_LAYERS = ("L0_foundation", "L1_persistence", "L2_domain", "L3_protocol_bridge", "L4a_cli", "L4b_http")
_SKILL_TOOLS_22 = (
    "get_route_state",
    "list_catalog",
    "get_leg_stats",
    "create_draft",
    "create_template",
    "clone_template",
    "rename_template",
    "reorder_templates",
    "delete_template",
    "assign_template",
    "stage_client_changes",
    "add_leg",
    "remove_leg",
    "move_leg",
    "set_attribute",
    "set_error_script",
    "discard_draft",
    "validate",
    "simulate",
    "diff",
    "commit",
    "undo_version",
)


def _cmd_map(_ns: argparse.Namespace, _ctx: InvocationContext) -> CliResult:
    atoms: list[dict[str, Any]] = []
    atoms_dir = ROOT_DIR / "app" / "atoms"
    for layer in _LAYERS:
        ldir = atoms_dir / layer
        if not ldir.is_dir():
            continue
        for child in sorted(ldir.iterdir()):
            if not child.is_dir() or child.name == "__pycache__":
                continue
            md_txt = (child / "ATOM.md").read_text(encoding="utf-8") if (child / "ATOM.md").is_file() else ""
            py_lines = (child / "atom.py").read_text(encoding="utf-8").splitlines() if (child / "atom.py").is_file() else []
            m_st = re.search(r"^Status:\s*(\S+)", md_txt, re.MULTILINE)
            atoms.append(
                {
                    "layer": layer,
                    "atom": child.name,
                    "status": m_st.group(1) if m_st else "UNKNOWN",
                    "lines": len(py_lines),
                    "header": py_lines[:4],
                }
            )
    approved = sum(1 for a in atoms if a["status"] == "APPROVED")
    return CliResult(
        data={"atoms": atoms, "total": len(atoms), "approved": approved},
        next_suggested_commands=["nhctl doctor --json", "nhctl schema --json"],
        text=f"nhctl map: {approved}/{len(atoms)} atoms APPROVED",
    )


def _describe_parser(parser: argparse.ArgumentParser) -> dict[str, Any]:
    opts = sorted({opt for act in parser._actions if act.option_strings for opt in act.option_strings})
    subs = {
        name: _describe_parser(sub)
        for act in parser._actions
        if isinstance(act, argparse._SubParsersAction)
        for name, sub in act.choices.items()
    }
    return {"options": opts, "subcommands": subs}


def _cmd_schema(root_parser: argparse.ArgumentParser) -> CliResult:
    data = {
        "schema_version": "1.0",
        "cli": "nhctl",
        "envelope": make_envelope(True, "<command>", {"...": "..."}, None, ["nhctl ... --json"]),
        "exit_codes": {
            "0": "ok",
            "2": "validation",
            "3": "not_found",
            "4": "conflict",
            "5": "auth",
            "6": "network_ssrf",
            "7": "internal",
        },
        "skill_tools_22": list(_SKILL_TOOLS_22),
        "commands": _describe_parser(root_parser),
    }
    return CliResult(data=data, next_suggested_commands=["nhctl map --json"], text="nhctl CLI schema v1.0")


def _cmd_doctor(_ns: argparse.Namespace, _ctx: InvocationContext) -> CliResult:
    s = get_settings()
    db_info: dict[str, Any] = {
        "path": str(s.db_path),
        "exists": s.db_path.is_file(),
        "initialized": False,
        "tables_count": 0,
        "current_version": None,
    }
    log_stats = get_logging_doctor_stats(None, s.db_path)
    if db_info["exists"]:
        try:
            with read_transaction(s.db_path) as tx:
                db_info["tables_count"] = int(
                    tx.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
                )
                row = tx.execute("SELECT current_version FROM routing_state_meta WHERE id = 1").fetchone()
                db_info["current_version"] = int(row[0]) if row else None
                db_info["initialized"] = True
                log_stats = get_logging_doctor_stats(tx, s.db_path)
        except sqlite3.Error as exc:
            db_info["initialized"] = False
            db_info["error"] = str(exc)
    log_dir = s.data_dir / "logs"
    log_stats["log_files"] = {
        fn: ((log_dir / fn).stat().st_size if (log_dir / fn).is_file() else 0)
        for fn in ("nh-router.jsonl", "nh-router-error.jsonl", "nh-router-tray.log")
    }
    pb_names = (
        "validate_capability_layers",
        "resolve_capabilities",
        "InMemoryLRUSidecar",
        "translate_request",
        "create_stream_translator",
        "LOGGER_NAME",
        "summarize_wire_shape",
        "redact_error_summary",
    )
    pb_exports = [n for n in pb_names if hasattr(protocol_bridge, n)]
    key_src = get_aead_key_source()
    daemon_status = "offline"
    d_host, daemon_port = _discover_daemon_endpoint(s)
    try:
        with httpx.Client(timeout=0.5, trust_env=False) as client:
            r = client.get(f"http://{d_host}:{daemon_port}/health")
            daemon_status = "online" if r.status_code == 200 else f"http_{r.status_code}"
    except (httpx.HTTPError, OSError):
        daemon_status = "offline"
    data = {
        "config": {
            "version": s.version,
            "host": s.host,
            "port": s.port,
            "allow_loopback_upstream": s.allow_loopback_upstream,
        },
        "database": db_info,
        "logging": log_stats,
        "protocol_bridge": {
            "version": getattr(protocol_bridge, "__version__", "unknown"),
            "exports_ok": len(pb_exports) == len(pb_names),
            "exports_count": len(getattr(protocol_bridge, "__all__", ())),
        },
        "aead": {"key_source": key_src, "ephemeral_warning": key_src != "env"},
        "ui_dist": {"dir": str(s.ui_dist_dir), "exists": (s.ui_dist_dir / "index.html").is_file()},
        "daemon": {
            "url": f"http://{d_host}:{daemon_port}",
            "status": daemon_status,
            "default_daemon_token_warning": not bool(os.environ.get("NH_ROUTER_DAEMON_TOKEN", "").strip()),
        },
    }
    return CliResult(
        data=data,
        next_suggested_commands=["nhctl map --json"],
        text=f"doctor: db_exists={db_info['exists']} daemon={daemon_status}",
    )


def _cmd_serve(ns: argparse.Namespace, _ctx: InvocationContext) -> CliResult:
    s = get_settings()
    host = (s.host if ns.host is None else str(ns.host)).strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1].strip()
    if not host:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "--host cannot be empty")
    raw_port = s.port if ns.port is None else ns.port
    if isinstance(raw_port, bool):
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", "--port must be in 1..65535")
    try:
        port = int(raw_port)
    except (TypeError, ValueError) as exc:
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"Invalid --port: {raw_port!r}") from exc
    if not (1 <= port <= 65535):
        raise CliCommandError(EXIT_VALIDATION, "VALIDATION_ERROR", f"--port must be in 1..65535, got {port}")
    import uvicorn

    prev = {k: os.environ.get(k) for k in ("NH_ROUTER_HOST", "NH_ROUTER_PORT")}
    os.environ["NH_ROUTER_HOST"] = host
    os.environ["NH_ROUTER_PORT"] = str(port)
    try:
        uvicorn.run("app.main:app", host=host, port=port, proxy_headers=False)
    finally:
        for k, v in prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return CliResult(
        data={"target": "app.main:app", "host": host, "port": port},
        text=f"Serving app.main:app at http://{_format_url_host(host)}:{port}",
    )
