"""[ATOM] L2_domain/capability_and_gate — 7-step leg AND-gate evaluator and credential usability check
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: SnapshotLeg | Mapping, SnapshotProvider | Mapping | None, RequestProfile -> Outputs: GateResult, bool
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotLeg, SnapshotProvider
from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
from app.atoms.L2_domain.request_classifier import RequestProfile
from app.atoms.L2_domain.stream_health_guard import get_mid_stream_cooldown_until
from app.atoms.L2_domain.time_window_schedule import _as_utc, match_time_window
from app.atoms.L2_domain.turn_limit_policy import evaluate_turn_limit_gate, is_credential_turn_usable

CAPABILITY_KEYS: tuple[str, ...] = ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO")
PAUSED_GATE_REASONS: frozenset[str] = frozenset({
    "Leg đang tắt trên dây này",
    "Leg/Provider đang tạm dừng",
})
DEFAULT_SHORT_COOLDOWN_WAIT_S: float = 15.0
_CAP_ORDER = {k: i for i, k in enumerate(CAPABILITY_KEYS)}


def is_paused_gate_reason(reason: str | None) -> bool:
    return str(reason or "") in PAUSED_GATE_REASONS


@dataclass(frozen=True, slots=True)
class GateResult:
    allowed: bool
    reason: str = ""
    price_modifier: float = 1.0
    matched_window: str | None = None
    matched_window_id: str | None = None
    matched_window_label: str | None = None


GateDecision = GateResult


def _val(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _parse_json_field(obj: Any, key: str, expected: type) -> Any:
    raw = _val(obj, key)
    if raw is None:
        raw = _val(obj, f"{key}_json")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else expected()
        except json.JSONDecodeError:
            return expected()
    if expected is dict and isinstance(raw, Mapping):
        return raw
    if expected is list and isinstance(raw, (list, tuple)):
        return raw
    return expected()


def has_usable_credential(
    leg: SnapshotLeg | Mapping[str, Any],
    *,
    now_ts: float | None = None,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
    turn_usage: TurnUsageSnapshot | None = None,
) -> bool:
    ts = _as_utc(None)[1] if now_ts is None else float(now_ts)
    lid = str(_val(leg, "id", "") or "")
    for cred in _val(leg, "credentials", ()) or ():
        if not is_credential_turn_usable(cred, lid, turn_usage):
            continue
        status = str(_val(cred, "status", "")).lower()
        if status not in ("active", "cooldown"):
            continue
        cid = str(_val(cred, "cred_id") or _val(cred, "id") or "")
        cd_raw = _val(cred, "cooldown_until", 0.0)
        eff_cd = max(0.0 if cd_raw is None else float(cd_raw), get_mid_stream_cooldown_until(lid, cid, now=ts))
        if eff_cd <= ts or (eff_cd - ts) <= short_cooldown_wait_s:
            return True
    return False


def evaluate_leg_gate(
    leg: SnapshotLeg | Mapping[str, Any],
    provider: SnapshotProvider | Mapping[str, Any] | None,
    profile: RequestProfile | Mapping[str, Any],
    at_utc: datetime | float | int | None = None,
    *,
    short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
    turn_usage: TurnUsageSnapshot | None = None,
    chain_enabled: bool = True,
) -> GateResult:
    now_dt, now_ts = _as_utc(at_utc)
    if not chain_enabled:
        return GateResult(allowed=False, reason="Leg đang tắt trên dây này")
    prov_active = provider is not None and str(_val(provider, "status", "")).lower() == "active"
    if not prov_active or not bool(_val(leg, "enabled", False)):
        return GateResult(allowed=False, reason="Leg/Provider đang tạm dừng")
    q_raw = _val(provider, "quota_exhausted_until", 0.0)
    is_sub = str(_val(provider, "billing_mode", "")).lower() == "subscription"
    if is_sub and float(0.0 if q_raw is None else q_raw) > now_ts:
        return GateResult(allowed=False, reason="Hết quota subscription tới ngày reset")
    tl_ok, tl_reason = evaluate_turn_limit_gate(leg, provider, turn_usage)
    if not tl_ok:
        return GateResult(allowed=False, reason=tl_reason)
    pe = _val(provider, "extra", {})
    noauth_ok = isinstance(pe, Mapping) and bool(pe.get("auth_optional")) and not (_val(leg, "credentials", ()) or ())
    if not noauth_ok and not has_usable_credential(
        leg, now_ts=now_ts, short_cooldown_wait_s=short_cooldown_wait_s, turn_usage=turn_usage,
    ):
        if turn_usage is not None and has_usable_credential(leg, now_ts=now_ts, short_cooldown_wait_s=short_cooldown_wait_s):
            return GateResult(allowed=False, reason="Hết lượt prompt trên mọi key khả dụng")
        return GateResult(allowed=False, reason="Không có key/OAuth khả dụng")

    caps = _parse_json_field(leg, "capabilities", dict)
    req_caps = sorted(_val(profile, "required_capabilities", ()) or (), key=lambda c: (_CAP_ORDER.get(c, 999), c))
    for cap in req_caps:
        cap_cfg = caps.get(cap)
        if not isinstance(cap_cfg, Mapping) or not bool(cap_cfg.get("supported", True)):
            return GateResult(allowed=False, reason=f"Không có {cap}")
        if str(cap_cfg.get("mode", "allow")).lower() == "block":
            return GateResult(allowed=False, reason=f"{cap} Block")

    est_tokens = int(_val(profile, "estimated_context_tokens", 0) or 0)
    allow_ctx_raw = _val(leg, "allow_context_up_to")
    allow_ctx = 128000 if allow_ctx_raw is None else int(allow_ctx_raw)
    if est_tokens > allow_ctx:
        return GateResult(allowed=False, reason=f"Context {est_tokens} > {allow_ctx}")

    req_out = _val(profile, "requested_max_output")
    allow_out_raw = _val(leg, "allow_output_up_to")
    allow_out = 8192 if allow_out_raw is None else int(allow_out_raw)
    if req_out is not None and int(req_out) > allow_out:
        return GateResult(allowed=False, reason=f"Max output {int(req_out)} > {allow_out}")

    win = match_time_window(_parse_json_field(leg, "time_windows", list), at_utc=now_dt)
    if win is None:
        return GateResult(allowed=True)
    wid = str(win["id"]) if win.get("id") is not None else None
    wlabel = str(win["label"]) if win.get("label") is not None else None
    mwin = wid or wlabel
    if str(win.get("mode", "allow")).lower() == "block":
        return GateResult(
            allowed=False,
            reason=f"Khung giờ {wlabel or wid or 'window'} Block",
            matched_window=mwin,
            matched_window_id=wid,
            matched_window_label=wlabel,
        )
    mod_raw = win.get("modifier")
    return GateResult(
        allowed=True,
        price_modifier=1.0 if mod_raw is None else float(mod_raw),
        matched_window=mwin,
        matched_window_id=wid,
        matched_window_label=wlabel,
    )
