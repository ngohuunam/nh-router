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

from app.atoms.L2_domain.error_script_rules import (
    MAX_ATTEMPTS_PER_LEG,
    MAX_TOTAL_ATTEMPTS,
    PRESET_SCRIPTS,
    ErrorScriptCursor,
    ErrorScriptDecision,
    FailureClassification,
    KeyMutation,
)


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
    script: Mapping[str, Sequence[Mapping[str, Any]]] | None,
    available_keys: Sequence[Any] = (),
    *,
    current_key_generation: int | None = None,
    now: float | None = None,
) -> ErrorScriptDecision:
    ts = time.time() if now is None else float(now)
    new_leg = cursor.leg_attempts + 1
    new_tot = cursor.total_attempts + 1
    base_cur = replace(cursor, leg_attempts=new_leg, total_attempts=new_tot)
    if classification.force_stop:
        return ErrorScriptDecision("stop", base_cur, script_action="stop")
    if classification.force_next_leg and classification.error_class != "turn_limit":
        cap = "max_total_attempts" if new_tot >= MAX_TOTAL_ATTEMPTS else None
        return ErrorScriptDecision(
            "stop" if cap else "next_leg",
            base_cur,
            provider_quota_until=classification.quota_exhausted_until,
            cap_reached=cap,
            script_action="next_leg",
        )
    oauth_fail = classification.failure_kind == "credential_failure" and classification.is_oauth
    stale = current_key_generation is not None and int(current_key_generation) != cursor.attempt_key_generation
    muts: list[KeyMutation] = (
        [KeyMutation(cursor.current_cred_id, "reauth_required", 0.0, cursor.attempt_key_generation, not stale, stale)]
        if oauth_fail
        else []
    )
    key_dead = oauth_fail
    eff_script = script or PRESET_SCRIPTS["standard"]
    steps: Sequence[Mapping[str, Any]] = eff_script.get(
        classification.error_class,
        PRESET_SCRIPTS["standard"].get(classification.error_class, [{"action": "next_leg"}]),
    )
    if classification.error_class == "turn_limit" and classification.force_next_leg:
        if not steps or any(s.get("action") not in ("next_leg", "stop") for s in steps):
            steps = [{"action": "next_leg"}]
    for step in steps:
        act = step.get("action")
        if act in ("cooldown_key", "mark_key_dead") and not oauth_fail:
            cd_ts = ts + float(step.get("seconds", 15)) if act == "cooldown_key" else 0.0
            t_status = "cooldown" if act == "cooldown_key" else "dead"
            muts.append(
                KeyMutation(cursor.current_cred_id, t_status, cd_ts, cursor.attempt_key_generation, not stale, stale)
            )
            if act == "mark_key_dead":
                key_dead = True
        elif act == "retry" and not key_dead and cursor.key_retry_count < int(step.get("times", 1)):
            if new_tot >= MAX_TOTAL_ATTEMPTS:
                return ErrorScriptDecision(
                    "stop", base_cur, mutations=tuple(muts), cap_reached="max_total_attempts", script_action="retry"
                )
            if new_leg >= MAX_ATTEMPTS_PER_LEG:
                return ErrorScriptDecision(
                    "next_leg", base_cur, mutations=tuple(muts), cap_reached="max_attempts_per_leg", script_action="retry"
                )
            next_cur = replace(base_cur, key_retry_count=cursor.key_retry_count + 1)
            return ErrorScriptDecision("retry", next_cur, mutations=tuple(muts), script_action="retry")
        elif act == "next_key":
            picked = _pick_next_key(
                available_keys,
                set(cursor.tried_key_ids),
                cursor.current_cred_id,
                ts,
                cursor.attempt_key_generation,
            )
            if picked is not None:
                if new_tot >= MAX_TOTAL_ATTEMPTS:
                    return ErrorScriptDecision(
                        "stop",
                        base_cur,
                        mutations=tuple(muts),
                        cap_reached="max_total_attempts",
                        script_action="next_key",
                    )
                if new_leg >= MAX_ATTEMPTS_PER_LEG:
                    return ErrorScriptDecision(
                        "next_leg",
                        base_cur,
                        mutations=tuple(muts),
                        cap_reached="max_attempts_per_leg",
                        script_action="next_key",
                    )
                nid, ngen = picked
                next_cur = ErrorScriptCursor(
                    cursor.leg_id, nid, ngen, (*cursor.tried_key_ids, nid), 0, new_leg, new_tot
                )
                return ErrorScriptDecision(
                    "next_key", next_cur, next_cred_id=nid, mutations=tuple(muts), script_action="next_key"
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
    )
