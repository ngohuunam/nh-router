"""[ATOM] L1_persistence/repo_routing_records — Routing dataclasses, errors, scalar coercion, and row decoders
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: raw SQLite rows / scalars -> Outputs: Routing records & typed values
"""
from __future__ import annotations

import copy
import json
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Any

REQUEST_TYPES: tuple[str, ...] = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")
DRAFT_STATUSES: tuple[str, ...] = ("open", "committed", "discarded", "invalidated")
ClientRoutePolicies = dict[str, dict[str, list[dict[str, Any]]]]
_DRAFT_COLS = (
    "draft_id, base_version, draft_revision, owner_principal, "
    "state_json, ops_json, status, created_by, created_at, updated_at"
)
_VER_COLS = "version, snapshot_json, diff_summary, diff_lines_json, committed_by, committed_at"


class RoutingRepoError(ValueError):
    http_status = 400
    cli_exit_code = 2
    code = "ROUTING_VALIDATION_ERROR"


class RoutingNotFoundError(RoutingRepoError):
    http_status = 404
    cli_exit_code = 3
    code = "ROUTING_NOT_FOUND"


class RoutingConflictError(RoutingRepoError):
    http_status = 409
    cli_exit_code = 4
    code = "ROUTING_CONFLICT"


@dataclass(frozen=True, slots=True)
class RoutingStateMeta:
    current_version: int
    catalog_revision: int
    updated_at: float
    updated_by: str
    summary: str


@dataclass(frozen=True, slots=True)
class TemplateRecord:
    id: str
    name: str
    sort_order: int
    leg_ids: tuple[str, ...]
    created_at: float
    updated_at: float
    stop_on_turn_limit: bool = False
    items: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        items_out = (
            [copy.deepcopy(it) for it in self.items]
            if self.items
            else [{"type": "leg", "leg_id": lid} for lid in self.leg_ids]
        )
        return {
            "id": self.id,
            "name": self.name,
            "sort_order": self.sort_order,
            "leg_ids": list(self.leg_ids),
            "items": items_out,
            "stop_on_turn_limit": self.stop_on_turn_limit,
        }


@dataclass(frozen=True, slots=True)
class RoutingDraftRecord:
    draft_id: str
    base_version: int
    draft_revision: int
    owner_principal: str
    state: dict[str, Any]
    ops: list[dict[str, Any]]
    status: str
    created_by: str
    created_at: float
    updated_at: float


@dataclass(frozen=True, slots=True)
class RoutingVersionRecord:
    version: int
    snapshot: dict[str, Any]
    diff_summary: str
    diff_lines: list[str]
    committed_by: str
    committed_at: float

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "diff_summary": self.diff_summary,
            "committed_by": self.committed_by,
            "committed_at": self.committed_at,
        }


@dataclass(frozen=True, slots=True)
class LiveRoutingState:
    meta: RoutingStateMeta
    templates: tuple[TemplateRecord, ...]
    clients: tuple[dict[str, Any], ...]
    client_assignments: dict[str, dict[str, str | None]]
    client_route_policies: ClientRoutePolicies = field(default_factory=dict)

    def to_api_dict(self) -> dict[str, Any]:
        return {
            "version": self.meta.current_version,
            "templates": [t.to_dict() for t in self.templates],
            "clients": [{"id": c["id"], "name": c["name"]} for c in self.clients],
        }

    def to_draft_state(self) -> dict[str, Any]:
        return {
            "templates": [{**t.to_dict(), "new_leg_ids": []} for t in self.templates],
            "leg_overrides": {},
            "client_assignments": {cid: dict(slots) for cid, slots in self.client_assignments.items()},
            "client_route_policies": copy.deepcopy(self.client_route_policies),
            "client_renames": {},
            "deleted_client_ids": [],
        }


def _ts(now: float | None) -> float:
    return time.time() if now is None else float(now)


_SQLITE_INT_MIN = -(1 << 63)
_SQLITE_INT_MAX = (1 << 63) - 1


def opt_int(v: Any, name: str) -> int | None:
    if v is None:
        return None
    if isinstance(v, (bool, float)):
        raise RoutingRepoError(f"{name} must be an integer")
    try:
        n = v if isinstance(v, int) else int(str(v).strip())
    except (TypeError, ValueError) as exc:
        raise RoutingRepoError(f"{name} must be an integer") from exc
    if not (_SQLITE_INT_MIN <= n <= _SQLITE_INT_MAX):
        raise RoutingRepoError(f"{name} integer out of 64-bit SQLite range")
    return n


def req_int(v: Any, name: str) -> int:
    n = opt_int(v, name)
    if n is None:
        raise RoutingRepoError(f"{name} is required")
    return n


def req_str(v: Any, name: str) -> str:
    if not isinstance(v, str) or not (s := v.strip()):
        raise RoutingRepoError(f"{name} is required")
    return s


def opt_str(v: Any, name: str) -> str | None:
    if v is None:
        return None
    if not isinstance(v, str):
        raise RoutingRepoError(f"{name} must be a string")
    return v.strip()


def opt_bool(v: Any, name: str, *, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in {"true", "1", "yes", "on"}:
            return True
        if s in {"false", "0", "no", "off"}:
            return False
    raise RoutingRepoError(f"{name} must be a boolean")


def _jloads(raw: str, default: Any) -> Any:
    try:
        return json.loads(raw) if raw else default
    except json.JSONDecodeError:
        return default


def normalize_route_policies(value: Any, live_cids: set[str] | None = None) -> ClientRoutePolicies:
    """Copy nonempty policy slots from a persisted or validated snapshot."""
    result: ClientRoutePolicies = {}
    if not isinstance(value, dict):
        return result
    for cid, slots in value.items():
        if not isinstance(cid, str) or (live_cids is not None and cid not in live_cids) or not isinstance(slots, dict):
            continue
        for rt, policies in slots.items():
            if rt in REQUEST_TYPES and isinstance(policies, list):
                rules = [copy.deepcopy(rule) for rule in policies if isinstance(rule, dict)]
                if rules:
                    result.setdefault(cid, {})[rt] = rules
    return result


def get_route_policies(conn: sqlite3.Connection) -> ClientRoutePolicies:
    try:
        row = conn.execute("SELECT route_policies_json FROM routing_state_meta WHERE id = 1").fetchone()
    except sqlite3.OperationalError as exc:
        if str(exc) != "no such column: route_policies_json":
            raise
        return {}
    return normalize_route_policies(_jloads(row[0], {})) if row is not None else {}


def get_route_policy_client_identities(conn: sqlite3.Connection) -> dict[str, str]:
    return dict(conn.execute("SELECT id, route_policy_identity FROM clients WHERE route_policy_identity <> ''"))


def _to_draft(r: Any) -> RoutingDraftRecord:
    return RoutingDraftRecord(
        r[0],
        int(r[1]),
        int(r[2]),
        r[3],
        _jloads(r[4], {}),
        _jloads(r[5], []),
        r[6],
        r[7],
        float(r[8]),
        float(r[9]),
    )


def _to_version(r: Any) -> RoutingVersionRecord:
    return RoutingVersionRecord(int(r[0]), _jloads(r[1], {}), r[2], _jloads(r[3], []), r[4], float(r[5]))
