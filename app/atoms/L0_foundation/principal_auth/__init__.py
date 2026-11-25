"""L0_foundation/principal_auth public exports."""
from __future__ import annotations

from app.atoms.L0_foundation.principal_rbac import (
    CSRF_REQUIRED_FOR_UI_ADMIN,
    PERMISSION_MATRIX,
    TOOL_PERMISSION_MAP,
    VALID_PRINCIPALS,
    ControlPlanePermissionError,
    InvocationContext,
    Permission,
    Principal,
    has_permission,
    require_draft_access,
    require_permission,
    require_tool_permission,
    requires_strict_draft_revision,
    validate_agent_id,
)

from .atom import (
    SseTicketError,
    SseTicketRecord,
    SseTicketStore,
    _hdr,
    build_ui_admin_context,
    is_loopback_client,
    require_daemon_token,
    verify_same_origin_csrf,
)

__all__ = [
    "Principal",
    "VALID_PRINCIPALS",
    "Permission",
    "PERMISSION_MATRIX",
    "CSRF_REQUIRED_FOR_UI_ADMIN",
    "TOOL_PERMISSION_MAP",
    "ControlPlanePermissionError",
    "SseTicketError",
    "InvocationContext",
    "has_permission",
    "require_permission",
    "require_tool_permission",
    "require_draft_access",
    "requires_strict_draft_revision",
    "validate_agent_id",
    "_hdr",
    "is_loopback_client",
    "verify_same_origin_csrf",
    "build_ui_admin_context",
    "require_daemon_token",
    "SseTicketRecord",
    "SseTicketStore",
]
