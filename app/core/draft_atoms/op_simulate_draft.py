"""[ATOM] core/draft_atoms/op_simulate_draft — Mô phỏng đường đi bằng evaluator dùng chung với Data Plane.
CLI: nhctl draft simulate | Tool: simulate | Spec: BACKEND-PLAN.md §5.5 (BI-04)
Tx: none | Inputs: (StorageManager, InvocationContext, draft_id, request_profile) -> Outputs: dict"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.tool_schema_and_aliases import NotFoundError
from app.core.error_atoms.classify_upstream_failure import FailureInfo
from app.core.error_atoms.execute_error_script_step import (
    ErrorRunnerState,
    decide_error_script_action,
)
from app.core.error_atoms.format_path_summary import format_leg_token, format_path_summary
from app.core.gate_atoms.evaluate_leg_and_gate import evaluate_leg_gate
from app.db.db_atoms.repo_legs_and_credentials import list_credentials_for_leg, list_legs
from app.db.db_atoms.repo_providers_and_wallets import list_providers
from app.db.db_atoms.repo_templates_and_clients import (
    get_all_client_assignments,
    list_clients,
    list_templates_with_legs,
)
from app.db.storage import StorageManager


def simulate_route(
    storage: StorageManager,
    ctx: InvocationContext,
    draft_id: str | None,
    request_profile: dict[str, Any],
) -> dict[str, Any]:
    """Chạy dry-run mô phỏng trên draft (hoặc live state nếu draft_id=None), không ghi DB (B26)."""
    require_permission(ctx, "simulate")
    with storage.read_conn() as conn:
        if draft_id:
            state = load_mutable_draft(conn, ctx, draft_id)["state"]
        else:
            state = {
                "templates": list_templates_with_legs(conn),
                "leg_overrides": {},
                "client_assignments": get_all_client_assignments(conn),
                "deleted_client_ids": [],
            }
        legs_by_id = {l["id"]: l for l in list_legs(conn)}
        providers = {p["id"]: p for p in list_providers(conn)}
        clients = {c["id"]: c for c in list_clients(conn)}
        creds_by_leg = {lid: list_credentials_for_leg(conn, lid) for lid in legs_by_id}

    req_type = str(request_profile.get("request_type") or request_profile.get("type") or "TEXT_TOOL").upper()
    has_tool = bool(request_profile.get("has_tool", False))
    base_cap = "TEXT" if req_type == "TEXT_TOOL" else req_type
    caps = frozenset({base_cap} | ({"TOOL"} if has_tool else set()))
    profile = RequestProfile(
        request_type=req_type,  # type: ignore[arg-type]
        required_capabilities=caps,
        estimated_context_tokens=int(request_profile.get("context_tokens", 0)),
        requested_max_output=request_profile.get("max_output"),
        has_tool=has_tool,
    )

    tpl_ref = request_profile.get("template_id") or request_profile.get("template")
    client_ref = request_profile.get("client_id") or request_profile.get("client") or request_profile.get("client_name")
    if client_ref:
        c_match = next((c for c in clients.values() if c["id"] == client_ref or c["name"] == client_ref), None)
        if not c_match:
            raise NotFoundError(f"Không tìm thấy client '{client_ref}'")
        if not bool(c_match["enabled"]) or c_match["id"] in set(state.get("deleted_client_ids") or []):
            return {"final_status": 403, "outcome_category": "client_disabled", "steps": [], "path_summary": ""}
        tpl_ref = (state["client_assignments"].get(c_match["id"]) or {}).get(req_type)
        if not tpl_ref:
            return {"final_status": 422, "outcome_category": "unassigned_type", "steps": [], "path_summary": ""}

    tpl = next((t for t in state["templates"] if t["id"] == tpl_ref or t["name"] == tpl_ref), None)
    if not tpl:
        raise NotFoundError(f"Không tìm thấy template '{tpl_ref}'")

    raw_fail = request_profile.get("simulated_failures") or {}
    sim_failures = {f["leg_id"]: f["error_class"] for f in raw_fail} if isinstance(raw_fail, list) else dict(raw_fail)
    override_hour = request_profile.get("at_hour")

    steps: list[dict[str, Any]] = []
    segments: list[str] = []
    final_status = 503
    outcome = "gate_blocked_all"

    for lid in tpl.get("leg_ids", []):
        base_leg = legs_by_id.get(lid)
        if not base_leg:
            continue
        leg = copy.deepcopy(base_leg)
        for k, v in ((state.get("leg_overrides") or {}).get(lid, {}).get("fields") or {}).items():
            leg[k] = copy.deepcopy(v)
        prov = providers.get(leg["provider_id"], {})
        creds = creds_by_leg.get(lid, [])

        gate = evaluate_leg_gate(
            leg, prov, profile, credentials=creds,
            at_utc=datetime.now(timezone.utc), override_local_hour=override_hour,
            skip_credential_check=(len(creds) == 0),
        )
        if not gate.passed:
            steps.append({"leg_id": lid, "result": "gate_blocked", "reason": gate.reason})
            segments.append(format_leg_token(lid, "gate_blocked", gate.reason))
            continue

        if lid not in sim_failures:
            steps.append({"leg_id": lid, "result": "200", "price_modifier": gate.price_modifier})
            segments.append(format_leg_token(lid, "success"))
            final_status = 200
            outcome = "recovered" if any(s.get("result") == "error" for s in steps) else "success"
            break

        err_cls = sim_failures[lid]
        runner = ErrorRunnerState(leg_attempts=1, total_attempts=len(steps) + 1)
        dec = decide_error_script_action(
            runner, leg["error_script"], FailureInfo(error_class=err_cls, scope="upstream"),
            "sim-key", ["sim-key"], stream_started=(err_cls == "stream_error"),
        )
        steps.append({"leg_id": lid, "result": "error", "error_class": err_cls, "script_action": dec.script_action_label})
        segments.append(format_leg_token(lid, "error", err_cls))
        if dec.outcome == "stop":
            final_status = 400 if err_cls == "4xx" else 502
            outcome = "client_4xx" if err_cls == "4xx" else "final_error"
            break
        final_status = 502
        outcome = "final_error"

    path_summary, path_full = format_path_summary(segments)
    return {
        "draft_id": draft_id,
        "template_id": tpl["id"],
        "final_status": final_status,
        "outcome_category": outcome,
        "path_summary": path_summary,
        "path_full": path_full,
        "steps": steps,
    }
