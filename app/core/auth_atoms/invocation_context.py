"""[ATOM] core/auth_atoms/invocation_context — Định nghĩa 4 Principal & ma trận phân quyền deny-by-default.
CLI: internal (via CLI / API / Assistant) | Tool: none | Spec: BACKEND-PLAN.md §2.1 (BR-01, BR-05)
Tx: none | Inputs: (InvocationContext, action) -> Outputs: None | PermissionError"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PrincipalType = Literal["proxy_client", "ui_admin", "external_agent", "internal_assistant"]


@dataclass(frozen=True)
class InvocationContext:
    """Ngữ cảnh định danh người gọi Control Plane / Data Plane."""

    principal: PrincipalType
    actor_id: str
    csrf_verified: bool = False


class ControlPlanePermissionError(PermissionError):
    """Lỗi vi phạm ma trận phân quyền (HTTP 403 / CLI exit 6)."""


_ASSISTANT_ALLOWLIST = frozenset(
    {
        "get_route_state", "list_catalog", "get_leg_stats",
        "create_draft", "discard_draft", "create_template", "clone_template",
        "rename_template", "reorder_templates", "delete_template",
        "assign_template", "stage_client_changes", "add_leg", "remove_leg",
        "move_leg", "set_attribute", "set_error_script",
        "validate", "simulate", "diff",
    }
)

_EXTERNAL_AGENT_ALLOWLIST = _ASSISTANT_ALLOWLIST | frozenset({"commit"})

_UI_ADMIN_ALLOWLIST = _EXTERNAL_AGENT_ALLOWLIST | frozenset(
    {
        "undo_version", "catalog_mutate", "reveal_key", "view_clients_with_tokens",
        "logs_read", "logs_tag", "logs_export", "dashboard_read",
    }
)


def require_permission(ctx: InvocationContext, action: str, require_csrf_for_ui: bool = False) -> None:
    """Kiểm tra quyền deny-by-default theo ma trận BR-01 & BR-05."""
    if ctx.principal == "proxy_client":
        raise ControlPlanePermissionError(f"Principal 'proxy_client' bị cấm gọi '{action}'")

    if ctx.principal == "internal_assistant":
        if action not in _ASSISTANT_ALLOWLIST:
            raise ControlPlanePermissionError(
                f"Hộp lệnh ⌘K (internal_assistant) chỉ được thao tác nháp; bị cấm gọi '{action}'"
            )
        return

    if ctx.principal == "external_agent":
        if action not in _EXTERNAL_AGENT_ALLOWLIST:
            raise ControlPlanePermissionError(f"External agent không có quyền '{action}'")
        return

    if ctx.principal == "ui_admin":
        if action not in _UI_ADMIN_ALLOWLIST:
            raise ControlPlanePermissionError(f"Hành động '{action}' không hợp lệ")
        if require_csrf_for_ui and not ctx.csrf_verified:
            raise ControlPlanePermissionError("Thiếu xác thực Same-Origin/CSRF cho thao tác ghi")
        return

    raise ControlPlanePermissionError(f"Principal không hợp lệ: {ctx.principal}")
