"""[ATOM] L2_domain/routing_candidate_picker — Candidate leg ordering and AND-gate selection
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: RoutingSnapshot | Mapping, RequestProfile, client/template -> Outputs: RouteSelection
"""
from __future__ import annotations

from app.atoms.L0_foundation.log_correlation import record_context_event

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L2_domain.capability_and_gate import (
    DEFAULT_SHORT_COOLDOWN_WAIT_S,
    GateResult,
    evaluate_leg_gate,
)
from app.atoms.L2_domain.request_classifier import RequestProfile
from app.atoms.L2_domain.routing_overlay_view import (
    CandidateLegDecision,
    RouteSelection,
    SelectorNotFoundError,
    SelectorValidationError,
    _src_maps,
    _ts,
    _v,
    iter_usable_credentials,
    resolve_client,
    resolve_template,
)


def select_candidate_legs(
    source: RoutingSnapshot | Mapping[str, Any],
    profile: RequestProfile | Mapping[str, Any],
    *,
    client: str | None = None,
    client_id: str | None = None,
    template: str | None = None,
    template_id: str | None = None,
    requested_model: str | None = None,
    at_utc: datetime | float | int | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
) -> RouteSelection:
    c_target, t_target = (client_id or client), (template_id or template)
    if not c_target and not t_target:
        raise SelectorValidationError("Either client/client_id or template/template_id is required")
    provs, legs, assigns = _src_maps(source)
    now_dt, now_ts = _ts(at_utc)
    cli, tpl = None, None
    if c_target:
        if (cli := resolve_client(source, c_target)) is None:
            raise SelectorNotFoundError(f"Client not found: {c_target}")
        if not bool(_v(cli, "enabled", False)):
            return RouteSelection(None, cli, (), 403, "client_disabled", "Client đang bị tắt")
        rt = str(_v(profile, "request_type", "TEXT_TOOL"))
        tid = assigns.get((str(_v(cli, "id")), rt)) or (_v(cli, "assignments", {}) or {}).get(rt)
        if not tid:
            cname = _v(cli, "name", _v(cli, "id"))
            return RouteSelection(None, cli, (), 422, "unassigned_type", f"Loại request {rt} chưa được nối template cho client {cname}")
        if (tpl := resolve_template(source, str(tid))) is None:
            raise SelectorNotFoundError(f"Assigned template not found: {tid}")
    elif (tpl := resolve_template(source, str(t_target))) is None:
        raise SelectorNotFoundError(f"Template not found: {t_target}")

    raw_ids = tuple(_v(tpl, "leg_ids", ()) or ())
    if rm := str(requested_model or "").strip():
        matched = [lid for lid in raw_ids if (lg := legs.get(str(lid))) is not None and _v(lg, "model_id", "") == rm]
        if matched:
            mset = set(matched)
            raw_ids = (*matched, *(lid for lid in raw_ids if lid not in mset))
    cands: list[CandidateLegDecision] = []
    for lid in raw_ids:
        lg = legs.get(str(lid))
        if lg is None:
            cands.append(CandidateLegDecision({"id": str(lid)}, None, GateResult(False, f"Leg {lid} không tồn tại"), None, ()))
            continue
        prov = provs.get(str(_v(lg, "provider_id", "")))
        gate = evaluate_leg_gate(lg, prov, profile, at_utc=now_dt, short_cooldown_wait_s=short_cooldown_wait_s)
        if not gate.allowed:
            lid = str(lg["id"] if isinstance(lg, Mapping) else getattr(lg, "id", ""))
            pid = str(lg.get("provider_id", "") if isinstance(lg, Mapping) else getattr(lg, "provider_id", ""))
            ctx = {"matched_window_id": gate.matched_window_id} if gate.matched_window_id else None
            record_context_event(
                {
                    "severity": "DEBUG",
                    "category": "routing_gate",
                    "event_code": "NH_GATE_BLOCKED_LEG",
                    "source": "routing_candidate_picker",
                    "leg_id": lid,
                    "provider_id": pid,
                    "message_redacted": gate.reason,
                    "context": ctx,
                }
            )
        creds = iter_usable_credentials(lg, now_ts=now_ts, short_cooldown_wait_s=short_cooldown_wait_s) if gate.allowed else ()
        cands.append(CandidateLegDecision(lg, prov, gate, creds[0] if creds else None, creds))
    usable = any(c.gate.allowed for c in cands)
    if not usable:
        tid = str(tpl["id"] if isinstance(tpl, Mapping) else getattr(tpl, "id", ""))
        record_context_event(
            {
                "severity": "WARNING",
                "category": "routing_gate",
                "event_code": "NH_GATE_BLOCKED_ALL",
                "source": "routing_candidate_picker",
                "message_redacted": "All candidate legs blocked by gate",
                "context": {"template_id": tid, "candidate_count": len(cands)},
            }
        )
    return RouteSelection(
        tpl,
        cli,
        tuple(cands),
        None if usable else 503,
        "" if usable else "gate_blocked_all",
        "" if usable else "Mọi leg trong chuỗi đều bị cổng chặn",
    )


def select_client_route(
    source: RoutingSnapshot | Mapping[str, Any],
    client_id_or_name: str,
    profile: RequestProfile | Mapping[str, Any],
    *,
    requested_model: str | None = None,
    at_utc: datetime | float | int | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
) -> RouteSelection:
    return select_candidate_legs(
        source,
        profile,
        client=client_id_or_name,
        requested_model=requested_model,
        at_utc=at_utc,
        short_cooldown_wait_s=short_cooldown_wait_s,
    )
