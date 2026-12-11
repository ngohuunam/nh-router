"""Contract tests for daily time-lock normalization and UTC evaluation."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone

import pytest

from app.atoms.L0_foundation.time_lock_policy import normalize_time_lock, time_lock_allows


def _policy(mode: str = "allow") -> dict:
    return {"mode": mode, "time_windows": [{"start_hour": 9, "end_hour": 11}, {"start_hour": 13, "end_hour": 17}]}


def test_normalization_defaults_and_independent_copy() -> None:
    raw = {"type": "hook", "hook_type": "time_lock", "id": "h1", "time_windows": [{"start_hour": 9.5, "end_hour": 24}]}
    before = deepcopy(raw)
    result = normalize_time_lock(raw)
    assert result == {"mode": "allow", "time_windows": [{"start_hour": 9.5, "end_hour": 24, "tz_offset": 7}]}
    result["time_windows"][0]["start_hour"] = 0
    assert raw == before


@pytest.mark.parametrize("hour,minute,allowed", [(1, 59, False), (2, 0, True), (3, 59, True), (4, 0, False),
                                                   (5, 59, False), (6, 0, True), (9, 59, True), (10, 0, False)])
def test_multiple_windows_union_and_exact_boundaries(hour: int, minute: int, allowed: bool) -> None:
    instant = datetime(2026, 12, 7, hour, minute, tzinfo=timezone.utc)
    assert time_lock_allows(_policy(), instant) is allowed
    assert time_lock_allows(_policy("block"), instant.timestamp()) is (not allowed)
    assert time_lock_allows(_policy(), instant.replace(tzinfo=None)) is allowed


def test_overnight_fractional_offsets_overlap_and_end24() -> None:
    overnight = {"time_windows": [{"start_hour": 22, "end_hour": 2, "tz_offset": 5.5}]}
    assert time_lock_allows(overnight, datetime(2026, 12, 7, 16, 30, tzinfo=timezone.utc))
    assert time_lock_allows(overnight, datetime(2026, 12, 7, 20, 29, 59, tzinfo=timezone.utc))
    assert not time_lock_allows(overnight, datetime(2026, 12, 7, 20, 30, tzinfo=timezone.utc))
    half_hour = {"time_windows": [{"start_hour": 9.5, "end_hour": 10.25, "tz_offset": 0}]}
    assert time_lock_allows(half_hour, datetime(2026, 12, 7, 9, 30))
    assert not time_lock_allows(half_hour, datetime(2026, 12, 7, 10, 15))
    all_day = {"time_windows": [{"start_hour": 0, "end_hour": 24, "tz_offset": -3}]}
    assert time_lock_allows(all_day, 0)
    assert time_lock_allows(all_day)
    overlap = {"time_windows": [{"start_hour": 9, "end_hour": 11}, {"start_hour": 10, "end_hour": 12}]}
    assert time_lock_allows(overlap, datetime(2026, 12, 7, 4, 30))


@pytest.mark.parametrize("patch", [{"mode": "ALLOW"}, {"mode": ""}, {"mode": None}, {"mode": True},
                                   {"time_windows": []}, {"time_windows": None}, {"time_windows": "[]"},
                                   {"time_windows": [None]}, {"time_windows": [{}]}])
def test_invalid_policy_is_rejected_and_fails_closed(patch: dict) -> None:
    bad = {**_policy(), **patch}
    with pytest.raises(ValueError):
        normalize_time_lock(bad)
    assert not time_lock_allows(bad, 0)


@pytest.mark.parametrize("field,value", [("start_hour", True), ("start_hour", "9"), ("start_hour", -1),
                                         ("start_hour", 24), ("start_hour", float("nan")),
                                         ("end_hour", 25), ("end_hour", -1), ("end_hour", 9),
                                         ("end_hour", float("inf")), ("tz_offset", True),
                                         ("tz_offset", "7"), ("tz_offset", None), ("tz_offset", 24),
                                         ("tz_offset", -25), ("tz_offset", -12.01), ("tz_offset", 14.01), ("tz_offset", float("nan"))])
def test_invalid_numeric_fields(field: str, value: object) -> None:
    bad = {"time_windows": [{"start_hour": 9, "end_hour": 11, field: value}]}
    with pytest.raises(ValueError):
        normalize_time_lock(bad)
    assert not time_lock_allows(bad)


@pytest.mark.parametrize("at_utc", [True, "now", float("nan"), float("inf"), 10**100])
def test_invalid_evaluation_time_fails_closed(at_utc: object) -> None:
    assert not time_lock_allows(_policy(), at_utc)
