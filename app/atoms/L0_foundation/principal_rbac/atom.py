"""[ATOM] L0_foundation/principal_rbac — 4-principal RBAC matrix, tool permission mapping, and draft access policy
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: InvocationContext, Permission, tool_name -> Outputs: bool | None
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Literal

Principal = Literal["proxy_client", "ui_admin", "external_agent", "internal_assistant"]
VALID_PRINCIPALS: frozenset[str] = frozenset({"proxy_client", "ui_admin", "external_agent", "internal_assistant"})
_RESERVED_AGENT_PFX = ("ui:", "assistant:", "cli:", "client:", "daemon:", "system:")
_RESERVED_AGENT_NAMES = frozenset({"ui_admin", "internal_assistant", "proxy_client"})


class Permission(str, Enum):
    PROXY_INVOKE = "proxy:invoke"
    PROXY_INVOKE_INTERNAL = "proxy:invoke_internal"
    STATE_READ = "state:read"
    CATALOG_READ = "catalog:read"
    LEG_STATS_READ = "leg_stats:read"
    DASHBOARD_READ = "dashboard:read"
    LOGS_READ = "logs:read"
    LOGS_EXPORT = "logs:export"
    LOGS_TAG = "logs:tag"
    CLIENTS_READ_MASKED = "clients:read_masked"
    CLIENTS_READ_TOKENS = "clients:read_tokens"
    DRAFT_READ = "draft:read"
    DRAFT_WRITE = "draft:write"
    DRAFT_COMMIT = "draft:commit"
    VERSION_UNDO = "version:undo"
    CATALOG_MUTATE = "catalog:mutate"
    CLIENT_MUTATE = "client:mutate"
    KEY_REVEAL = "key:reveal"
    SSE_TICKET = "sse:ticket"
    SSE_STREAM = "sse:stream"
    ASSISTANT_ASK = "assistant:ask"
    DAEMON_RELOAD = "daemon:reload"


_COMMON_READS = {
    Permission.STATE_READ,
    Permission.CATALOG_READ,
    Permission.LEG_STATS_READ,
    Permission.DASHBOARD_READ,
    Permission.LOGS_READ,
    Permission.CLIENTS_READ_MASKED,
    Permission.DRAFT_READ,
    Permission.DRAFT_WRITE,
    Permission.ASSISTANT_ASK,
}

PERMISSION_MATRIX: dict[str, frozenset[Permission]] = {
    "proxy_client": frozenset({Permission.PROXY_INVOKE}),
    "internal_assistant": frozenset({Permission.PROXY_INVOKE_INTERNAL, *_COMMON_READS}),
    "external_agent": frozenset(
        {
            *_COMMON_READS,
            Permission.LOGS_EXPORT,
            Permission.DRAFT_COMMIT,
            Permission.VERSION_UNDO,
            Permission.SSE_TICKET,
            Permission.SSE_STREAM,
        }
    ),
    "ui_admin": frozenset(
        {
            *_COMMON_READS,
            Permission.LOGS_EXPORT,
            Permission.LOGS_TAG,
            Permission.CLIENTS_READ_TOKENS,
            Permission.DRAFT_COMMIT,
            Permission.VERSION_UNDO,
            Permission.CATALOG_MUTATE,
            Permission.CLIENT_MUTATE,
            Permission.KEY_REVEAL,
            Permission.SSE_TICKET,
            Permission.SSE_STREAM,
        }
    ),
}

CSRF_REQUIRED_FOR_UI_ADMIN: frozenset[Permission] = frozenset(
    {
        Permission.LOGS_TAG,
        Permission.DRAFT_WRITE,
        Permission.DRAFT_COMMIT,
        Permission.VERSION_UNDO,
        Permission.CATALOG_MUTATE,
        Permission.CLIENT_MUTATE,
        Permission.KEY_REVEAL,
        Permission.SSE_TICKET,
        Permission.ASSISTANT_ASK,
    }
)

_DRAFT_WRITE_TOOLS = (
    "create_draft",
    "create_template",
    "clone_template",
    "rename_template",
    "reorder_templates",
    "delete_template",
    "assign_template",
    "set_route_policy",
    "stage_client_changes",
    "add_leg",
    "remove_leg",
    "move_leg",
    "set_attribute",
    "set_error_script",
    "discard_draft",
)

TOOL_PERMISSION_MAP: dict[str, Permission] = {
    "get_route_state": Permission.STATE_READ,
    "list_catalog": Permission.CATALOG_READ,
    "get_leg_stats": Permission.LEG_STATS_READ,
    "validate": Permission.DRAFT_READ,
    "simulate": Permission.DRAFT_READ,
    "diff": Permission.DRAFT_READ,
    "commit": Permission.DRAFT_COMMIT,
    "undo_version": Permission.VERSION_UNDO,
    "undo": Permission.VERSION_UNDO,
    "reveal": Permission.KEY_REVEAL,
    "reveal_key": Permission.KEY_REVEAL,
    "catalog_mutate": Permission.CATALOG_MUTATE,
    "client_mutate": Permission.CLIENT_MUTATE,
    **{tool: Permission.DRAFT_WRITE for tool in _DRAFT_WRITE_TOOLS},
}


class ControlPlanePermissionError(PermissionError):
    """Raised when a principal lacks permission or fails CSRF/token verification."""

    http_status = 403
    cli_exit_code = 5
    code = "PERMISSION_DENIED"

    def __init__(self, message: str, *, principal: str = "", permission: str = "") -> None:
        super().__init__(message)
        self.principal = principal
        self.permission = permission


@dataclass(frozen=True)
class InvocationContext:
    principal: Principal
    actor_id: str
    csrf_verified: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.actor_id, str) or not (clean := self.actor_id.strip()):
            raise ValueError("actor_id must be a non-empty string")
        if len(clean) > 128 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in self.actor_id):
            raise ValueError("actor_id must be <= 128 printable characters")


def has_permission(ctx: InvocationContext, permission: Permission | str) -> bool:
    if ctx.principal not in VALID_PRINCIPALS:
        return False
    try:
        perm = permission if isinstance(permission, Permission) else Permission(permission)
    except ValueError:
        return False
    if perm not in PERMISSION_MATRIX.get(ctx.principal, frozenset()):
        return False
    return not (ctx.principal == "ui_admin" and perm in CSRF_REQUIRED_FOR_UI_ADMIN and not ctx.csrf_verified)


def require_permission(ctx: InvocationContext, permission: Permission | str) -> None:
    if not has_permission(ctx, permission):
        p_str = permission.value if isinstance(permission, Permission) else str(permission)
        raise ControlPlanePermissionError(
            f"Principal {ctx.principal!r} denied for {p_str!r}",
            principal=ctx.principal,
            permission=p_str,
        )


def require_tool_permission(ctx: InvocationContext, tool_name: str) -> None:
    perm = TOOL_PERMISSION_MAP.get(tool_name)
    if perm is None:
        raise ControlPlanePermissionError(
            f"Unknown tool {tool_name!r} denied",
            principal=ctx.principal,
            permission=tool_name,
        )
    require_permission(ctx, perm)


def require_draft_access(ctx: InvocationContext, owner_principal: str, *, mutate: bool = True) -> None:
    require_permission(ctx, Permission.DRAFT_WRITE if mutate else Permission.DRAFT_READ)
    if ctx.principal != "ui_admin" and ctx.actor_id != owner_principal:
        raise ControlPlanePermissionError(
            f"Draft owned by {owner_principal!r}",
            principal=ctx.principal,
            permission="draft:ownership",
        )


def requires_strict_draft_revision(ctx: InvocationContext) -> bool:
    return ctx.principal != "ui_admin"


def validate_agent_id(headers: Mapping[str, str]) -> str:
    pairs = headers.multi_items() if hasattr(headers, "multi_items") else headers.items()
    raw_vals = [str(v) for k, v in pairs if k.lower() == "x-agent-id"]
    if not raw_vals:
        return "agent:http"
    vals = [v.strip(" ") for v in raw_vals]
    if any(not v for v in vals):
        raise ValueError("X-Agent-Id header must not be empty")
    uniq = list(dict.fromkeys(vals))
    if len(uniq) > 1:
        raise ValueError("Duplicate conflicting X-Agent-Id headers")
    raw_id = uniq[0]
    if len(raw_id) > 128 or any(ord(c) < 0x20 or ord(c) >= 0x7F for c in raw_id):
        raise ValueError("X-Agent-Id must be <= 128 printable ASCII characters")
    low = raw_id.lower()
    if low.startswith(_RESERVED_AGENT_PFX) or low in _RESERVED_AGENT_NAMES:
        raise ControlPlanePermissionError(
            "Reserved X-Agent-Id namespace rejected",
            principal="external_agent",
            permission="agent:identity",
        )
    return raw_id
