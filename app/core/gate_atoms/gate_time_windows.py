"""[ATOM] core/gate_atoms/gate_time_windows — Kiểm tra khung giờ giá (hỗ trợ qua nửa đêm) & price_modifier.
CLI: internal (via gate & simulate) | Tool: none | Spec: BACKEND-PLAN.md §5.3 (BI-07)
Tx: none | Inputs: (time_windows, at_utc: datetime) -> Outputs: tuple[bool, str, float]"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _hour_in_window(local_hour: int, start_hour: int, end_hour: int) -> bool:
    if start_hour < end_hour:
        return start_hour <= local_hour < end_hour
    if start_hour > end_hour:
        return local_hour >= start_hour or local_hour < end_hour
    return False


def check_time_windows(
    time_windows: list[dict[str, Any]],
    at_utc: datetime | None = None,
    override_local_hour: int | None = None,
) -> tuple[bool, str, float]:
    """Đánh giá khung giờ giá của leg; trả về (allowed, block_reason, price_modifier)."""
    utc_dt = at_utc or datetime.now(timezone.utc)
    for win in time_windows or []:
        tz_offset = float(win.get("tz_offset", 7.0))
        local_hour = (
            override_local_hour
            if override_local_hour is not None
            else int((utc_dt.hour + tz_offset) % 24)
        )
        start_h = int(win.get("start_hour", 0))
        end_h = int(win.get("end_hour", 0))
        if _hour_in_window(local_hour, start_h, end_h):
            mode = str(win.get("mode", "allow")).lower()
            label = str(win.get("label") or win.get("id") or f"{start_h}h-{end_h}h")
            if mode == "block":
                return False, f"Khung giờ {label} Block", 1.0
            return True, "", float(win.get("modifier", 1.0))

    return True, "", 1.0
