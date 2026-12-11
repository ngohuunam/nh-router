"""[ATOM] L0_foundation/time_lock_policy — Pure daily time-lock validation and evaluation
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: hook Mapping, UTC datetime or timestamp -> Outputs: normalized dict, bool
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    try:
        number = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number")
    return number


def normalize_time_lock(hook: Mapping[str, Any]) -> dict[str, Any]:
    """Return independent normalized policy fields, rejecting malformed policies."""
    if not isinstance(hook, Mapping):
        raise ValueError("time_lock must be an object")
    mode = hook.get("mode", "allow")
    if not isinstance(mode, str) or mode not in ("allow", "block"):
        raise ValueError("time_lock.mode must be allow or block")
    raw = hook.get("time_windows")
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence) or not raw:
        raise ValueError("time_lock.time_windows must be a non-empty list")
    windows: list[dict[str, float]] = []
    for entry in raw:
        if not isinstance(entry, Mapping):
            raise ValueError("time_lock.time_windows entries must be objects")
        start = _number(entry.get("start_hour"), "time_lock.start_hour")
        end = _number(entry.get("end_hour"), "time_lock.end_hour")
        offset = _number(entry.get("tz_offset", 7), "time_lock.tz_offset")
        if not 0 <= start < 24 or not 0 <= end <= 24 or start == end:
            raise ValueError("time_lock hours require 0 <= start < 24, 0 <= end <= 24 and unequal endpoints")
        if not -12 <= offset <= 14:
            raise ValueError("time_lock.tz_offset must be between -12 and 14 inclusively")
        windows.append({"start_hour": start, "end_hour": end, "tz_offset": offset})
    return {"mode": mode, "time_windows": windows}


def time_lock_allows(hook: Mapping[str, Any], at_utc: datetime | float | int | None = None) -> bool:
    """Evaluate the window union; invalid policy or clock input always denies."""
    try:
        policy = normalize_time_lock(hook)
        if at_utc is None:
            instant = datetime.now(timezone.utc)
        elif isinstance(at_utc, datetime):
            instant = at_utc.replace(tzinfo=timezone.utc) if at_utc.tzinfo is None else at_utc.astimezone(timezone.utc)
        else:
            instant = datetime.fromtimestamp(_number(at_utc, "at_utc"), timezone.utc)
        matched = False
        for window in policy["time_windows"]:
            local = instant + timedelta(hours=window["tz_offset"])
            hour = local.hour + local.minute / 60 + local.second / 3600 + local.microsecond / 3_600_000_000
            start, end = window["start_hour"], window["end_hour"]
            inside = start <= hour < end if start < end else hour >= start or hour < end
            matched = matched or inside
        return matched if policy["mode"] == "allow" else not matched
    except (ValueError, TypeError, OverflowError, OSError):
        return False
