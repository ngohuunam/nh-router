"""[ATOM] core/gate_atoms/gate_status_and_quota — Kiểm tra provider/leg active, subscription quota & credentials.
CLI: internal (via gate & simulate) | Tool: none | Spec: BACKEND-PLAN.md §5.3, UI-SPEC.md §12
Tx: none | Inputs: (leg, provider, credentials, now_ts) -> Outputs: tuple[bool, str]"""
from __future__ import annotations

from typing import Any

_SHORT_COOLDOWN_WAIT_S = 15.0


def check_status_and_quota(
    leg: dict[str, Any],
    provider: dict[str, Any],
    credentials: list[dict[str, Any]] | None,
    now_ts: float,
    skip_credential_check: bool = False,
) -> tuple[bool, str]:
    """Kiểm tra provider active, leg enabled, subscription quota chưa cạn và còn credential khả dụng."""
    if not provider or provider.get("status") == "paused":
        return False, "Provider đang tạm dừng"
    if not leg.get("enabled", True):
        return False, "Leg đang tạm dừng"

    if (
        provider.get("billing_mode") == "subscription"
        and float(provider.get("quota_exhausted_until") or 0.0) > now_ts
    ):
        return False, "Hết quota subscription tới ngày reset"

    if skip_credential_check:
        return True, ""

    creds = credentials or []
    if not creds:
        return False, "Không có key/OAuth khả dụng"

    for cred in creds:
        status = cred.get("status", "active")
        cooldown_until = float(cred.get("cooldown_until") or 0.0)
        if status == "active":
            return True, ""
        if status == "cooldown" and (cooldown_until - now_ts) <= _SHORT_COOLDOWN_WAIT_S:
            return True, ""

    return False, "Không có key/OAuth khả dụng"
