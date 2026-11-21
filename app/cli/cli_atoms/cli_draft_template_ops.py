"""[ATOM] cli/cli_atoms/cli_draft_template_ops — Lệnh CLI tạo/hủy draft & quản lý template trong nháp.
CLI: nhctl draft create|discard|create-template|clone-template|rename-template|reorder-templates|delete-template | Tool: create_draft, discard_draft, create_template, clone_template, rename_template, reorder_templates, delete_template | Spec: SKILL.md §2.2
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.control_plane import dispatch_agent_tool
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def register_draft_subparser(subparsers: Any) -> Any:
    """Tìm hoặc tạo subparser `draft` dùng chung giữa 3 atom draft CLI."""
    choices = getattr(subparsers, "choices", {})
    if "draft" in choices:
        return choices["draft"]._subparsers._group_actions[0]
    p_draft = subparsers.add_parser("draft", help="Thao tác bản nháp định tuyến")
    return p_draft.add_subparsers(dest="subcmd")


def register_commands(subparsers: Any) -> None:
    d_sub = register_draft_subparser(subparsers)

    p_create = d_sub.add_parser("create")
    p_create.add_argument("--base-version", type=int, default=None)
    def _h_create(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        res = dispatch_agent_tool(st, ss, ctx, "create_draft", {"base_version": ns.base_version})
        res["next_suggested_commands"] = [
            f"nhctl draft validate --draft {res['draft_id']} --json",
            f"nhctl draft diff --draft {res['draft_id']} --json",
        ]
        return res
    p_create.set_defaults(cmd_name="draft.create", handler=_h_create)

    p_disc = d_sub.add_parser("discard")
    p_disc.add_argument("--draft", required=True)
    p_disc.set_defaults(cmd_name="draft.discard", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "discard_draft", {"draft_id": ns.draft}))

    p_ctpl = d_sub.add_parser("create-template")
    p_ctpl.add_argument("--draft", required=True)
    p_ctpl.add_argument("--name", required=True)
    p_ctpl.set_defaults(cmd_name="draft.create_template", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "create_template", {"draft_id": ns.draft, "name": ns.name}))

    p_clone = d_sub.add_parser("clone-template")
    p_clone.add_argument("--draft", required=True)
    p_clone.add_argument("--from", dest="src", required=True)
    p_clone.add_argument("--name", required=True)
    p_clone.set_defaults(cmd_name="draft.clone_template", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "clone_template", {"draft_id": ns.draft, "from_template": ns.src, "name": ns.name}))

    p_ren = d_sub.add_parser("rename-template")
    p_ren.add_argument("--draft", required=True)
    p_ren.add_argument("--template", required=True)
    p_ren.add_argument("--name", required=True)
    p_ren.set_defaults(cmd_name="draft.rename_template", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "rename_template", {"draft_id": ns.draft, "template_id": ns.template, "name": ns.name}))

    p_reord = d_sub.add_parser("reorder-templates")
    p_reord.add_argument("--draft", required=True)
    p_reord.add_argument("--ids", required=True, help="Danh sách template_id cách nhau bằng dấu phẩy")
    p_reord.set_defaults(cmd_name="draft.reorder_templates", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "reorder_templates", {"draft_id": ns.draft, "template_ids": [x.strip() for x in ns.ids.split(",") if x.strip()]}))

    p_del = d_sub.add_parser("delete-template")
    p_del.add_argument("--draft", required=True)
    p_del.add_argument("--template", required=True)
    p_del.set_defaults(cmd_name="draft.delete_template", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "delete_template", {"draft_id": ns.draft, "template_id": ns.template}))
