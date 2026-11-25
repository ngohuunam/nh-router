"""[ATOM] L2_domain/turn_limit_policy — 3-level per-prompt turn limit AND-gate, reactive detector, and scope resolver
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: Snapshot/Mapping entities, TurnUsageSnapshot, failure body -> Outputs: gate tuple, bool, scope
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot

DEFAULT_TURN_LIMIT_MARKERS: tuple[str, ...] = (
    "max turns",
    "max_turns",
    "turn limit",
    "turn_limit",
    "turns limit",
    "maximum number of turns",
    "exceeded the maximum number of turns",
    "too many turns",
    "too many tool calls",
    "maximum tool calls",
    "prompt turn limit",
    "conversation turn limit",
    "max steps per prompt",
    "step limit exceeded",
    "对话轮次",
    "轮数限制",
    "超过最大轮数",
)


def _val(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def is_turn_limit_error(
    status_code: int | None,
    body_text: str,
    custom_patterns: Sequence[str] = (),
) -> bool:
    if status_code not in (None, 0, 400, 403, 429):
        return False
    text = str(body_text or "").strip()
    if not text:
        return False
    low = text.lower()
    for pat in (*DEFAULT_TURN_LIMIT_MARKERS, *(str(p or "").strip() for p in custom_patterns)):
        if not pat:
            continue
        if pat.startswith("re:"):
            try:
                if re.search(pat[3:], text, re.IGNORECASE):
                    return True
            except re.error:
                continue
        elif pat.lower() in low:
            return True
    return False


def evaluate_turn_limit_gate(
    leg: Any,
    provider: Any,
    turn_usage: TurnUsageSnapshot | None,
) -> tuple[bool, str]:
    if turn_usage is None:
        return True, ""
    pid = str(_val(provider, "id", "") or _val(leg, "provider_id", "") or "")
    if pid and turn_usage.is_provider_exhausted(pid):
        return False, "Provider hết lượt prompt (upstream chặn)"
    p_allow = _val(provider, "allow_requests_per_turn")
    p_max = _val(provider, "max_requests_per_turn")
    if p_allow is not None:
        p_used = turn_usage.provider_used(pid)
        if p_used >= int(p_allow):
            cap_disp = int(p_max) if p_max is not None else int(p_allow)
            return False, f"Hết lượt prompt Provider ({p_used}/{cap_disp}, xoay ở {int(p_allow)})"

    lid = str(_val(leg, "id", "") or "")
    if lid and turn_usage.is_leg_exhausted(lid):
        return False, "Leg hết lượt prompt (upstream chặn)"
    l_allow = _val(leg, "allow_requests_per_turn")
    l_max = _val(leg, "max_requests_per_turn")
    if l_allow is not None:
        l_used = turn_usage.leg_used(lid)
        if l_used >= int(l_allow):
            cap_disp = int(l_max) if l_max is not None else int(l_allow)
            return False, f"Hết lượt prompt Leg ({l_used}/{cap_disp}, xoay ở {int(l_allow)})"
    return True, ""


def is_credential_turn_usable(
    cred: Any,
    leg_id: str,
    turn_usage: TurnUsageSnapshot | None,
) -> bool:
    if turn_usage is None:
        return True
    cid = str(_val(cred, "cred_id") or _val(cred, "id") or "")
    if cid and turn_usage.is_cred_exhausted(cid):
        return False
    c_allow = _val(cred, "allow_requests_per_turn")
    if c_allow is not None:
        kfp = str(_val(cred, "key_fingerprint", "") or "")
        if turn_usage.cred_used(cid, leg_id=leg_id, key_fingerprint=kfp) >= int(c_allow):
            return False
    return True


def resolve_reactive_exhaust_scope(
    provider: Any,
    leg: Any,
    cred: Any,
) -> tuple[Literal["provider", "leg", "credential"], str]:
    if _val(provider, "allow_requests_per_turn") is not None:
        return "provider", str(_val(provider, "id", "") or _val(leg, "provider_id", "") or "")
    if _val(leg, "allow_requests_per_turn") is not None and _val(cred, "allow_requests_per_turn") is None:
        return "leg", str(_val(leg, "id", "") or "")
    return "credential", str(_val(cred, "cred_id") or _val(cred, "id") or "")


def classify_turn_limit_gate_reason(reason: str) -> str:
    low = str(reason or "").lower()
    if "hết lượt prompt" not in low and "prompt turn limit" not in low:
        return ""
    if "provider" in low:
        return "provider"
    if "key" in low or "credential" in low:
        return "credential"
    return "leg"
