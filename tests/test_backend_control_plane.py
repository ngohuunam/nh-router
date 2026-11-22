"""Kiểm thử Wave 2: Control Plane 22 Tools, Phân quyền (BR-05) & Xung đột Revision (BR-06, BR-07)."""
from __future__ import annotations

import pytest

from app.core.auth_atoms.invocation_context import ControlPlanePermissionError, InvocationContext
from app.core.catalog_atoms.catalog_client_crud import create_client_direct, toggle_client_direct
from app.core.catalog_atoms.catalog_credential_crud import add_credential_direct, reveal_credential_secret
from app.core.catalog_atoms.catalog_leg_crud import create_leg_direct, delete_leg_direct, update_leg_direct
from app.core.catalog_atoms.catalog_provider_crud import create_provider_direct
from app.core.control_plane import dispatch_agent_tool
from app.core.draft_atoms.tool_schema_and_aliases import ConflictError, ValidationFailedError
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def _setup_sample_catalog(storage: StorageManager, store: SnapshotStore, ui_ctx: InvocationContext) -> None:
    create_provider_direct(storage, store, ui_ctx, {
        "id": "prov-a", "name": "Provider A", "prefix": "A",
        "base_url": "https://api.example.com", "protocol": "openai",
        "auth_mode": "api_key", "billing_mode": "topup",
    })
    for lid in ("A-1", "A-2"):
        create_leg_direct(storage, store, ui_ctx, {
            "id": lid, "provider_id": "prov-a", "model_id": f"model-{lid}",
            "catalog_capabilities": {
                "TEXT": {"supported": True, "mode": "allow"},
                "TOOL": {"supported": True, "mode": "allow"},
                "VISION": {"supported": True, "mode": "allow"},
                "IMAGE": {"supported": False, "mode": "block"},
                "VIDEO": {"supported": False, "mode": "block"},
            },
        })
        add_credential_direct(storage, store, ui_ctx, lid, "api_key", "k1", f"sk-key-{lid}-1234")


def test_skill_workflow_commit_undo_and_permission_matrix() -> None:
    storage = StorageManager(":memory:")
    store = SnapshotStore()
    store.rebuild_from_storage(storage)
    ui_ctx = InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)
    _setup_sample_catalog(storage, store, ui_ctx)

    # Tạo client Cline dùng template Chuẩn (cần thêm leg vào Chuẩn trước)
    st0 = dispatch_agent_tool(storage, store, ui_ctx, "get_route_state")
    d0 = dispatch_agent_tool(storage, store, ui_ctx, "create_draft", {"base_version": st0["version"]})
    dispatch_agent_tool(storage, store, ui_ctx, "add_leg", {"draft_id": d0["draft_id"], "template_id": "tpl-chuan", "leg_id": "A-1"})
    dispatch_agent_tool(storage, store, ui_ctx, "add_leg", {"draft_id": d0["draft_id"], "template_id": "tpl-chuan", "leg_id": "A-2"})
    dispatch_agent_tool(storage, store, ui_ctx, "commit", {"draft_id": d0["draft_id"], "base_version": st0["version"]})

    cline = create_client_direct(storage, store, ui_ctx, "Cline", "tpl-chuan")

    # Agent workflow (SKILL.md §6): clone -> remove_leg -> set_attribute -> set_error_script -> assign -> validate -> simulate -> commit
    agent_ctx = InvocationContext(principal="external_agent", actor_id="agent:claude")
    st1 = dispatch_agent_tool(storage, store, agent_ctx, "get_route_state")
    d1 = dispatch_agent_tool(storage, store, agent_ctx, "create_draft", {"base_version": st1["version"]})
    cloned = dispatch_agent_tool(storage, store, agent_ctx, "clone_template", {"draft_id": d1["draft_id"], "from_template": "Chuẩn", "name": "Tiết kiệm"})
    t_id = cloned["template"]["id"]
    dispatch_agent_tool(storage, store, agent_ctx, "remove_leg", {"draft_id": d1["draft_id"], "template_id": t_id, "leg_id": "A-1"})
    dispatch_agent_tool(storage, store, agent_ctx, "set_attribute", {"draft_id": d1["draft_id"], "leg_id": "A-2", "attribute": "TEXT", "mode": "block"})
    dispatch_agent_tool(storage, store, agent_ctx, "set_error_script", {"draft_id": d1["draft_id"], "leg_id": "A-2", "rules": [{"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"}]})
    dispatch_agent_tool(storage, store, agent_ctx, "assign_template", {"draft_id": d1["draft_id"], "client": cline["id"], "type": "TEXT_TOOL", "template_id": t_id})
    val = dispatch_agent_tool(storage, store, agent_ctx, "validate", {"draft_id": d1["draft_id"]})
    assert val["valid"] is True

    sim_vis = dispatch_agent_tool(storage, store, agent_ctx, "simulate", {"draft_id": d1["draft_id"], "request_profile": {"template_id": t_id, "type": "VISION"}})
    assert sim_vis["final_status"] == 200
    diff = dispatch_agent_tool(storage, store, agent_ctx, "diff", {"draft_id": d1["draft_id"]})
    assert diff["changes_count"] == 5

    # BR-05: internal_assistant (⌘K) BỊ CẤM CỨNG gọi commit và reveal_key
    assist_ctx = InvocationContext(principal="internal_assistant", actor_id="assistant:cmdk")
    with pytest.raises(ControlPlanePermissionError):
        dispatch_agent_tool(storage, store, assist_ctx, "commit", {"draft_id": d1["draft_id"], "base_version": st1["version"]})
    with pytest.raises(ControlPlanePermissionError):
        reveal_credential_secret(storage, assist_ctx, "cred-any", confirmed=True)

    # Agent commit thành công -> v3
    com = dispatch_agent_tool(storage, store, agent_ctx, "commit", {"draft_id": d1["draft_id"], "base_version": st1["version"]})
    assert com["version"] == 3

    # BR-06: Commit lại bằng base_version cũ -> 409 Conflict
    d_stale = dispatch_agent_tool(storage, store, agent_ctx, "create_draft", {"base_version": 3})
    with pytest.raises(ConflictError):
        dispatch_agent_tool(storage, store, agent_ctx, "commit", {"draft_id": d_stale["draft_id"], "base_version": 2})

    # BI-03: undo_version tạo version mới v4
    undone = dispatch_agent_tool(storage, store, ui_ctx, "undo_version", {"target_version": 2})
    assert undone["version"] == 4
    storage.close()


def test_direct_save_conflict_and_locks() -> None:
    storage = StorageManager(":memory:")
    store = SnapshotStore()
    store.rebuild_from_storage(storage)
    ui_ctx = InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)
    _setup_sample_catalog(storage, store, ui_ctx)

    # Mở draft sửa A-1, sau đó sửa trực tiếp A-1 ở catalog -> commit phải bị chặn (BR-07)
    d = dispatch_agent_tool(storage, store, ui_ctx, "create_draft", {"base_version": 1})
    dispatch_agent_tool(storage, store, ui_ctx, "add_leg", {"draft_id": d["draft_id"], "template_id": "tpl-chuan", "leg_id": "A-1"})
    dispatch_agent_tool(storage, store, ui_ctx, "set_attribute", {"draft_id": d["draft_id"], "leg_id": "A-1", "attribute": "max_context", "mode": 64000})

    # Xóa leg đang nằm trong open draft -> bị khóa 409
    with pytest.raises(ConflictError):
        delete_leg_direct(storage, store, ui_ctx, "A-1")

    # Sửa trực tiếp ở Providers & Keys làm tăng entity_revision -> commit draft cũ fail validation
    update_leg_direct(storage, store, ui_ctx, "A-1", {"allow_context_up_to": 32000})
    with pytest.raises(ValidationFailedError):
        dispatch_agent_tool(storage, store, ui_ctx, "commit", {"draft_id": d["draft_id"], "base_version": 1})

    # Client tắt -> khóa sửa gán
    cli = create_client_direct(storage, store, ui_ctx, "Cursor", "tpl-chuan")
    toggle_client_direct(storage, store, ui_ctx, cli["id"])
    with pytest.raises(ConflictError):
        dispatch_agent_tool(storage, store, ui_ctx, "assign_template", {"draft_id": d["draft_id"], "client": cli["id"], "type": "VISION", "template_id": "tpl-chuan"})

    # set_attribute hỗ trợ enabled + simulate hỗ trợ client_name
    d_en = dispatch_agent_tool(storage, store, ui_ctx, "create_draft", {"base_version": 1})
    dispatch_agent_tool(storage, store, ui_ctx, "add_leg", {"draft_id": d_en["draft_id"], "template_id": "tpl-chuan", "leg_id": "A-1"})
    dispatch_agent_tool(storage, store, ui_ctx, "set_attribute", {"draft_id": d_en["draft_id"], "leg_id": "A-1", "attribute": "enabled", "mode": False})
    sim_cn = dispatch_agent_tool(storage, store, ui_ctx, "simulate", {"draft_id": d_en["draft_id"], "request_profile": {"client_name": "Cursor", "request_type": "TEXT_TOOL"}})
    assert sim_cn["outcome_category"] == "client_disabled"
    storage.close()
