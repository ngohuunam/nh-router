"""[ATOM] cli/cli_atoms/cli_logs_and_turns — Lệnh CLI xem Logs theo Request/Turn, gắn Tag & Export.
CLI: nhctl logs requests|turns|show|tag|untag|export | Tool: none | Spec: UI-SPEC.md §14
Tx: owner | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import NotFoundError
from app.db.db_atoms.repo_logs_query_and_turns import (
    get_request_detail_with_attempts,
    query_requests_paginated,
    query_turn_children_batch,
    query_turns_paginated,
)
from app.db.db_atoms.repo_tags_and_export import add_log_tag, export_logs_content, remove_log_tag
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def _h_reqs(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_read")
    filters = {k: v for k, v in (("q", ns.q), ("client_id", ns.client), ("result_filter", ns.result)) if v}
    with st.read_conn() as conn:
        return query_requests_paginated(conn, filters, page=ns.page, page_size=ns.page_size)


def _h_turns(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_read")
    filters = {k: v for k, v in (("q", ns.q), ("client_id", ns.client)) if v}
    with st.read_conn() as conn:
        return query_turns_paginated(conn, filters, page=ns.page, page_size=ns.page_size)


def _h_show(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_read")
    with st.read_conn() as conn:
        if ns.request:
            det = get_request_detail_with_attempts(conn, ns.request)
            if not det:
                raise NotFoundError(f"Không tìm thấy request '{ns.request}'")
            return det
        sess, tid = ns.turn.split("::", 1)
        return query_turn_children_batch(conn, sess, tid, offset=ns.offset, limit=10)


def _h_tag(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_tag", require_csrf_for_ui=True)
    with st.transaction() as conn:
        return add_log_tag(conn, ns.target_type, ns.target_id, ns.tag)


def _h_untag(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_tag", require_csrf_for_ui=True)
    with st.transaction() as conn:
        return {"removed": remove_log_tag(conn, ns.target_type, ns.target_id, ns.tag)}


def _h_export(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    require_permission(ctx, "logs_export")
    with st.read_conn() as conn:
        content = export_logs_content(conn, {}, view=ns.view, fmt=ns.format)
    return {"format": ns.format, "view": ns.view, "content": content}


def register_commands(subparsers: Any) -> None:
    p_logs = subparsers.add_parser("logs", help="Tra cứu Logs & Lượt prompt")
    sub = p_logs.add_subparsers(dest="subcmd")

    p_req = sub.add_parser("requests")
    p_req.add_argument("--q", default=None)
    p_req.add_argument("--client", default=None)
    p_req.add_argument("--result", default=None)
    p_req.add_argument("--page", type=int, default=1)
    p_req.add_argument("--page-size", type=int, default=50)
    p_req.set_defaults(cmd_name="logs.requests", handler=_h_reqs)

    p_trn = sub.add_parser("turns")
    p_trn.add_argument("--q", default=None)
    p_trn.add_argument("--client", default=None)
    p_trn.add_argument("--page", type=int, default=1)
    p_trn.add_argument("--page-size", type=int, default=50)
    p_trn.set_defaults(cmd_name="logs.turns", handler=_h_turns)

    p_sh = sub.add_parser("show")
    p_sh.add_argument("--request", default=None)
    p_sh.add_argument("--turn", default=None)
    p_sh.add_argument("--offset", type=int, default=0)
    p_sh.set_defaults(cmd_name="logs.show", handler=_h_show)

    for act, fn in (("tag", _h_tag), ("untag", _h_untag)):
        pt = sub.add_parser(act)
        pt.add_argument("--target-type", required=True, choices=["request", "turn"])
        pt.add_argument("--target-id", required=True)
        pt.add_argument("--tag", required=True)
        pt.set_defaults(cmd_name=f"logs.{act}", handler=fn)

    p_exp = sub.add_parser("export")
    p_exp.add_argument("--view", default="requests", choices=["requests", "turns"])
    p_exp.add_argument("--format", default="jsonl", choices=["jsonl", "csv", "json"])
    p_exp.set_defaults(cmd_name="logs.export", handler=_h_export)
