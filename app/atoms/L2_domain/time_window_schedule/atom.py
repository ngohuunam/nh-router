"""[ATOM] L2_domain/time_window_schedule — UTC/local time-window matching, validation, and overlap checks
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: time_windows, at_utc -> Outputs: Mapping | list[str] | bool
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any

DEFAULT_TZ_OFFSET: float = 7.0


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _as_utc(at_utc: datetime | float | int | None) -> tuple[datetime, float]:
    if at_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(at_utc, datetime):
        dt = at_utc.replace(tzinfo=timezone.utc) if at_utc.tzinfo is None else at_utc.astimezone(timezone.utc)
    elif _is_num(at_utc):
        dt = datetime.fromtimestamp(float(at_utc), tz=timezone.utc)
    else:
        raise TypeError(f"Unsupported at_utc type: {type(at_utc).__name__}")
    return dt, dt.timestamp()


def _window_matches_local_hour(win: Mapping[str, Any], local_hour: float) -> bool:
    sh_raw, eh_raw = win.get("start_hour"), win.get("end_hour")
    if not (_is_num(sh_raw) and _is_num(eh_raw)):
        return False
    sh, eh = float(sh_raw), float(eh_raw)
    if sh == eh:
        return False
    return (sh <= local_hour < eh) if sh < eh else (local_hour >= sh or local_hour < eh)


def match_time_window(
    time_windows: Sequence[Mapping[str, Any]],
    at_utc: datetime | float | int | None = None,
) -> Mapping[str, Any] | None:
    if not time_windows:
        return None
    now_dt, _ = _as_utc(at_utc)
    for win in time_windows:
        if not isinstance(win, Mapping):
            continue
        tz_raw = win.get("tz_offset")
        if tz_raw is not None and not _is_num(tz_raw):
            continue
        tz = DEFAULT_TZ_OFFSET if tz_raw is None else float(tz_raw)
        local_dt = now_dt + timedelta(hours=tz)
        local_hour = (
            local_dt.hour
            + local_dt.minute / 60.0
            + local_dt.second / 3600.0
            + local_dt.microsecond / 3_600_000_000.0
        )
        if _window_matches_local_hour(win, local_hour):
            return win
    return None


def _window_utc_intervals(win: Mapping[str, Any]) -> list[tuple[float, float]]:
    sh, eh = float(win["start_hour"]), float(win["end_hour"])
    tz_raw = win.get("tz_offset")
    tz = DEFAULT_TZ_OFFSET if tz_raw is None else float(tz_raw)
    duration = (eh - sh) if sh < eh else ((24.0 - sh) + eh)
    if duration <= 0.0:
        return []
    if duration >= 24.0:
        return [(0.0, 24.0)]
    start_utc = (sh - tz) % 24.0
    end_utc = start_utc + duration
    return [(start_utc, end_utc)] if end_utc <= 24.0 else [(start_utc, 24.0), (0.0, end_utc - 24.0)]


def _intervals_overlap(ivs_a: list[tuple[float, float]], ivs_b: list[tuple[float, float]]) -> bool:
    return any(max(a0, b0) + 1e-9 < min(a1, b1) for a0, a1 in ivs_a for b0, b1 in ivs_b)


def validate_time_windows(windows: Sequence[Mapping[str, Any]]) -> list[str]:
    errors: list[str] = []
    intervals_list: list[tuple[int, list[tuple[float, float]]]] = []
    for idx, win in enumerate(windows or ()):
        if not isinstance(win, Mapping):
            errors.append(f"window[{idx}] must be an object")
            continue
        sh_raw, eh_raw = win.get("start_hour"), win.get("end_hour")
        if not _is_num(sh_raw) or not _is_num(eh_raw):
            errors.append(f"window[{idx}] start_hour/end_hour must be numbers")
            continue
        sh, eh = float(sh_raw), float(eh_raw)
        if not (0.0 <= sh < 24.0) or not (0.0 <= eh <= 24.0) or sh == eh:
            errors.append(f"window[{idx}] invalid hour range [{sh}, {eh})")
            continue
        tz_raw = win.get("tz_offset")
        if tz_raw is not None and (not _is_num(tz_raw) or not (-12.0 <= float(tz_raw) <= 14.0)):
            errors.append(f"window[{idx}] tz_offset must be in [-12, 14]")
            continue
        mode = str(win.get("mode", "allow")).lower()
        if mode not in {"allow", "block"}:
            errors.append(f"window[{idx}] invalid mode {mode!r}")
            continue
        mod_raw = win.get("modifier", 1.0)
        if mod_raw is not None and (not _is_num(mod_raw) or float(mod_raw) < 0.0):
            errors.append(f"window[{idx}] modifier must be >= 0")
            continue
        intervals_list.append((idx, _window_utc_intervals(win)))
    for i, (idx_a, ivs_a) in enumerate(intervals_list):
        for idx_b, ivs_b in intervals_list[i + 1 :]:
            if _intervals_overlap(ivs_a, ivs_b):
                errors.append(f"window[{idx_a}] overlaps window[{idx_b}]")
    return errors


def windows_overlap(windows: Sequence[Mapping[str, Any]]) -> bool:
    intervals_list: list[list[tuple[float, float]]] = []
    for win in windows or ():
        if not isinstance(win, Mapping):
            continue
        sh_raw, eh_raw, tz_raw = win.get("start_hour"), win.get("end_hour"), win.get("tz_offset")
        if not (_is_num(sh_raw) and _is_num(eh_raw)) or float(sh_raw) == float(eh_raw):
            continue
        if tz_raw is not None and not _is_num(tz_raw):
            continue
        intervals_list.append(_window_utc_intervals(win))
    for i, ivs_a in enumerate(intervals_list):
        for ivs_b in intervals_list[i + 1 :]:
            if _intervals_overlap(ivs_a, ivs_b):
                return True
    return False
