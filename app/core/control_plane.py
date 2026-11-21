"""Control Plane Facade — Điều phối 22 Agent Tools & Draft Lifecycle (<= 100 dòng)."""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.draft_atoms import (
    op_assign_and_client_stage,
    op_commit_and_undo,
    op_create_and_discard_draft,
    op_diff_draft,
    op_leg_attributes_and_script,
    op_leg_chain_order,
    op_simulate_draft,
    op_template_lifecycle,
    op_validate_draft,
    query_route_state_and_stats,
)
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def dispatch_agent_tool(
    storage: StorageManager,
    snapshot_store: SnapshotStore,
    ctx: InvocationContext,
    tool_name: str,
    args: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Định tuyến thống nhất toàn bộ 22 atomic tools trong SKILL.md §2."""
    p = dict(args or {})
    if tool_name == "get_route_state":
        return query_route_state_and_stats.get_route_state(storage, ctx, p.get("template_id") or p.get("template"))
    if tool_name == "list_catalog":
        return query_route_state_and_stats.list_catalog(storage, ctx)
    if tool_name == "get_leg_stats":
        return query_route_state_and_stats.get_leg_stats(storage, ctx, p["leg_id"], p.get("window", "24h"))
    if tool_name == "create_draft":
        return op_create_and_discard_draft.create_draft(storage, ctx, p.get("base_version"))
    if tool_name == "discard_draft":
        return op_create_and_discard_draft.discard_draft(storage, ctx, p["draft_id"])
    if tool_name == "create_template":
        return op_template_lifecycle.create_template(storage, ctx, p["draft_id"], p["name"])
    if tool_name == "clone_template":
        return op_template_lifecycle.clone_template(storage, ctx, p["draft_id"], p["from_template"], p["name"])
    if tool_name == "rename_template":
        return op_template_lifecycle.rename_template(storage, ctx, p["draft_id"], p.get("template_id") or p["template"], p["name"])
    if tool_name == "reorder_templates":
        return op_template_lifecycle.reorder_templates(storage, ctx, p["draft_id"], p["template_ids"])
    if tool_name == "delete_template":
        return op_template_lifecycle.delete_template(storage, ctx, p["draft_id"], p.get("template_id") or p["template"])
    if tool_name == "assign_template":
        return op_assign_and_client_stage.assign_template(
            storage, ctx, p["draft_id"], p.get("client") or p["client_id"],
            p.get("request_type") or p["type"], p.get("template_id", p.get("template")),
        )
    if tool_name == "stage_client_changes":
        return op_assign_and_client_stage.stage_client_changes(
            storage, ctx, p["draft_id"], p.get("client_id") or p["client"],
            name=p.get("name"), delete=bool(p.get("delete", False)),
        )
    if tool_name == "add_leg":
        return op_leg_chain_order.add_leg(
            storage, ctx, p["draft_id"], p.get("template_id") or p["template"], p["leg_id"], p.get("position")
        )
    if tool_name == "remove_leg":
        return op_leg_chain_order.remove_leg(
            storage, ctx, p["draft_id"], p.get("template_id") or p["template"], p["leg_id"]
        )
    if tool_name == "move_leg":
        return op_leg_chain_order.move_leg(
            storage, ctx, p["draft_id"], p.get("template_id") or p["template"], p["leg_id"], p["to_index"]
        )
    if tool_name == "set_attribute":
        return op_leg_attributes_and_script.set_attribute(
            storage, ctx, p["draft_id"], p["leg_id"], p.get("attribute") or p["attr"],
            p.get("mode", p.get("value")), expected_revision=p.get("expected_revision"),
        )
    if tool_name == "set_error_script":
        return op_leg_attributes_and_script.set_error_script(
            storage, ctx, p["draft_id"], p["leg_id"], rules=p.get("rules"),
            preset=p.get("preset"), expected_revision=p.get("expected_revision"),
        )
    if tool_name == "validate":
        return op_validate_draft.validate_draft(storage, ctx, p["draft_id"])
    if tool_name == "simulate":
        return op_simulate_draft.simulate_route(storage, ctx, p.get("draft_id"), p["request_profile"])
    if tool_name == "diff":
        return op_diff_draft.diff_draft(storage, ctx, p["draft_id"])
    if tool_name == "commit":
        return op_commit_and_undo.commit_draft(
            storage, snapshot_store, ctx, p["draft_id"], p["base_version"],
            draft_revision=p.get("draft_revision"), summary=p.get("summary"),
        )
    if tool_name == "undo_version":
        return op_commit_and_undo.undo_version(storage, snapshot_store, ctx, p.get("target_version"))
    raise BadParamError(f"Tool không tồn tại: '{tool_name}'")
