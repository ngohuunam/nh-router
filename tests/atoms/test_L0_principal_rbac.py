"""Unit tests for L0_foundation/principal_rbac."""
from __future__ import annotations

import pytest

from app.atoms.L0_foundation.principal_rbac import (
    ControlPlanePermissionError,
    InvocationContext,
    Permission,
    has_permission,
    require_draft_access,
    require_permission,
    require_tool_permission,
    requires_strict_draft_revision,
    validate_agent_id,
)


def test_rbac_matrix_and_tool_permission_deny_by_default() -> None:
    with pytest.raises(ValueError):
        InvocationContext("ui_admin", "   ")

    proxy_ctx = InvocationContext("proxy_client", "cli:1")
    assert has_permission(proxy_ctx, Permission.PROXY_INVOKE) is True
    assert has_permission(proxy_ctx, Permission.STATE_READ) is False

    ui_ro = InvocationContext("ui_admin", "ui:local", csrf_verified=False)
    assert has_permission(ui_ro, Permission.STATE_READ) is True
    assert has_permission(ui_ro, Permission.DRAFT_COMMIT) is False

    with pytest.raises(ControlPlanePermissionError):
        require_tool_permission(ui_ro, "unknown_tool")
    with pytest.raises(ControlPlanePermissionError):
        require_permission(InvocationContext("internal_assistant", "assistant:cmdk"), Permission.DRAFT_COMMIT)


def test_draft_ownership_and_strict_revision_rules() -> None:
    ui_ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    agent_ctx = InvocationContext("external_agent", "agent:claude", csrf_verified=False)

    assert requires_strict_draft_revision(ui_ctx) is False
    assert requires_strict_draft_revision(agent_ctx) is True

    require_draft_access(ui_ctx, "assistant:cmdk", mutate=True)
    with pytest.raises(ControlPlanePermissionError):
        require_draft_access(agent_ctx, "assistant:cmdk", mutate=True)
    require_draft_access(agent_ctx, "agent:claude", mutate=True)


def test_m7_r2_actor_id_and_validate_agent_id_boundaries() -> None:
    for bad_actor in ("bot\r\n", "bot\x00", "bot\x7f", "a" * 129):
        with pytest.raises(ValueError):
            InvocationContext("external_agent", bad_actor)

    assert validate_agent_id({}) == "agent:http"
    assert validate_agent_id({"X-Agent-Id": "agent:cursor"}) == "agent:cursor"
    for bad_hdrs in (
        {"X-Agent-Id": "   "},
        {"X-Agent-Id": "bot\r\n"},
        {"X-Agent-Id": "bot\x00"},
        {"X-Agent-Id": "café"},
        {"X-Agent-Id": "x" * 129},
        [("X-Agent-Id", "a1"), ("X-Agent-Id", "a2")],
    ):
        hdrs = type("Multi", (), {"multi_items": lambda self, items=bad_hdrs: items})() if isinstance(bad_hdrs, list) else bad_hdrs
        with pytest.raises(ValueError):
            validate_agent_id(hdrs)
    with pytest.raises(ControlPlanePermissionError):
        validate_agent_id({"X-Agent-Id": "ui:admin"})
