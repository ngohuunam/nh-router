"""[ATOM] cli/cli_atoms/cli_draft_verify_and_commit — Validate, simulate, diff, commit, 1-shot apply & version undo.
CLI: nhctl draft validate|simulate|diff|commit|apply | nhctl version list|undo | Tool: validate, simulate, diff, commit, undo_version | Spec: SKILL.md §2.3
Tx: none | Inputs: (Namespace, StorageManager, SnapshotStore, InvocationContext) -> Outputs: dict"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.cli.cli_atoms.cli_draft_template_ops import register_draft_subparser
from app.cli.cli_atoms.cli_state_and_schema import notify_daemon_reload_if_running
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.control_plane import dispatch_agent_tool
from app.core.draft_atoms.tool_schema_and_aliases import BadParamError, ValidationFailedError
from app.db.db_atoms.repo_drafts_and_versions import list_routing_versions
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def _run_validate(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    res = dispatch_agent_tool(st, ss, ctx, "validate", {"draft_id": ns.draft})
    if not res["valid"]:
        raise ValidationFailedError(res["errors"], res["warnings"])
    res["next_suggested_commands"] = [f"nhctl draft diff --draft {ns.draft} --json"]
    return res


def _run_commit(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    res = dispatch_agent_tool(
        st, ss, ctx, "commit",
        {"draft_id": ns.draft, "base_version": ns.base_version, "draft_revision": ns.draft_revision, "summary": ns.summary},
    )
    notify_daemon_reload_if_running(st)
    return res


def _run_apply_batch(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    raw = Path(ns.file).read_text(encoding="utf-8") if ns.file else ns.ops_json
    if not raw:
        raise BadParamError("Cần truyền -f <file.json> hoặc --ops-json")
    plan = json.loads(raw)
    ops = plan.get("ops") if isinstance(plan, dict) else plan
    state_before = dispatch_agent_tool(st, ss, ctx, "get_route_state", {})
    base_ver = plan.get("base_version", state_before["version"]) if isinstance(plan, dict) else state_before["version"]
    drf = dispatch_agent_tool(st, ss, ctx, "create_draft", {"base_version": base_ver})
    draft_id = drf["draft_id"]
    draft_rev = drf["draft_revision"]
    for step in ops:
        args = {**step.get("args", {}), "draft_id": draft_id}
        out = dispatch_agent_tool(st, ss, ctx, step["tool"], args)
        draft_rev = out.get("draft_revision", draft_rev)
    val = dispatch_agent_tool(st, ss, ctx, "validate", {"draft_id": draft_id})
    if not val["valid"]:
        raise ValidationFailedError(val["errors"], val["warnings"])
    diff = dispatch_agent_tool(st, ss, ctx, "diff", {"draft_id": draft_id})
    sims = [
        dispatch_agent_tool(st, ss, ctx, "simulate", {"draft_id": draft_id, "request_profile": prof})
        for prof in (plan.get("simulate", []) if isinstance(plan, dict) else [])
    ]
    if ns.commit:
        committed = dispatch_agent_tool(st, ss, ctx, "commit", {"draft_id": draft_id, "base_version": base_ver, "draft_revision": draft_rev})
        notify_daemon_reload_if_running(st)
        return {"draft_id": draft_id, "committed": True, "version": committed["version"], "diff": diff, "simulations": sims}
    return {
        "draft_id": draft_id, "draft_revision": draft_rev, "committed": False, "diff": diff, "simulations": sims,
        "next_suggested_commands": [f"nhctl draft commit --draft {draft_id} --base-version {base_ver} --draft-revision {draft_rev} --json"],
    }


def _run_undo(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
    res = dispatch_agent_tool(st, ss, ctx, "undo_version", {"target_version": ns.to})
    notify_daemon_reload_if_running(st)
    return res


def register_commands(subparsers: Any) -> None:
    d_sub = register_draft_subparser(subparsers)
    p_val = d_sub.add_parser("validate")
    p_val.add_argument("--draft", required=True)
    p_val.set_defaults(cmd_name="draft.validate", handler=_run_validate)

    p_sim = d_sub.add_parser("simulate")
    p_sim.add_argument("--draft", default=None)
    p_sim.add_argument("--profile", default=None)
    p_sim.add_argument("--client", default=None)
    p_sim.add_argument("--template", default=None)
    p_sim.add_argument("--type", dest="req_type", default="TEXT_TOOL")
    def _h_sim(ns: Any, st: StorageManager, ss: SnapshotStore, ctx: InvocationContext) -> dict[str, Any]:
        prof = json.loads(ns.profile) if ns.profile else {"client_id": ns.client, "template_id": ns.template, "request_type": ns.req_type}
        return dispatch_agent_tool(st, ss, ctx, "simulate", {"draft_id": ns.draft, "request_profile": prof})
    p_sim.set_defaults(cmd_name="draft.simulate", handler=_h_sim)

    p_diff = d_sub.add_parser("diff")
    p_diff.add_argument("--draft", required=True)
    p_diff.set_defaults(cmd_name="draft.diff", handler=lambda ns, st, ss, ctx: dispatch_agent_tool(st, ss, ctx, "diff", {"draft_id": ns.draft}))

    p_com = d_sub.add_parser("commit")
    p_com.add_argument("--draft", required=True)
    p_com.add_argument("--base-version", type=int, required=True)
    p_com.add_argument("--draft-revision", type=int, default=None)
    p_com.add_argument("--summary", default=None)
    p_com.set_defaults(cmd_name="draft.commit", handler=_run_commit)

    p_app = d_sub.add_parser("apply")
    p_app.add_argument("-f", "--file", default=None)
    p_app.add_argument("--ops-json", default=None)
    p_app.add_argument("--commit", action="store_true")
    p_app.set_defaults(cmd_name="draft.apply", handler=_run_apply_batch)

    p_ver = subparsers.add_parser("version", help="Xem lịch sử & hoàn tác phiên bản")
    v_sub = p_ver.add_subparsers(dest="subcmd")
    p_vlist = v_sub.add_parser("list")
    p_vlist.set_defaults(cmd_name="version.list", handler=lambda ns, st, ss, ctx: {"versions": list_routing_versions(st._open_conn() if st.db_path == ":memory:" else st.read_conn().__enter__())})
    p_vundo = v_sub.add_parser("undo")
    p_vundo.add_argument("--to", type=int, default=None)
    p_vundo.set_defaults(cmd_name="version.undo", handler=_run_undo)
