"""[ATOM] cli/cli_atoms/cli_draft_leg_and_assign_ops — Lệnh CLI gán ô, thêm/gỡ/dời leg & sửa cổng/script.
CLI: nhctl draft assign-template|stage-client|add-leg|remove-leg|move-leg|set-attribute|set-error-script | Tool: assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script | Spec: SKILL.md §2.2
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

import json
from typing import Any

from app.cli.cli_atoms.cli_draft_template_ops import register_draft_subparser
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.control_plane import dispatch_agent_tool
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def _parse_cli_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except Exception:
        return raw


def register_commands(subparsers: Any) -> None:
    d_sub = register_draft_subparser(subparsers)

    p_assign = d_sub.add_parser("assign-template")
    p_assign.add_argument("--draft", required=True)
    p_assign.add_argument("--client", required=True)
    p_assign.add_argument("--type", dest="req_type", required=True)
    p_assign.add_argument("--template", default=None)
    p_assign.set_defaults(cmd_name="draft.assign_template", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "assign_template", {"draft_id": ns.draft, "client": ns.client, "request_type": ns.req_type, "template_id": None if ns.template in (None, "null", "") else ns.template}))

    p_stage = d_sub.add_parser("stage-client")
    p_stage.add_argument("--draft", required=True)
    p_stage.add_argument("--client", required=True)
    p_stage.add_argument("--name", default=None)
    p_stage.add_argument("--delete", action="store_true")
    p_stage.set_defaults(cmd_name="draft.stage_client_changes", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "stage_client_changes", {"draft_id": ns.draft, "client_id": ns.client, "name": ns.name, "delete": ns.delete}))

    p_add = d_sub.add_parser("add-leg")
    p_add.add_argument("--draft", required=True)
    p_add.add_argument("--template", required=True)
    p_add.add_argument("--leg", required=True)
    p_add.add_argument("--pos", type=int, default=None)
    p_add.set_defaults(cmd_name="draft.add_leg", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "add_leg", {"draft_id": ns.draft, "template_id": ns.template, "leg_id": ns.leg, "position": ns.pos}))

    p_rem = d_sub.add_parser("remove-leg")
    p_rem.add_argument("--draft", required=True)
    p_rem.add_argument("--template", required=True)
    p_rem.add_argument("--leg", required=True)
    p_rem.set_defaults(cmd_name="draft.remove_leg", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "remove_leg", {"draft_id": ns.draft, "template_id": ns.template, "leg_id": ns.leg}))

    p_mov = d_sub.add_parser("move-leg")
    p_mov.add_argument("--draft", required=True)
    p_mov.add_argument("--template", required=True)
    p_mov.add_argument("--leg", required=True)
    p_mov.add_argument("--to-index", type=int, required=True)
    p_mov.set_defaults(cmd_name="draft.move_leg", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "move_leg", {"draft_id": ns.draft, "template_id": ns.template, "leg_id": ns.leg, "to_index": ns.to_index}))

    p_attr = d_sub.add_parser("set-attribute")
    p_attr.add_argument("--draft", required=True)
    p_attr.add_argument("--leg", required=True)
    p_attr.add_argument("--attr", required=True)
    p_attr.add_argument("--mode", "--value", dest="mode", required=True)
    p_attr.add_argument("--expected-revision", type=int, default=None)
    p_attr.set_defaults(cmd_name="draft.set_attribute", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "set_attribute", {"draft_id": ns.draft, "leg_id": ns.leg, "attribute": ns.attr, "mode": _parse_cli_value(ns.mode), "expected_revision": ns.expected_revision}))

    p_err = d_sub.add_parser("set-error-script")
    p_err.add_argument("--draft", required=True)
    p_err.add_argument("--leg", required=True)
    p_err.add_argument("--preset", default=None)
    p_err.add_argument("--rules", default=None)
    p_err.add_argument("--expected-revision", type=int, default=None)
    p_err.set_defaults(cmd_name="draft.set_error_script", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "set_error_script", {"draft_id": ns.draft, "leg_id": ns.leg, "preset": ns.preset, "rules": _parse_cli_value(ns.rules) if ns.rules else None, "expected_revision": ns.expected_revision}))
