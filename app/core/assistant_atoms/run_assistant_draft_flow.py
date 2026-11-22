"""[ATOM] Thực thi luồng hộp lệnh ⌘K (`internal_assistant`): chỉ đọc state hoặc tạo draft + diff (BR-01).
CLI: nhctl ask "<prompt>" --json | Tool: N/A | Spec: UI-SPEC.md §16, BACKEND-PLAN.md §9
Tx: none (delegates to control_plane) | Inputs: storage, snapshot_store, prompt -> Outputs: dict result
"""

from __future__ import annotations

from typing import Any

from app.core.assistant_atoms.parse_vietnamese_command import parse_vietnamese_command
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.control_plane import dispatch_agent_tool
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def handle_natural_command(
    storage: StorageManager,
    snapshot_store: SnapshotStore,
    prompt: str,
) -> dict[str, Any]:
    """Xử lý câu lệnh tự nhiên bằng principal `internal_assistant` (chỉ thao tác nháp, không tự commit)."""
    ctx = InvocationContext(principal="internal_assistant", actor_id="assistant", csrf_verified=True)
    state_info = dispatch_agent_tool(storage, snapshot_store, ctx, "get_route_state", {})
    catalog = dispatch_agent_tool(storage, snapshot_store, ctx, "list_catalog", {})

    parsed = parse_vietnamese_command(
        prompt,
        legs=catalog.get("legs") or [],
        templates=state_info.get("templates") or [],
        clients=state_info.get("clients") or [],
    )
    kind = parsed["kind"]
    if kind == "query_answer":
        tpls = state_info.get("templates") or []
        ver = state_info.get("current_version") or state_info.get("version") or 1
        return {
            "kind": "query_answer",
            "message": f"Phiên bản v{ver} đang hoạt động với {len(tpls)} mẫu và {len(catalog.get('legs') or [])} leg.",
            "state_summary": {
                "current_version": ver,
                "template_count": len(tpls),
                "leg_count": len(catalog.get("legs") or []),
                "client_count": len(state_info.get("clients") or []),
            },
        }

    if kind == "clarification":
        return {
            "kind": "clarification",
            "message": parsed.get("message") or "Vui lòng chọn rõ thao tác bạn muốn thực hiện:",
            "options": parsed.get("options") or [],
        }

    draft = dispatch_agent_tool(storage, snapshot_store, ctx, "create_draft", {})
    draft_id = draft["draft_id"]
    args = dict(parsed["args"])
    args["draft_id"] = draft_id
    dispatch_agent_tool(storage, snapshot_store, ctx, parsed["tool"], args)
    validation = dispatch_agent_tool(storage, snapshot_store, ctx, "validate", {"draft_id": draft_id})
    diff = dispatch_agent_tool(storage, snapshot_store, ctx, "diff", {"draft_id": draft_id})
    return {
        "kind": "draft_proposal",
        "message": parsed["summary"],
        "draft_id": draft_id,
        "base_version": draft["base_version"],
        "validation": validation,
        "diff": diff,
    }
