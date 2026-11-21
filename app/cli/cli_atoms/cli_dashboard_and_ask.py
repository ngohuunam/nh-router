"""[ATOM] cli/cli_atoms/cli_dashboard_and_ask — Lệnh CLI xem Dashboard summary, hỏi ⌘K (ask) & chạy server.
CLI: nhctl dashboard summary | nhctl ask | nhctl serve | Tool: none | Spec: UI-SPEC.md §16, §17
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.db.db_atoms.repo_dashboard_metrics import query_dashboard_summary
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def _h_dash(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "dashboard_read")
    secs = {"1h": 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}.get(ns.window, 86400)
    with st.read_conn() as conn:
        return query_dashboard_summary(conn, window_seconds=secs)


def _h_ask(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    from app.core.assistant_atoms.run_assistant_draft_flow import handle_natural_command
    return handle_natural_command(st, ss, ns.prompt)


def _h_serve(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    import uvicorn
    uvicorn.run("app.main:app", host=ns.host, port=ns.port, reload=False)
    return {"status": "stopped"}


def register_commands(subparsers: Any) -> None:
    p_dash = subparsers.add_parser("dashboard", help="Xem KPI Dashboard")
    d_sub = p_dash.add_subparsers(dest="subcmd")
    p_sum = d_sub.add_parser("summary")
    p_sum.add_argument("--window", default="24h")
    p_sum.set_defaults(cmd_name="dashboard.summary", handler=_h_dash)

    p_ask = subparsers.add_parser("ask", help="Chạy câu lệnh tiếng Việt qua Assistant (draft-only)")
    p_ask.add_argument("prompt")
    p_ask.set_defaults(cmd_name="ask", handler=_h_ask)

    p_srv = subparsers.add_parser("serve", help="Khởi động Daemon Proxy & Web UI")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8000)
    p_srv.set_defaults(cmd_name="serve", handler=_h_serve)
