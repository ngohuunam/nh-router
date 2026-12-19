"""[ATOM] L2_domain/draft_ops_engine — Draft operation dispatcher and unified control-plane facade
Layer: L2_domain
CLI: nhctl state|catalog|leg|draft | Tool: apply_draft_op
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft_id, tool, args -> Outputs: dict
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, require_tool_permission
from app.atoms.L1_persistence.repo_routing_drafts import RoutingRepoError
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.draft_ops_legs import (
    add_leg,
    discard_draft,
    move_leg,
    remove_leg,
    set_attribute,
    set_error_script,
)
from app.atoms.L2_domain.draft_ops_route_policy import set_route_policy
from app.atoms.L2_domain.draft_ops_templates import (
    assign_template,
    clone_template,
    create_template,
    delete_template,
    rename_template,
    reorder_templates,
    stage_client_changes,
)

_DISPATCH = {
    "create_template": create_template,
    "clone_template": clone_template,
    "rename_template": rename_template,
    "reorder_templates": reorder_templates,
    "delete_template": delete_template,
    "assign_template": assign_template,
    "set_route_policy": set_route_policy,
    "stage_client_changes": stage_client_changes,
    "add_leg": add_leg,
    "remove_leg": remove_leg,
    "move_leg": move_leg,
    "set_attribute": set_attribute,
    "set_error_script": set_error_script,
    "discard_draft": discard_draft,
}


def apply_draft_op(
    conn: DbPath | sqlite3.Connection,
    ctx: InvocationContext,
    draft_id: str,
    tool: str,
    args: Mapping[str, Any] | None = None,
    *,
    now: float | None = None,
) -> dict[str, Any]:
    require_tool_permission(ctx, tool)
    fn = _DISPATCH.get(tool)
    if fn is None:
        raise RoutingRepoError(f"Unsupported draft op tool: {tool!r}")
    clean = dict(args or {})
    if "draft_id" in clean and clean.pop("draft_id") != draft_id:
        raise RoutingRepoError("args.draft_id mismatches draft_id")
    clean.pop("now", None)
    try:
        return fn(conn, ctx, draft_id, **clean, now=now)
    except TypeError as exc:
        raise RoutingRepoError(f"Invalid arguments for {tool}: {exc}") from exc
