"""[ATOM] L2_domain/draft_ops_route_policy — Stage and validate per-slot route policies
Layer: L2_domain
CLI: nhctl draft route-policy | Tool: set_route_policy
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft/client/slot, policy JSON -> Outputs: dict
"""
from __future__ import annotations

import copy
import sqlite3
from collections.abc import Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import list_clients
from app.atoms.L1_persistence.repo_routing_drafts import REQUEST_TYPES, RoutingConflictError, RoutingRepoError, req_str
from app.atoms.L1_persistence.repo_routing_snapshot import get_route_policies, get_route_policy_client_identities
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.draft_ops_read import _UNSET, _find_tpl, _load_draft, _resolve_client, _save_op
from app.atoms.L2_domain.route_policy import validate_route_policies


def _normalize_rule(raw: Any, templates: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise RoutingRepoError("Each route policy must be an object")
    rule = {"model_aliases": [], "time_windows": [], "priority": 0, "enabled": True, **copy.deepcopy(dict(raw))}
    alias = rule.pop("template", None)
    ref = req_str(rule.get("template_id", alias), "template_id")
    rule["template_id"] = _find_tpl(templates, ref)[1]["id"]
    return rule


def validate_draft_route_policies(
    state: Mapping[str, Any], view: Mapping[str, Any], clients: Sequence[Mapping[str, Any]], deleted: set[str],
) -> list[str]:
    policies = state.get("client_route_policies", {})
    if isinstance(policies, Mapping):
        policies = {cid: slots for cid, slots in policies.items() if cid not in deleted}
    assignments = {str(c["id"]): view["clients_by_id"][str(c["id"])]["assignments"] for c in clients if str(c["id"]) not in deleted}
    return validate_route_policies(policies, assignments, view["templates_by_id"])


def set_route_policy(
    conn: DbPath | sqlite3.Connection,
    ctx: InvocationContext,
    draft_id: str,
    *,
    client_id: str | None = None,
    client: str | None = None,
    request_type: str | None = None,
    type: str | None = None,
    policies: Any = _UNSET,
    policy: Any = _UNSET,
    now: float | None = None,
) -> dict[str, Any]:
    did = req_str(draft_id, "draft_id")
    client_ref = req_str(client_id if client_id is not None else client, "client_id")
    rt = req_str(request_type if request_type is not None else type, "request_type")
    if rt not in REQUEST_TYPES:
        raise RoutingRepoError(f"Invalid request_type: {rt!r}")
    if (policies is _UNSET) == (policy is _UNSET):
        raise RoutingRepoError("Provide exactly one of policies or policy")
    raw = [policy] if policies is _UNSET else policies
    if not isinstance(raw, list):
        raise RoutingRepoError("policies must be a list")
    with transaction(conn) as tx:
        d, state = _load_draft(tx, ctx, did, "set_route_policy")
        if "client_route_policies" not in state:
            state["client_route_policies"] = get_route_policies(tx)
            state["client_route_policy_identities"] = get_route_policy_client_identities(tx)
        cli = _resolve_client(list_clients(tx), client_ref, state.get("client_renames", {}))
        cid = cli["id"]
        if cid in (state.get("deleted_client_ids") or ()):
            raise RoutingConflictError(f"Client {cid} is staged for deletion")
        templates = state.get("templates", [])
        normalized = [_normalize_rule(rule, templates) for rule in raw]
        saved = state.setdefault("client_route_policies", {})
        if normalized:
            assignments = state.get("client_assignments", {}).get(cid, cli["assignments"])
            errors = validate_route_policies({cid: {rt: normalized}}, {cid: assignments}, {tpl["id"] for tpl in templates})
            if errors:
                raise RoutingRepoError("; ".join(errors))
            identity = get_route_policy_client_identities(tx)[cid]
            prior = state.setdefault("client_route_policy_identities", {}).setdefault(cid, identity)
            if prior != identity:
                raise RoutingConflictError(f"Client {cid} changed identity since draft creation")
            saved.setdefault(cid, {})[rt] = normalized
        elif cid in saved:
            saved[cid].pop(rt, None)
            if not saved[cid]:
                del saved[cid]
        args = {"client_id": cid, "request_type": rt, "policies": normalized}
        upd = _save_op(tx, d, state, "set_route_policy", args, now)
    return {"draft_id": upd.draft_id, "draft_revision": upd.draft_revision, **args}
