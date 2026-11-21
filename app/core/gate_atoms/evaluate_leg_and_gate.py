"""[ATOM] core/gate_atoms/evaluate_leg_and_gate — Phép AND tổng hợp mọi thuộc tính cổng của 1 leg.
CLI: internal (via routing_engine & simulate) | Tool: none | Spec: DESIGN.md §2, BACKEND-PLAN.md §5.3 (BI-04)
Tx: none | Inputs: (leg, provider, profile, credentials, at_utc) -> Outputs: GateDecision"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.gate_atoms.gate_capabilities_and_limits import check_capabilities_and_limits
from app.core.gate_atoms.gate_status_and_quota import check_status_and_quota
from app.core.gate_atoms.gate_time_windows import check_time_windows


@dataclass(frozen=True)
class GateDecision:
    """Kết quả đánh giá phép AND cổng thuộc tính của 1 leg."""

    passed: bool
    reason: str
    price_modifier: float = 1.0


def evaluate_leg_gate(
    leg: dict[str, Any],
    provider: dict[str, Any],
    profile: RequestProfile,
    credentials: list[dict[str, Any]] | None = None,
    at_utc: datetime | None = None,
    override_local_hour: int | None = None,
    skip_credential_check: bool = False,
) -> GateDecision:
    """Đánh giá phép AND của tất cả điều kiện cổng trên leg."""
    utc_dt = at_utc or datetime.now(timezone.utc)
    ok_status, reason_status = check_status_and_quota(
        leg, provider, credentials, utc_dt.timestamp(), skip_credential_check=skip_credential_check
    )
    if not ok_status:
        return GateDecision(passed=False, reason=reason_status)

    ok_caps, reason_caps = check_capabilities_and_limits(leg, profile)
    if not ok_caps:
        return GateDecision(passed=False, reason=reason_caps)

    ok_win, reason_win, modifier = check_time_windows(
        leg.get("time_windows") or [], at_utc=utc_dt, override_local_hour=override_local_hour
    )
    if not ok_win:
        return GateDecision(passed=False, reason=reason_win)

    return GateDecision(passed=True, reason="", price_modifier=modifier)
