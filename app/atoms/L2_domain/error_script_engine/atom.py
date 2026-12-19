"""[ATOM] L2_domain/error_script_engine — Error script execution cursor stepper and facade
Layer: L2_domain
CLI: none | Tool: set_error_script
Tx: none | Inputs: ErrorScriptCursor, FailureClassification, script -> Outputs: ErrorScriptDecision
"""
from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any

from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE
from app.atoms.L2_domain.error_script_custom_rules import (
    compute_retry_delay_ms,
    match_custom_error_rule,
    parse_retry_after_seconds,
)
from app.atoms.L2_domain.error_script_evidence import classify_evidence, confirmed_inactive, confirmed_subscription_quota
from app.atoms.L2_domain.error_script_rules import (
    MAX_ATTEMPTS_PER_LEG,
    MAX_TOTAL_ATTEMPTS,
    PRESET_SCRIPTS,
    ErrorScriptCursor,
    ErrorScriptDecision,
    FailureClassification,
    KeyMutation,
)


def guard_stream_failure(
    cls: FailureClassification, *, status: int, body: str, exc: BaseException | None,
    limited: bool = False, is_oauth: bool = False,
) -> FailureClassification:
    """Constrain pre-commit recovery without replacing the leg's error script."""
    if limited or cls.force_stop or cls.error_class == 'ssrf_blocked':
        return replace(cls, force_stop=True)
    if cls.error_class == 'turn_limit' or cls.failure_kind in ('upstream_route_loop', CACHE_PAUSE_CODE):
        return cls
    if status == 403 and cls.failure_kind == 'provider_quota_exhausted' and confirmed_subscription_quota(body):
        return cls
    terminal = getattr(exc, 'terminal_error', None) if getattr(exc, 'sse_terminal', False) else None
    # An unknown SSE code has a synthetic 502. Never promote a real HTTP 502 or an exception message.
    http_auth = status == 401 and exc is None and confirmed_inactive(body)
    sse_auth = terminal is not None and status in (401, 502) and confirmed_inactive(terminal)
    if http_auth or sse_auth:
        return FailureClassification('key_exhausted', 'credential_failure', 401, is_oauth=cls.is_oauth or is_oauth,
                                     reason='USER_INACTIVE')
    if status == 403 and cls.failure_kind == 'client_not_allowed' and not getattr(exc, 'sse_terminal', False):
        return cls
    if status in (401, 403):
        return FailureClassification('4xx', 'upstream_denial', status, is_client_4xx=True, force_stop=True)
    if cls.force_next_leg:
        return cls
    if status in (404, 405) and cls.error_class == '4xx' and terminal is None:
        return cls
    if terminal is not None:
        evidence = classify_evidence(terminal)
        if not evidence.status or (evidence.status < 500 and status not in (402, 429)):
            return replace(cls, force_stop=True)
    if 400 <= status < 500 and status not in (402, 429):
        if status != 400 or terminal is not None or not classify_evidence(body, http_status=status).relay:
            return replace(cls, force_stop=True)
    return cls


def _pick_next_key(
    keys: Sequence[Any],
    tried: set[str],
    current_id: str,
    ts: float,
    fallback_gen: int,
) -> tuple[str, int] | None:
    for item in keys:
        if isinstance(item, str):
            cid = str(item)
        elif isinstance(item, Mapping):
            cid = str(item.get("id") or item.get("cred_id") or "")
        else:
            cid = str(getattr(item, "cred_id", ""))
        if not cid or cid == current_id or cid in tried:
            continue
        if isinstance(item, str):
            return cid, fallback_gen
        status_raw = item.get("status", "active") if isinstance(item, Mapping) else getattr(item, "status", "active")
        status = str(status_raw).lower()
        cd_raw = item.get("cooldown_until", 0.0) if isinstance(item, Mapping) else getattr(item, "cooldown_until", 0.0)
        if status == "active" or (status == "cooldown" and float(cd_raw or 0.0) <= ts):
            gen_raw = (
                item.get("key_generation", fallback_gen)
                if isinstance(item, Mapping)
                else getattr(item, "key_generation", fallback_gen)
            )
            return cid, int(gen_raw)
    return None


def step_error_script(
    cursor: ErrorScriptCursor,
    classification: FailureClassification,
    script: Mapping[str, Any] | None,
    available_keys: Sequence[Any] = (),
    *,
    current_key_generation: int | None = None,
    now: float | None = None,
    response_headers: Mapping[str, str] | None = None,
    body_text: str = "",
    consecutive_failures: int = 1,
    unified: bool = False,
) -> ErrorScriptDecision:
    ts = time.time() if now is None else float(now)
    new_leg = cursor.leg_attempts + 1
    new_tot = cursor.total_attempts + 1
    base_cur = replace(cursor, leg_attempts=new_leg, total_attempts=new_tot)
    if classification.force_stop:
        return ErrorScriptDecision("stop", base_cur, script_action="stop")
    eff_script: Mapping[str, Any] = script or PRESET_SCRIPTS["standard"]
    skip_custom = (
        (unified and classification.force_next_leg)
        or classification.error_class in ("ssrf_blocked", "turn_limit")
        or classification.failure_kind in ("provider_quota_exhausted", "upstream_route_loop")
    )
    custom_rule = (
        None
        if skip_custom
        else match_custom_error_rule(eff_script, status_code=classification.status_code, body_text=body_text, stream_started=False)
    )
    r_id = str(custom_rule.get("id") or "") if custom_rule else ""
    r_name = str(custom_rule.get("name") or "") if custom_rule else ""
    if custom_rule is None and classification.force_next_leg and classification.error_class != "turn_limit":
        cap = "max_total_attempts" if new_tot >= MAX_TOTAL_ATTEMPTS else None
        return ErrorScriptDecision(
            "stop" if cap else "next_leg",
            base_cur,
            provider_quota_until=classification.quota_exhausted_until,
            cap_reached=cap,
            script_action="next_leg",
        )
    oauth_fail = custom_rule is None and classification.failure_kind == "credential_failure" and classification.is_oauth
    stale = current_key_generation is not None and int(current_key_generation) != cursor.attempt_key_generation
    muts: list[KeyMutation] = (
        [KeyMutation(cursor.current_cred_id, "reauth_required", 0.0, cursor.attempt_key_generation, not stale, stale)]
        if oauth_fail
        else []
    )
    key_dead = oauth_fail
    auto_lock = eff_script.get("auto_lock_keys", True) is not False
    steps: Sequence[Mapping[str, Any]] = (
        custom_rule["steps"]
        if custom_rule is not None
        else eff_script.get(
            classification.error_class,
            PRESET_SCRIPTS["standard"].get(classification.error_class, [{"action": "next_leg"}]),
        )
    )
    if custom_rule is None and classification.error_class == "turn_limit" and classification.force_next_leg:
        if not steps or any(s.get("action") not in ("next_leg", "stop") for s in steps):
            steps = [{"action": "next_leg"}]
    for step in steps:
        act = step.get("action")
        if classification.failure_kind == CACHE_PAUSE_CODE and act not in ('next_leg', 'stop'):
            # The separate pause gate owns the finite cooldown. Do not rotate, retry or mutate the catalog.
            continue
        if act in ("cooldown_key", "mark_key_dead") and not oauth_fail:
            need = max(1, int(step.get("after_failures", 1) or 1))
            if auto_lock and max(1, int(consecutive_failures)) >= need:
                if act == "cooldown_key":
                    cd_secs = float(step.get("seconds", 15))
                    if step.get("respect_retry_after"):
                        ra = parse_retry_after_seconds(response_headers, now=ts)
                        if ra is not None:
                            cd_secs = ra
                    cd_ts = ts + cd_secs
                    t_status: Any = "cooldown"
                else:
                    cd_ts = 0.0
                    t_status = "reauth_required" if classification.is_oauth else "dead"
                    key_dead = True
                muts.append(
                    KeyMutation(cursor.current_cred_id, t_status, cd_ts, cursor.attempt_key_generation, not stale, stale)
                )
        elif act == "retry" and not key_dead and cursor.key_retry_count < int(step.get("times", 1)):
            delay_ms = compute_retry_delay_ms(step, cursor.key_retry_count)
            if new_tot >= MAX_TOTAL_ATTEMPTS:
                return ErrorScriptDecision(
                    "stop", base_cur, mutations=tuple(muts), cap_reached="max_total_attempts",
                    script_action="retry", matched_rule_id=r_id, matched_rule_name=r_name,
                )
            if new_leg >= MAX_ATTEMPTS_PER_LEG:
                return ErrorScriptDecision(
                    "next_leg", base_cur, mutations=tuple(muts), cap_reached="max_attempts_per_leg",
                    script_action="retry", matched_rule_id=r_id, matched_rule_name=r_name,
                )
            next_cur = replace(base_cur, key_retry_count=cursor.key_retry_count + 1)
            return ErrorScriptDecision(
                "retry", next_cur, mutations=tuple(muts), script_action="retry",
                retry_delay_ms=delay_ms, matched_rule_id=r_id, matched_rule_name=r_name,
            )
        elif act == "next_key":
            picked = _pick_next_key(
                available_keys, set(cursor.tried_key_ids), cursor.current_cred_id, ts, cursor.attempt_key_generation,
            )
            if picked is not None:
                if new_tot >= MAX_TOTAL_ATTEMPTS:
                    return ErrorScriptDecision(
                        "stop", base_cur, mutations=tuple(muts), cap_reached="max_total_attempts",
                        script_action="next_key", matched_rule_id=r_id, matched_rule_name=r_name,
                    )
                if new_leg >= MAX_ATTEMPTS_PER_LEG:
                    return ErrorScriptDecision(
                        "next_leg", base_cur, mutations=tuple(muts), cap_reached="max_attempts_per_leg",
                        script_action="next_key", matched_rule_id=r_id, matched_rule_name=r_name,
                    )
                nid, ngen = picked
                next_cur = ErrorScriptCursor(
                    cursor.leg_id, nid, ngen, (*cursor.tried_key_ids, nid), 0, new_leg, new_tot
                )
                return ErrorScriptDecision(
                    "next_key", next_cur, next_cred_id=nid, mutations=tuple(muts),
                    script_action="next_key", matched_rule_id=r_id, matched_rule_name=r_name,
                )
        elif act in ("next_leg", "stop"):
            cap = (
                "max_total_attempts"
                if new_tot >= MAX_TOTAL_ATTEMPTS
                else ("max_attempts_per_leg" if new_leg >= MAX_ATTEMPTS_PER_LEG else None)
            )
            return ErrorScriptDecision(
                "stop" if (act == "stop" or cap == "max_total_attempts") else "next_leg",
                base_cur,
                mutations=tuple(muts),
                cap_reached=cap,
                script_action=str(act),
                matched_rule_id=r_id,
                matched_rule_name=r_name,
            )
    cap = (
        "max_total_attempts"
        if new_tot >= MAX_TOTAL_ATTEMPTS
        else ("max_attempts_per_leg" if new_leg >= MAX_ATTEMPTS_PER_LEG else None)
    )
    return ErrorScriptDecision(
        "stop" if cap == "max_total_attempts" else "next_leg",
        base_cur,
        mutations=tuple(muts),
        cap_reached=cap,
        script_action="next_leg",
        matched_rule_id=r_id,
        matched_rule_name=r_name,
    )
