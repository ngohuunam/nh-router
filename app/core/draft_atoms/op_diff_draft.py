"""[ATOM] core/draft_atoms/op_diff_draft — Sinh tóm tắt khác biệt bằng câu chữ & cờ is_destructive.
CLI: nhctl draft diff | Tool: diff | Spec: SKILL.md §2.3, §5
Tx: none | Inputs: (StorageManager, InvocationContext, draft_id) -> Outputs: dict"""
from __future__ import annotations

from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.db.storage import StorageManager


def diff_draft(storage: StorageManager, ctx: InvocationContext, draft_id: str) -> dict[str, Any]:
    """Tạo diff đọc được cho UI, CLI và AI Command Card."""
    require_permission(ctx, "diff")
    with storage.read_conn() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)

    ops = draft["ops"]
    state = draft["state"]
    summary_lines: list[str] = []
    affected_templates: set[str] = set()
    affected_clients: set[str] = set()
    is_destructive = bool(state.get("deleted_client_ids"))

    for op in ops:
        tool = op.get("tool", "")
        if tool == "create_template":
            summary_lines.append(f"Tạo template mới '{op['name']}'")
            affected_templates.add(op["template_id"])
        elif tool == "clone_template":
            summary_lines.append(f"Nhân bản template '{op['name']}' từ '{op['from']}'")
            affected_templates.add(op["template_id"])
        elif tool == "rename_template":
            summary_lines.append(f"Đổi tên template '{op['old_name']}' → '{op['name']}'")
            affected_templates.add(op["template_id"])
        elif tool == "delete_template":
            summary_lines.append(f"Xóa template '{op['name']}'")
            is_destructive = True
        elif tool == "assign_template":
            summary_lines.append(f"Gán {op['client_name']}.{op['request_type']} → {op['template_id'] or 'ngắt nối'}")
            affected_clients.add(op["client_id"])
        elif tool == "add_leg":
            summary_lines.append(f"Thêm leg '{op['leg_id']}' vào template '{op['template_id']}' (vị trí {op['position']})")
            affected_templates.add(op["template_id"])
        elif tool == "remove_leg":
            summary_lines.append(f"Gỡ leg '{op['leg_id']}' khỏi template '{op['template_id']}'")
            affected_templates.add(op["template_id"])
            tpl = next((t for t in state["templates"] if t["id"] == op["template_id"]), None)
            if tpl and len(tpl["leg_ids"]) == 0:
                is_destructive = True
        elif tool == "move_leg":
            summary_lines.append(f"Đổi vị trí leg '{op['leg_id']}' trong '{op['template_id']}' → {op['to_index']}")
            affected_templates.add(op["template_id"])
        elif tool == "set_attribute":
            summary_lines.append(f"Sửa thuộc tính '{op['attribute']}' của leg '{op['leg_id']}' → {op['mode']}")
        elif tool == "set_error_script":
            summary_lines.append(f"Cập nhật kịch bản lỗi của leg '{op['leg_id']}' ({op['preset']})")
        elif tool == "stage_client_changes":
            if op.get("delete"):
                summary_lines.append(f"Xóa client '{op['client_id']}'")
                is_destructive = True
            else:
                summary_lines.append(f"Đổi tên client '{op['client_id']}' → '{op.get('name')}'")
            affected_clients.add(op["client_id"])

    return {
        "draft_id": draft_id,
        "base_version": draft["base_version"],
        "draft_revision": draft["draft_revision"],
        "changes_count": len(ops),
        "summary_lines": summary_lines,
        "affected_templates": sorted(affected_templates),
        "affected_clients": sorted(affected_clients),
        "is_destructive": is_destructive,
    }
