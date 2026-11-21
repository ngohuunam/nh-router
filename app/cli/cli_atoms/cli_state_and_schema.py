"""[ATOM] cli/cli_atoms/cli_state_and_schema — Lệnh state show, catalog list, schema, map & helpers chung CLI.
CLI: nhctl state show | nhctl catalog list | nhctl schema | nhctl map | Tool: get_route_state, list_catalog | Spec: ATOMIC-ARCHITECTURE-RULES.md §4.1
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.core.auth_atoms.invocation_context import ControlPlanePermissionError, InvocationContext
from app.core.control_plane import dispatch_agent_tool
from app.core.draft_atoms.tool_schema_and_aliases import (
    BadParamError,
    ConflictError,
    NotFoundError,
    ValidationFailedError,
    export_tool_schemas_json,
)
from app.db.db_atoms.repo_drafts_and_versions import get_state_meta
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def build_cli_runtime(db_path: Path | None) -> tuple[StorageManager, SnapshotStore]:
    settings = get_settings()
    target = db_path if db_path is not None else settings.db_path
    storage = StorageManager(target)
    store = SnapshotStore()
    store.rebuild_from_storage(storage)
    return storage, store


def notify_daemon_reload_if_running(storage: StorageManager) -> None:
    """Dual-Mode (AB-08): Nếu Daemon chạy cùng DB, gửi tín hiệu read-only reload-snapshot."""
    settings = get_settings()
    daemon_file = settings.daemon_state_path
    if not daemon_file.is_file() or storage.db_path == ":memory:":
        return
    try:
        info = json.loads(daemon_file.read_text(encoding="utf-8"))
        if os.path.realpath(storage.db_path) != info.get("db_path_realpath"):
            return
        import httpx
        url = f"http://{info.get('host', '127.0.0.1')}:{info['port']}/api/internal/reload-snapshot"
        httpx.post(url, headers={"X-NH-Daemon-Token": info.get("daemon_control_token", "")}, timeout=1.5)
    except Exception:
        pass


def map_exception_to_exit_code(exc: Exception) -> tuple[int, dict[str, Any]]:
    if isinstance(exc, (BadParamError, ValueError)):
        return 2, {"code": "BAD_PARAM", "message": str(exc)}
    if isinstance(exc, NotFoundError):
        return 3, {"code": "NOT_FOUND", "message": str(exc)}
    if isinstance(exc, ValidationFailedError):
        return 4, {"code": "VALIDATION_FAILED", "message": str(exc), "errors": exc.errors, "warnings": exc.warnings}
    if isinstance(exc, ConflictError):
        return 5, {"code": "CONFLICT", "message": str(exc)}
    if isinstance(exc, (ControlPlanePermissionError, PermissionError)):
        return 6, {"code": "PERMISSION_DENIED", "message": str(exc)}
    return 7, {"code": "INTERNAL_ERROR", "message": str(exc)}


def emit_json_ok(
    ns: Any, storage: StorageManager, ctx: InvocationContext, result: dict[str, Any], as_json: bool
) -> None:
    with storage.read_conn() as conn:
        meta = get_state_meta(conn)
    envelope = {
        "schema_version": "1.0",
        "ok": True,
        "exit_code": 0,
        "command": getattr(ns, "cmd_name", "cli"),
        "actor": ctx.actor_id,
        "version": int(meta["current_version"]),
        "catalog_revision": int(meta["catalog_revision"]),
        "draft_id": result.get("draft_id"),
        "draft_revision": result.get("draft_revision"),
        "data": result,
        "warnings": result.get("warnings", []),
        "errors": [],
        "next_suggested_commands": result.get("next_suggested_commands", []),
    }
    if as_json:
        print(json.dumps(envelope, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False))


def emit_json_error(
    cmd_name: str, exit_code: int, message: str, details: dict[str, Any] | None = None,
    as_json: bool = True, actor: str = "cli:local",
) -> None:
    envelope = {
        "schema_version": "1.0",
        "ok": False,
        "exit_code": exit_code,
        "command": cmd_name,
        "actor": actor,
        "data": None,
        "warnings": (details or {}).get("warnings", []),
        "errors": (details or {}).get("errors") or [{"code": (details or {}).get("code", "ERROR"), "message": message}],
        "next_suggested_commands": [],
    }
    if as_json:
        print(json.dumps(envelope, ensure_ascii=False, indent=2))
    else:
        print(f"ERROR ({exit_code}): {message}", file=sys.stderr)


def _scan_atom_map() -> list[dict[str, str]]:
    app_dir = Path(__file__).resolve().parent.parent.parent
    atoms: list[dict[str, str]] = []
    for py_file in sorted(app_dir.rglob("*.py")):
        if py_file.parent.name.endswith("_atoms") and py_file.name != "__init__.py":
            head = py_file.read_text(encoding="utf-8").splitlines()[:3]
            atoms.append({"file": str(py_file.relative_to(app_dir.parent)), "header": " | ".join(head)})
    return atoms


def register_commands(subparsers: Any) -> None:
    p_state = subparsers.add_parser("state", help="Xem routing state hiện tại")
    s_sub = p_state.add_subparsers(dest="subcmd")
    p_show = s_sub.add_parser("show")
    p_show.add_argument("--template", default=None)
    p_show.set_defaults(cmd_name="state.show", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "get_route_state", {"template_id": ns.template}))

    p_cat = subparsers.add_parser("catalog", help="Xem catalog")
    c_sub = p_cat.add_subparsers(dest="subcmd")
    p_clist = c_sub.add_parser("list")
    p_clist.set_defaults(cmd_name="catalog.list", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "list_catalog", {}))

    p_schema = subparsers.add_parser("schema", help="Xuất JSON Schema các tools")
    p_schema.add_argument("tool", nargs="?", default=None)
    p_schema.set_defaults(cmd_name="schema", handler=lambda ns, st, ss, ctx: {"schemas": export_tool_schemas_json() if not ns.tool else {ns.tool: export_tool_schemas_json()[ns.tool]}})

    p_map = subparsers.add_parser("map", help="Xuất bản đồ Micro-Atoms dạng JSON (AB-01)")
    p_map.set_defaults(cmd_name="map", handler=lambda ns, st, ss, ctx: {"atoms": _scan_atom_map()})
