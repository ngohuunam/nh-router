"""[ATOM] L2_domain/turn_limit_policy — 3-level per-prompt turn limit AND-gate, reactive detector, and scope resolver
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: Snapshot/Mapping entities, TurnUsageSnapshot, failure body -> Outputs: gate tuple, bool, scope
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Literal

from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
from app.atoms.L2_domain.error_script_evidence import confirmed_terminal_turn_limit

DEFAULT_TURN_LIMIT_MARKERS: tuple[str, ...] = (
    "max turns", "max_turns", "turn limit", "turn_limit", "turns limit",
    "maximum number of turns", "exceeded the maximum number of turns",
    "too many turns", "too many tool calls", "maximum tool calls",
    "prompt turn limit", "conversation turn limit", "max steps per prompt",
    "step limit exceeded", "对话轮次", "轮数限制", "超过最大轮数",
)


def _val(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def is_turn_limit_error(
    status_code: int | None,
    body_text: str,
    custom_patterns: Sequence[str] | str | None = (),
    *,
    sse_terminal: bool = False, terminal_error: Any = None,
) -> bool:
    allowed = (None, 0, 400, 403, 429, 502) if sse_terminal else (None, 0, 400, 403, 429)
    if status_code not in allowed:
        return False
    text = str(body_text or "").strip()
    if sse_terminal:
        if not text or not confirmed_terminal_turn_limit(terminal_error, status_code=status_code):
            return False
        try:
            if json.loads(text) is not None:
                return False
        except (ValueError, RecursionError):
            pass
        return True
    if not text:
        return False
    low = text.lower()
    raw_custom = (custom_patterns,) if isinstance(custom_patterns, str) else (custom_patterns or ())
    for pat in (*DEFAULT_TURN_LIMIT_MARKERS, *(str(p or "").strip() for p in raw_custom)):
        if not pat:
            continue
        if pat.startswith("re:"):
            rx_body = pat[3:].strip()
            if not rx_body:
                continue
            try:
                if re.search(rx_body, text, re.IGNORECASE):
                    return True
            except re.error:
                continue
        elif pat.lower() in low:
            return True
    return False


def _entity_scope(obj: Any) -> Literal["turn", "session"]:
    raw = str(_val(obj, "turn_limit_scope", "turn") or "turn").strip().lower()
    return "session" if raw == "session" else "turn"


_REACTIVE_FIELD = {
    ("turn", "provider"): "exhausted_providers",
    ("turn", "leg"): "exhausted_legs",
    ("turn", "credential"): "exhausted_creds",
    ("session", "provider"): "exhausted_session_providers",
    ("session", "leg"): "exhausted_session_legs",
    ("session", "credential"): "exhausted_session_creds",
}


def with_reactive_exhaust(
    usage: TurnUsageSnapshot | None, scope: str, entity_id: str, *, limit_scope: str = "turn",
) -> TurnUsageSnapshot:
    base = usage if usage is not None else TurnUsageSnapshot()
    eid = str(entity_id or "").strip()
    lscope = "session" if str(limit_scope or "turn").strip().lower() == "session" else "turn"
    field = _REACTIVE_FIELD.get((lscope, scope))
    if not eid or not field:
        return base
    return replace(base, **{field: getattr(base, field) | {eid}})


def parse_sim_failure(raw: Mapping[str, Any]) -> tuple[int, str, str]:
    ec_raw = str(raw.get("error_class") or "").strip()
    sc_raw = raw.get("status_code")
    if sc_raw is None:
        sc = {"5xx": 500, "429": 429, "4xx": 400, "key_exhausted": 402, "turn_limit": 429}.get(ec_raw, 500)
    else:
        if isinstance(sc_raw, bool):
            raise ValueError("simulated_failures[].status_code must be int")
        try:
            sc = sc_raw if isinstance(sc_raw, int) else int(str(sc_raw).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"simulated_failures[].status_code must be int: {sc_raw!r}") from exc
    body = str(raw.get("body_text", ""))
    if ec_raw == "turn_limit" and not body:
        body = "prompt turn limit exceeded"
    return sc, ec_raw, body


def evaluate_turn_limit_gate(
    leg: Any,
    provider: Any,
    turn_usage: TurnUsageSnapshot | None,
) -> tuple[bool, str]:
    if turn_usage is None:
        return True, ""
    pid = str(_val(provider, "id", "") or _val(leg, "provider_id", "") or "")
    p_scope = _entity_scope(provider)
    p_lbl = "phiên" if p_scope == "session" else "prompt"
    if pid and turn_usage.is_provider_exhausted(pid, scope=p_scope):
        return False, f"Provider hết lượt {p_lbl} (upstream chặn)"
    p_allow = _val(provider, "allow_requests_per_turn")
    p_max = _val(provider, "max_requests_per_turn")
    if p_allow is not None:
        p_used = turn_usage.provider_used(pid, scope=p_scope)
        if p_used >= int(p_allow):
            cap_disp = int(p_max) if p_max is not None else int(p_allow)
            return False, f"Hết lượt {p_lbl} Provider ({p_used}/{cap_disp}, xoay ở {int(p_allow)})"

    lid = str(_val(leg, "id", "") or "")
    l_scope = _entity_scope(leg)
    l_lbl = "phiên" if l_scope == "session" else "prompt"
    if lid and turn_usage.is_leg_exhausted(lid, scope=l_scope):
        return False, f"Leg hết lượt {l_lbl} (upstream chặn)"
    l_allow = _val(leg, "allow_requests_per_turn")
    l_max = _val(leg, "max_requests_per_turn")
    if l_allow is not None:
        l_used = turn_usage.leg_used(lid, scope=l_scope)
        if l_used >= int(l_allow):
            cap_disp = int(l_max) if l_max is not None else int(l_allow)
            return False, f"Hết lượt {l_lbl} Leg ({l_used}/{cap_disp}, xoay ở {int(l_allow)})"
    return True, ""


def is_credential_turn_usable(
    cred: Any,
    leg_id: str,
    turn_usage: TurnUsageSnapshot | None,
) -> bool:
    if turn_usage is None:
        return True
    cid = str(_val(cred, "cred_id") or _val(cred, "id") or "")
    c_scope = _entity_scope(cred)
    if cid and turn_usage.is_cred_exhausted(cid, scope=c_scope):
        return False
    c_allow = _val(cred, "allow_requests_per_turn")
    if c_allow is not None:
        kfp = str(_val(cred, "key_fingerprint", "") or "")
        if turn_usage.cred_used(cid, leg_id=leg_id, key_fingerprint=kfp, scope=c_scope) >= int(c_allow):
            return False
    return True


def resolve_reactive_exhaust_target(
    provider: Any,
    leg: Any,
    cred: Any,
) -> tuple[Literal["provider", "leg", "credential"], str, Literal["turn", "session"]]:
    if _val(provider, "allow_requests_per_turn") is not None:
        pid = str(_val(provider, "id", "") or _val(leg, "provider_id", "") or "")
        return "provider", pid, _entity_scope(provider)
    if _val(leg, "allow_requests_per_turn") is not None and _val(cred, "allow_requests_per_turn") is None:
        return "leg", str(_val(leg, "id", "") or ""), _entity_scope(leg)
    return "credential", str(_val(cred, "cred_id") or _val(cred, "id") or ""), _entity_scope(cred)


def resolve_reactive_exhaust_scope(
    provider: Any,
    leg: Any,
    cred: Any,
) -> tuple[Literal["provider", "leg", "credential"], str]:
    level, eid, _ = resolve_reactive_exhaust_target(provider, leg, cred)
    return level, eid


def classify_turn_limit_gate_reason(reason: str) -> str:
    low = str(reason or "").lower()
    if "hết lượt prompt" not in low and "hết lượt phiên" not in low and "prompt turn limit" not in low:
        return ""
    if "provider" in low:
        return "provider"
    if "key" in low or "credential" in low:
        return "credential"
    return "leg"


def is_leg_stop_on_turn_limit(leg: Any) -> bool:
    es = _val(leg, "error_script")
    if isinstance(es, str):
        if not es.strip():
            return False
        try:
            es = json.loads(es)
        except json.JSONDecodeError:
            return False
    if not isinstance(es, Mapping):
        return False
    steps = es.get("turn_limit")
    if not isinstance(steps, Sequence) or isinstance(steps, (str, bytes)):
        return False
    return any(
        (isinstance(s, Mapping) and str(s.get("action") or "").strip().lower() in {"stop", "return_400"})
        or (isinstance(s, str) and s.strip().lower() in {"stop", "return_400"})
        for s in steps
    )


def is_template_stop_on_turn_limit(template: Any) -> bool:
    return bool(_val(template, "stop_on_turn_limit", False))


def build_turn_limit_400_payload(
    reason: str,
    *,
    leg_id: str = "",
    template_name: str = "",
) -> tuple[str, dict[str, Any]]:
    detail = str(reason or "Đã chạm giới hạn lượt/prompt").strip()
    msg = (
        f"Dừng định tuyến (HTTP 400 — bật chặn hết lượt theo dây): {detail}. "
        "Hãy nén ngữ cảnh (/compress, /compact) hoặc mở phiên mới (/new)."
    )
    err_obj: dict[str, Any] = {
        "message": msg,
        "type": "invalid_request_error",
        "code": "session_turn_limit_exceeded",
    }
    if leg_id:
        err_obj["leg_id"] = leg_id
    if template_name:
        err_obj["template"] = template_name
    return msg, {"error": err_obj}
