"""Unit tests for L2_domain/time_window_schedule."""
from __future__ import annotations

from datetime import datetime, timezone

from app.atoms.L2_domain.time_window_schedule import (
    match_time_window,
    validate_time_windows,
    windows_overlap,
)


def test_overnight_time_window_match_and_tz_offset() -> None:
    wins = [{"id": "night", "start_hour": 22, "end_hour": 4, "tz_offset": 7, "mode": "allow", "modifier": 0.5}]
    # 16:00 UTC == 23:00 UTC+7 -> inside [22, 04)
    matched = match_time_window(wins, at_utc=datetime(2026, 1, 1, 16, 0, tzinfo=timezone.utc))
    assert matched is not None and matched["id"] == "night"
    # 03:00 UTC == 10:00 UTC+7 -> outside [22, 04)
    assert match_time_window(wins, at_utc=datetime(2026, 1, 1, 3, 0, tzinfo=timezone.utc)) is None


def test_validate_and_overlap_checks() -> None:
    errs = validate_time_windows([{"start_hour": 25, "end_hour": 2}, {"start_hour": 1, "end_hour": 1}])
    assert len(errs) == 2
    assert windows_overlap([{"start_hour": 22, "end_hour": 4}, {"start_hour": 3, "end_hour": 5}]) is True
    assert windows_overlap([{"start_hour": 9, "end_hour": 12}, {"start_hour": 12, "end_hour": 15}]) is False
