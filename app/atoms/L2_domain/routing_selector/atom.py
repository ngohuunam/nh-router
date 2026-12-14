"""[ATOM] L2_domain/routing_selector — Dry-run routing simulator and candidate selection facade
Layer: L2_domain
CLI: nhctl draft simulate | Tool: simulate
Tx: none | Inputs: RoutingSnapshot | Mapping | Connection, sim params -> Outputs: SimResult
"""
from __future__ import annotations

import copy
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any
from app.atoms.L1_persistence.repo_catalog_clients import CatalogValidationError
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot, normalize_turn_limit_scope
from app.atoms.L2_domain.capability_and_gate import DEFAULT_SHORT_COOLDOWN_WAIT_S, is_paused_gate_reason
from app.atoms.L2_domain.chain_expander import format_cand_hook_steps
from app.atoms.L2_domain.chain_hook_policy import evaluate_chain_leg_gate
from app.atoms.L2_domain.error_script_engine import (
    MAX_TOTAL_ATTEMPTS, PRESET_SCRIPTS, ErrorScriptCursor, classify_upstream_failure, step_error_script,
)
from app.atoms.L2_domain.request_classifier import RequestProfile, profile_for_request_type
from app.atoms.L2_domain.routing_candidate_picker import select_candidate_legs
from app.atoms.L2_domain.routing_overlay_view import (
    SelectorValidationError, SimResult, _cid, _src_maps, _ts, _v,
    build_live_routing_view, format_path_summary, iter_usable_credentials, overlay_draft_state,
)
from app.atoms.L2_domain.turn_limit_policy import (
    build_turn_limit_400_payload, classify_turn_limit_gate_reason, is_leg_stop_on_turn_limit,
    is_turn_limit_error, parse_sim_failure, resolve_reactive_exhaust_target, with_reactive_exhaust,
)
def _norm_failures(raw: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if isinstance(raw, Mapping):
        raw = [{"leg_id": str(k), "error_class": str(v), "remaining": 1} for k, v in raw.items()]
    if not isinstance(raw, (list, tuple)):
        raise SelectorValidationError("simulated_failures must be a list or mapping")
    out: list[dict[str, Any]] = []
    for it in raw:
        if not isinstance(it, Mapping):
            raise SelectorValidationError("simulated_failures item must be an object")
        rep = it.get("repeat", 1)
        if isinstance(rep, bool) or not isinstance(rep, int) or rep < 1:
            raise SelectorValidationError("simulated_failures[].repeat must be >= 1")
        try:
            parse_sim_failure(it)
        except ValueError as exc:
            raise SelectorValidationError(str(exc)) from exc
        out.append({**dict(it), "leg_id": str(it.get("leg_id", "")), "remaining": rep})
    return out

def _pop_failure(queue: list[dict[str, Any]], leg_id: str, cred_id: str) -> dict[str, Any] | None:
    for idx, item in enumerate(queue):
        if item["leg_id"] != leg_id or (item.get("cred_id") and str(item["cred_id"]) != cred_id):
            continue
        res = dict(item)
        item["remaining"] -= 1
        if item["remaining"] <= 0:
            queue.pop(idx)
        return res
    return None

def _sim_copy(obj: Any, creds: Sequence[Any] | None = None) -> dict[str, Any]:
    d = copy.deepcopy(dict(obj)) if isinstance(obj, Mapping) else {k: getattr(obj, k) for k in obj.__dataclass_fields__}
    if creds is not None:
        d["credentials"] = [_sim_copy(c) for c in creds]
    return d

def _fail_result(
    cls: Any, ps: str, pf: str, steps: list[dict[str, str]], leg_id: str | None, tid: str | None, cid: str | None, rt: str,
) -> SimResult:
    st = cls.status_code if cls.is_client_4xx or cls.status_code == 429 else (504 if cls.error_class == "timeout" else 502)
    return SimResult(st, "client_4xx" if cls.is_client_4xx else "final_error", ps, pf, steps, leg_id, "", False, cls.reason, tid, cid, rt)

def _simulate_leg_loop(
    lid: str, lg: dict[str, Any], prov: dict[str, Any] | None, gate: Any,
    queue: list[dict[str, Any]], steps: list[dict[str, str]], s_hops: list[str], f_hops: list[str],
    total_attempts: int, now_ts: float, short_cooldown_wait_s: float, tid: str | None, cid: str | None, rt: str,
    turn_usage: TurnUsageSnapshot | None = None,
) -> tuple[SimResult | None, int, Any, bool, TurnUsageSnapshot | None]:
    usable_creds = iter_usable_credentials(
        lg, provider=prov, now_ts=now_ts, short_cooldown_wait_s=short_cooldown_wait_s, turn_usage=turn_usage)
    c0 = usable_creds[0]
    c0_id, gen0 = _cid(c0), int(c0.get("key_generation") or lg.get("key_generation") or 1)
    cur = ErrorScriptCursor(lid, c0_id, gen0, (c0_id,), 0, 0, total_attempts)
    has_err, last_cls, eff_tu, streaks = False, None, turn_usage, {}
    while True:
        if cur.total_attempts >= MAX_TOTAL_ATTEMPTS:
            ps, pf = format_path_summary(s_hops, f_hops)
            r_max = SimResult(502, "final_error", ps, pf, steps, lid, "", False, "MAX_TOTAL_ATTEMPTS reached", tid, cid, rt)
            return r_max, cur.total_attempts, last_cls, has_err, eff_tu
        if (fail := _pop_failure(queue, lid, cur.current_cred_id)) is None:
            ok_msg = f"OK (x{gate.price_modifier:g})" if gate.price_modifier != 1.0 else "OK"
            steps.append({"leg_id": lid, "result": "200", "reason": ok_msg})
            s_hops.append(lid)
            f_hops.append(f"{lid} ✓")
            r_ok = SimResult(200, "recovered" if has_err else "success", *format_path_summary(s_hops, f_hops),
                steps, lid, f"Matched {lid} ({ok_msg})", False, "", tid, cid, rt)
            return r_ok, cur.total_attempts, last_cls, has_err, eff_tu
        has_err = True
        sc, ec_raw, tl_body = parse_sim_failure(fail)
        active_c = next((c for c in usable_creds if _cid(c) == cur.current_cred_id), c0)
        tl_pats = prov.get("turn_limit_error_patterns", ()) if prov else ()
        tl_scope, tl_eid, tl_limit_scope = resolve_reactive_exhaust_target(prov, lg, active_c)
        tl_hit = is_turn_limit_error(sc, tl_body, tl_pats)
        cls = classify_upstream_failure(
            status_code=sc, body_text=tl_body,
            stream_started=bool(fail.get("stream_started", False)) or ec_raw == "stream_error",
            is_timeout=bool(fail.get("is_timeout", False)) or ec_raw == "timeout",
            billing_mode=str(prov.get("billing_mode", "topup")) if prov else "topup",
            reset_day=prov.get("reset_day", 1) if prov else 1,
            is_oauth=bool(fail.get("is_oauth", False)) or active_c.get("cred_type") == "oauth",
            turn_limit_patterns=tl_pats, turn_limit_force_next_leg=(tl_hit and tl_scope != "credential"), now=now_ts,
        )
        if cls.failure_kind == "turn_limit_reached":
            eff_tu = with_reactive_exhaust(eff_tu, tl_scope, tl_eid, limit_scope=tl_limit_scope)
        script = lg.get("error_script") or PRESET_SCRIPTS.get(str(lg.get("error_script_preset") or "standard"))
        skip_s = cls.error_class == "turn_limit" or cls.failure_kind in ("client_not_allowed", "provider_quota_exhausted")
        streak = 1 if skip_s else streaks.setdefault(cur.current_cred_id, 0) + 1
        if not skip_s:
            streaks[cur.current_cred_id] = streak
        rh_s = fail.get("response_headers") or fail.get("headers")
        rh_map = rh_s if isinstance(rh_s, Mapping) else None
        kgen = int(active_c.get("key_generation") or gen0)
        dec = step_error_script(
            cur, cls, script, available_keys=usable_creds, current_key_generation=kgen,
            now=now_ts, response_headers=rh_map, body_text=tl_body, consecutive_failures=streak,
        )
        for mut in dec.mutations:
            if mut.applied and (mc := next((c for c in usable_creds if _cid(c) == mut.cred_id), None)) is not None:
                mc["status"], mc["cooldown_until"] = mut.target_status, mut.cooldown_until
                streaks.pop(mut.cred_id, None)
        if dec.provider_quota_until is not None and prov is not None:
            prov["quota_exhausted_until"] = dec.provider_quota_until
        total_attempts, last_cls = dec.cursor.total_attempts, cls
        steps.append({"leg_id": lid, "result": cls.error_class, "reason": f"{cls.reason} -> {dec.directive}"})
        s_hops.append(f"{lid} ({cls.error_class})")
        f_hops.append(f"{lid} ✕ {cls.error_class} ({dec.directive})")
        if dec.directive in ("retry", "next_key"):
            cur = dec.cursor
            continue
        if cls.failure_kind == "turn_limit_reached" and (dec.directive == "stop" or is_leg_stop_on_turn_limit(lg)):
            msg400 = build_turn_limit_400_payload(cls.reason, leg_id=lid)[0]
            r400 = SimResult(400, "client_4xx", *format_path_summary(s_hops, f_hops), steps, lid, "", False, msg400, tid, cid, rt)
            return r400, total_attempts, last_cls, has_err, eff_tu
        if dec.directive == "next_leg":
            return None, total_attempts, last_cls, has_err, eff_tu
        ps_f, pf_f = format_path_summary(s_hops, f_hops)
        return _fail_result(cls, ps_f, pf_f, steps, lid, tid, cid, rt), total_attempts, last_cls, has_err, eff_tu

def simulate(
    source: RoutingSnapshot | Mapping[str, Any] | sqlite3.Connection, *, draft_id: str | None = None,
    client: str | None = None, client_id: str | None = None, template: str | None = None, template_id: str | None = None,
    requested_model: str | None = None, profile: RequestProfile | None = None, request_type: str = "TEXT_TOOL",
    has_tool: bool = False, estimated_context_tokens: int = 0, requested_max_output: int | None = None,
    simulated_failures: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None = None, at_utc: datetime | float | int | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S, turn_request_count: int = 0,
    turn_usage: TurnUsageSnapshot | None = None, turn_limit_scope: str | None = None,
) -> SimResult:
    for nm, val in (("estimated_context_tokens", estimated_context_tokens), ("turn_request_count", turn_request_count),
                    ("requested_max_output", 0 if requested_max_output is None else requested_max_output)):
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            raise SelectorValidationError(f"{nm} must be >= 0")
    try:
        scope_norm = normalize_turn_limit_scope(turn_limit_scope, default=None) if turn_limit_scope is not None else None
    except CatalogValidationError as exc:
        raise SelectorValidationError(str(exc)) from exc
    u_sess = 0 if scope_norm == "turn" else turn_request_count
    eff_tu = turn_usage or (
        TurnUsageSnapshot(uniform_count=turn_request_count, uniform_session_count=u_sess) if turn_request_count > 0 else None
    )
    view = build_live_routing_view(source, draft_id=draft_id) if isinstance(source, sqlite3.Connection) else source
    try:
        prof = profile or profile_for_request_type(
            request_type, has_tool=has_tool, estimated_context_tokens=estimated_context_tokens,
            requested_max_output=requested_max_output,
        )
    except ValueError as exc:
        raise SelectorValidationError(str(exc)) from exc
    sel = select_candidate_legs(
        view, prof, client=client, client_id=client_id, template=template, template_id=template_id,
        cache_db=source if isinstance(source, sqlite3.Connection) else None,
        requested_model=requested_model, at_utc=at_utc, short_cooldown_wait_s=short_cooldown_wait_s, turn_usage=eff_tu,
    )
    cid = str(_v(sel.client, "id")) if sel.client is not None else None
    tid = str(_v(sel.template, "id")) if sel.template is not None else None
    if sel.blocked_status in (403, 422):
        return SimResult(sel.blocked_status, sel.outcome_category, "", "", [], None, "", False, sel.reason, tid, cid, prof.request_type)
    now_dt, now_ts = _ts(at_utc)
    provs_raw, legs_raw, _ = _src_maps(view)
    sim_provs, queue = {}, _norm_failures(simulated_failures)
    steps, s_hops, f_hops, total_attempts, any_err, last_cls = [], [], [], 0, False, None
    for cand in sel.candidates:
        lid = str(_v(cand.leg, "id", ""))
        if (lg_raw := legs_raw.get(lid)) is None:
            steps.extend(format_cand_hook_steps(cand))
            steps.append({"leg_id": lid, "result": "gate_blocked", "reason": f"Leg {lid} không tồn tại"})
            s_hops.append(f"{lid} (gate)")
            f_hops.append(f"{lid} ⛔ cổng: Leg {lid} không tồn tại")
            continue
        pid = str(_v(lg_raw, "provider_id", ""))
        prov = sim_provs.setdefault(pid, _sim_copy(provs_raw[pid])) if pid in provs_raw else None
        lg = _sim_copy(lg_raw, _v(lg_raw, "credentials", ()))
        gate = evaluate_chain_leg_gate(
            lg, prov, prof, at_utc=now_dt, short_cooldown_wait_s=short_cooldown_wait_s,
            turn_usage=eff_tu, chain_enabled=cand.chain_enabled, time_locks=cand.hook_time_locks, cache_guard=cand.cache_guard,
        )
        if not gate.allowed:
            if is_paused_gate_reason(gate.reason):
                steps.append({"leg_id": lid, "result": "skipped", "reason": gate.reason})
                continue
            steps.extend(format_cand_hook_steps(cand))
            steps.append({"leg_id": lid, "result": "gate_blocked", "reason": gate.reason})
            s_hops.append(f"{lid} (gate)")
            f_hops.append(f"{lid} ⛔ cổng: {gate.reason}")
            if is_leg_stop_on_turn_limit(lg) and classify_turn_limit_gate_reason(gate.reason):
                ps4, pf4 = format_path_summary(s_hops, f_hops)
                msg400 = build_turn_limit_400_payload(gate.reason, leg_id=lid)[0]
                return SimResult(400, "client_4xx", ps4, pf4, steps, None, "", True, msg400, tid, cid, prof.request_type)
            continue
        steps.extend(format_cand_hook_steps(cand))
        res, total_attempts, leg_cls, leg_err, eff_tu = _simulate_leg_loop(
            lid, lg, prov, gate, queue, steps, s_hops, f_hops, total_attempts,
            now_ts, short_cooldown_wait_s, tid, cid, prof.request_type, turn_usage=eff_tu,
        )
        any_err = any_err or leg_err
        last_cls = leg_cls if leg_cls is not None else last_cls
        if res is not None:
            if res.final_status == 200 and any_err and res.outcome_category == "success":
                return SimResult(200, "recovered", res.path_summary, res.path_full, res.steps,
                    res.leg_id, res.route_reason, False, "", tid, cid, prof.request_type)
            return res
    ps, pf = format_path_summary(s_hops, f_hops)
    if any_err and last_cls is not None:
        return _fail_result(last_cls, ps, pf, steps, None, tid, cid, prof.request_type)
    all_blk = sel.reason or "Mọi leg trong chuỗi đều bị cổng chặn"
    return SimResult(503, "gate_blocked_all", ps, pf, steps, None, "", True, all_blk, tid, cid, prof.request_type)

def simulate_routing(
    *, snapshot: RoutingSnapshot | None = None, draft_state: Mapping[str, Any] | None = None,
    catalog: Mapping[str, Any] | None = None, clients: Sequence[Mapping[str, Any]] = (),
    conn: sqlite3.Connection | None = None, draft_id: str | None = None, **kwargs: Any,
) -> SimResult:
    src: Any = snapshot if snapshot is not None else (
        overlay_draft_state(draft_state, catalog, clients) if (draft_state is not None and catalog is not None) else conn
    )
    if src is None:
        raise SelectorValidationError("simulate_routing requires snapshot, (draft_state and catalog), or conn")
    return simulate(src, draft_id=draft_id, **kwargs)
