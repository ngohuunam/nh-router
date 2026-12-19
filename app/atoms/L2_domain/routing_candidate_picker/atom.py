"""[ATOM] L2_domain/routing_candidate_picker — Candidate leg ordering and AND-gate selection
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: RoutingSnapshot | Mapping, RequestProfile, client/template -> Outputs: RouteSelection
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
from app.atoms.L2_domain.cache_hit_guard import CacheHitGuard
from app.atoms.L2_domain.capability_and_gate import (
    DEFAULT_SHORT_COOLDOWN_WAIT_S,
    GateResult,
    is_paused_gate_reason,
)
from app.atoms.L2_domain.chain_expander import expand_template_chain, reorder_steps_for_requested_model
from app.atoms.L2_domain.chain_hook_policy import evaluate_chain_leg_gate
from app.atoms.L2_domain.request_classifier import RequestProfile
from app.atoms.L2_domain.route_policy import is_policy_alias_match, resolve_policy_template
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
from app.atoms.L2_domain.stream_health_guard import get_mid_stream_cooldown_until
from app.atoms.L2_domain.turn_limit_policy import (
    classify_turn_limit_gate_reason,
    is_credential_turn_usable,
    is_leg_stop_on_turn_limit,
)

LOGGER = logging.getLogger(__name__)

def _eligible_ignore_turn(leg_id: str, cred: Any, now_ts: float, wait_s: float) -> bool:
    st = str(_v(cred, "status", "")).lower()
    cid = str(_v(cred, "cred_id") or _v(cred, "id") or "")
    ram_cd = get_mid_stream_cooldown_until(leg_id, cid, now=now_ts) if cid else 0.0
    if st == "active":
        return ram_cd <= now_ts or (ram_cd - now_ts) <= wait_s
    if st == "cooldown":
        eff_cd = max(float(_v(cred, "cooldown_until", 0.0) or 0.0), ram_cd)
        return eff_cd <= now_ts or (eff_cd - now_ts) <= wait_s
    return False

def _reorder_antigravity_or_model(
    source: RoutingSnapshot | Mapping[str, Any], steps: Any, legs: Mapping[str, Any], requested_model: str | None,
    keep_order: bool = False,
) -> tuple[Any, ...]:
    rm = str(requested_model or "").strip()
    unlock = (
        source.antigravity_settings.unlock_orchestrator
        if isinstance(source, RoutingSnapshot)
        else bool(((source.get("antigravity_settings") if isinstance(source, Mapping) else None) or {}).get("unlock_orchestrator"))
    )
    if rm == "gemini-pro-orchestrator" and unlock:
        pairs = source.resolve_antigravity_legs() if isinstance(source, RoutingSnapshot) else (
            (None, legs[s.leg_id]) for s in steps if s.leg_id in legs
        )
        for _, lg in pairs:
            ac = _v(lg, "antigravity_config")
            if not isinstance(ac, Mapping) or not ac.get("enabled"):
                continue
            roles = ac.get("roles") or ("orchestrator", "executor")
            if "orchestrator" in {str(r).strip().lower() for r in roles}:
                lid = _v(lg, "id")
                if (matched := [s for s in steps if s.leg_id == lid]):
                    return (*matched, *(s for s in steps if s.leg_id != lid))
                break
    if keep_order:
        return tuple(steps)
    if rm:
        low_rm = rm.lower()
        alias_matched = [
            s for s in steps if (lg := legs.get(s.leg_id)) is not None
            and isinstance((ac := _v(lg, "antigravity_config")), Mapping) and bool(ac.get("enabled"))
            and str(ac.get("alias") or "").strip().lower() == low_rm
        ]
        if alias_matched:
            mids = {id(s) for s in alias_matched}
            rest = tuple(s for s in steps if id(s) not in mids)
            return (*alias_matched, *reorder_steps_for_requested_model(rest, legs, requested_model))
    return reorder_steps_for_requested_model(steps, legs, requested_model)

def select_candidate_legs(
    source: RoutingSnapshot | Mapping[str, Any],
    profile: RequestProfile | Mapping[str, Any],
    *,
    client: str | None = None, client_id: str | None = None,
    template: str | None = None, template_id: str | None = None,
    cache_db: Any = None,
    requested_model: str | None = None,
    at_utc: datetime | float | int | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
    turn_usage: TurnUsageSnapshot | None = None,
) -> RouteSelection:
    c_target, t_target = (client_id or client), (template_id or template)
    if not c_target and not t_target:
        raise SelectorValidationError("Either client/client_id or template/template_id is required")
    provs, legs, assigns = _src_maps(source)
    now_dt, now_ts = _ts(at_utc)
    cli, tpl, alias_selected = None, None, False
    if c_target:
        if (cli := resolve_client(source, c_target)) is None:
            raise SelectorNotFoundError(f"Client not found: {c_target}")
        if not bool(_v(cli, "enabled", False)):
            return RouteSelection(None, cli, (), 403, "client_disabled", "Client đang bị tắt")
        rt = str(_v(profile, "request_type", "TEXT_TOOL"))
        cid = str(_v(cli, "id"))
        tid = assigns.get((cid, rt)) or (_v(cli, "assignments", {}) or {}).get(rt)
        if not tid:
            cname = _v(cli, "name", _v(cli, "id"))
            return RouteSelection(None, cli, (), 422, "unassigned_type", f"Loại request {rt} chưa được nối template cho client {cname}")
        if (tpl := resolve_template(source, str(tid))) is None:
            raise SelectorNotFoundError(f"Assigned template not found: {tid}")
        policy_tid = resolve_policy_template(source, cid, rt, requested_model, now_dt)
        if policy_tid and (policy_tpl := resolve_template(source, policy_tid)) is not None:
            tpl = policy_tpl
            alias_selected = is_policy_alias_match(source, cid, rt, requested_model, policy_tid)
    elif (tpl := resolve_template(source, str(t_target))) is None:
        raise SelectorNotFoundError(f"Template not found: {t_target}")
    tmap = source.templates_by_id if isinstance(source, RoutingSnapshot) else source.get("templates_by_id", {})
    if not tmap and tpl is not None:
        tmap = {str(_v(tpl, "id") or ""): tpl}
    exp = expand_template_chain(tpl, tmap)
    steps = _reorder_antigravity_or_model(source, exp.steps, legs, requested_model, alias_selected)
    cands: list[CandidateLegDecision] = []
    tl_stopped_reason = ""
    for step in steps:
        lid, hk = step.leg_id, step.hook_context
        lg = legs.get(lid)
        if lg is None:
            gr = GateResult(False, f"Leg {lid} không tồn tại")
            cands.append(CandidateLegDecision({"id": lid}, None, gr, None, (), hk.ua_mode, hk.user_agent,
                                             hk.headers, hk.effective_hook_ids, step.enabled, hk.time_locks))
            continue
        prov = provs.get(str(_v(lg, "provider_id", "")))
        guard = CacheHitGuard.bind(cache_db, _v(cli, "id", ""), _v(tpl, "id", ""), lid, hk.cache_guard_ids)
        gate = evaluate_chain_leg_gate(
            lg, prov, profile, at_utc=now_dt, short_cooldown_wait_s=short_cooldown_wait_s,
            turn_usage=turn_usage, chain_enabled=step.enabled, time_locks=hk.time_locks, cache_guard=guard,
        )
        lid_s = str(lg["id"] if isinstance(lg, Mapping) else getattr(lg, "id", ""))
        pid_s = str(lg.get("provider_id", "") if isinstance(lg, Mapping) else getattr(lg, "provider_id", ""))
        if not gate.allowed:
            ctx = {"matched_window_id": gate.matched_window_id} if gate.matched_window_id else None
            if tl_scope := classify_turn_limit_gate_reason(gate.reason):
                LOGGER.warning(
                    "Turn limit gate blocked leg=%s provider=%s scope=%s: %s",
                    lid_s, pid_s, tl_scope, gate.reason, extra={"code": "NH_TURN_LIMIT_BLOCKED", "field": tl_scope},
                )
                record_context_event({
                    "severity": "WARNING", "category": "routing_gate", "event_code": "NH_TURN_LIMIT_BLOCKED",
                    "source": "routing_candidate_picker", "leg_id": lid_s, "provider_id": pid_s, "field": tl_scope,
                    "message_redacted": gate.reason, "context": {"scope": tl_scope, "phase": "proactive", **(ctx or {})},
                })
                if is_leg_stop_on_turn_limit(lg):
                    cands.append(
                        CandidateLegDecision(
                            lg, prov, gate, None, (), hk.ua_mode, hk.user_agent, hk.headers,
                            hk.effective_hook_ids, step.enabled, hk.time_locks, guard,
                        )
                    )
                    tl_stopped_reason = gate.reason
                    break
            else:
                record_context_event({
                    "severity": "DEBUG", "category": "routing_gate", "event_code": "NH_GATE_BLOCKED_LEG",
                    "source": "routing_candidate_picker", "leg_id": lid_s, "provider_id": pid_s,
                    "message_redacted": gate.reason, "context": ctx,
                })
        elif turn_usage is not None:
            raw_creds = _v(lg, "credentials", ()) or ()
            skipped_ids = [
                str(_v(c, "cred_id") or _v(c, "id") or "")
                for c in raw_creds
                if _eligible_ignore_turn(lid_s, c, now_ts, short_cooldown_wait_s)
                and not is_credential_turn_usable(c, lid_s, turn_usage)
            ]
            if skipped_ids := [x for x in skipped_ids if x]:
                LOGGER.info(
                    "Turn limit skipped credential(s) leg=%s provider=%s creds=%s",
                    lid_s, pid_s, skipped_ids, extra={"code": "NH_TURN_LIMIT_CRED_SKIPPED", "field": "credential"},
                )
                record_context_event({
                    "severity": "INFO", "category": "routing_gate", "event_code": "NH_TURN_LIMIT_CRED_SKIPPED",
                    "source": "routing_candidate_picker", "leg_id": lid_s, "provider_id": pid_s, "field": "credential",
                    "message_redacted": f"Bỏ qua {len(skipped_ids)} key hết lượt prompt trên leg {lid_s}",
                    "context": {"scope": "credential", "phase": "proactive", "skipped_cred_ids": skipped_ids},
                })
        creds = iter_usable_credentials(
            lg, now_ts=now_ts, short_cooldown_wait_s=short_cooldown_wait_s, turn_usage=turn_usage, provider=prov,
        ) if gate.allowed else ()
        cands.append(CandidateLegDecision(
            lg, prov, gate, creds[0] if creds else None, creds, hk.ua_mode, hk.user_agent, hk.headers,
            hk.effective_hook_ids, step.enabled, hk.time_locks, guard,
        ))
    if tl_stopped_reason:
        return RouteSelection(tpl, cli, tuple(cands), 400, "client_4xx", tl_stopped_reason)
    usable = any(c.gate.allowed for c in cands)
    block_reason = ""
    if not usable:
        tid = str(tpl["id"] if isinstance(tpl, Mapping) else getattr(tpl, "id", ""))
        active_cands = [c for c in cands if not is_paused_gate_reason(c.gate.reason)]
        all_paused = bool(cands) and not active_cands
        all_tl = bool(active_cands) and all(
            (not c.gate.allowed) and bool(classify_turn_limit_gate_reason(c.gate.reason)) for c in active_cands
        )
        if all_paused:
            block_reason = "Mọi leg trong chuỗi đều đang tạm dừng"
        elif all_tl:
            block_reason = "Mọi leg trong chuỗi đều hết lượt prompt"
        else:
            block_reason = "Mọi leg trong chuỗi đều bị cổng chặn"
        if all_tl:
            LOGGER.warning(
                "All candidate legs blocked by turn limit template=%s count=%s",
                tid, len(cands), extra={"code": "NH_GATE_BLOCKED_ALL", "field": "turn_limit"},
            )
        record_context_event({
            "severity": "WARNING", "category": "routing_gate", "event_code": "NH_GATE_BLOCKED_ALL",
            "source": "routing_candidate_picker",
            "message_redacted": block_reason if (all_tl or all_paused) else "All candidate legs blocked by gate",
            "context": {"template_id": tid, "candidate_count": len(cands), "all_turn_limit": all_tl, "all_paused": all_paused},
        })
    return RouteSelection(
        tpl, cli, tuple(cands), None if usable else 503,
        "" if usable else "gate_blocked_all", "" if usable else block_reason,
    )
def select_client_route(
    source: RoutingSnapshot | Mapping[str, Any], client_id_or_name: str, profile: RequestProfile | Mapping[str, Any],
    *, requested_model: str | None = None, at_utc: datetime | float | int | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S, turn_usage: TurnUsageSnapshot | None = None,
) -> RouteSelection:
    return select_candidate_legs(
        source, profile, client=client_id_or_name, requested_model=requested_model,
        at_utc=at_utc, short_cooldown_wait_s=short_cooldown_wait_s, turn_usage=turn_usage,
    )
