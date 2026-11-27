"""Unit tests for L2_domain/stream_health_guard."""
from __future__ import annotations

import threading
from collections.abc import Iterator

import pytest

from app.atoms.L2_domain.stream_health_guard import (
    DEFAULT_STREAM_BURST_COOLDOWN_S,
    DEFAULT_STREAM_BURST_MAX_COOLDOWN_S,
    DEFAULT_STREAM_BURST_THRESHOLD,
    DEFAULT_STREAM_BURST_WINDOW_S,
    DEFAULT_STREAM_RECOVERY_MIN_DURATION_S,
    DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT,
    clear_stream_health_state,
    get_mid_stream_cooldown_until,
    is_upstream_relay_pool_error,
    record_mid_stream_failure,
    record_mid_stream_success,
)
from app.atoms.L2_domain.stream_health_guard import atom as guard_atom


@pytest.fixture(autouse=True)
def _reset_health_state() -> Iterator[None]:
    clear_stream_health_state()
    yield
    clear_stream_health_state()


def test_default_constants() -> None:
    assert DEFAULT_STREAM_BURST_WINDOW_S == 900.0
    assert DEFAULT_STREAM_BURST_THRESHOLD == 3
    assert DEFAULT_STREAM_BURST_COOLDOWN_S == 45.0
    assert DEFAULT_STREAM_BURST_MAX_COOLDOWN_S == 180.0
    assert DEFAULT_STREAM_RECOVERY_MIN_DURATION_S == 60.0
    assert DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT == 3


def test_is_upstream_relay_pool_error_markers_and_negatives() -> None:
    positives = (
        "gpt-6.1-sol requires Responses for tool calls; this account only supports Chat Completions",
        "THIS ACCOUNT ONLY SUPPORTS chat mode",
        "Model REQUIRES RESPONSES FOR TOOL CALLS on this pool",
        "Unable to forward upstream stream (EOF)",
        "Our servers are currently overloaded. Please retry.",
        '{"error":{"message":"Upstream request failed","type":"server_error"}}',
        '{"error":{"code":"upstream_error","message":"bad gateway"}}',
        "The encrypted content gAAAA... could not be verified.",
        "Encrypted Content for reasoning could not be decrypted by backend",
    )
    for msg in positives:
        assert is_upstream_relay_pool_error(msg) is True, f"Expected match: {msg!r}"

    negatives = (
        "",
        "   ",
        '{"error":{"message":"Invalid value for temperature","type":"invalid_request_error"}}',
        "encrypted content missing",
        "signature could not be verified",
        "max_tokens must be positive",
    )
    for msg in negatives:
        assert is_upstream_relay_pool_error(msg) is False, f"Unexpected match: {msg!r}"


def test_mid_stream_failure_burst_window_cooldown_and_expiry() -> None:
    assert record_mid_stream_failure("", "k1", now=100.0) == (0, 0.0)
    assert record_mid_stream_failure("L-1", "", now=100.0) == (0, 0.0)
    assert get_mid_stream_cooldown_until("", "k1", now=100.0) == 0.0

    # Failures 1 & 2 stay below threshold (3) — Cache-Safe: NO rotation or cooldown yet
    # Long streams ~300s apart fit inside 900s window
    assert record_mid_stream_failure("XING-1", "k1", now=100.0) == (1, 0.0)
    assert record_mid_stream_failure("XING-1", "k1", now=400.0) == (2, 0.0)
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=400.0) == 0.0

    # Failure 3 inside 900s window trips base 45s cooldown -> 700 + 45 = 745
    assert record_mid_stream_failure("XING-1", "k1", now=700.0) == (3, 745.0)
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=710.0) == 745.0

    # Progressive backoff: 4th -> 90s (720 + 90 = 810), 5th -> 180s cap (730 + 180 = 910), 6th -> still capped at 180s
    assert record_mid_stream_failure("XING-1", "k1", now=720.0) == (4, 810.0)
    assert record_mid_stream_failure("XING-1", "k1", now=730.0) == (5, 910.0)
    assert record_mid_stream_failure("XING-1", "k1", now=740.0) == (6, 920.0)
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=919.9) == 920.0

    # At exact expiry (920.0), cooldown is inactive and pruned
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=920.0) == 0.0

    # Much later (> 900s after 740), old timestamps are pruned so count resets to 1
    assert record_mid_stream_failure("XING-1", "k1", now=1700.0) == (1, 0.0)


def test_record_mid_stream_success_clears_only_matching_pair() -> None:
    for ts in (10.0, 20.0, 30.0):
        record_mid_stream_failure("L-1", "k1", now=ts)
        record_mid_stream_failure("L-1", "k2", now=ts)
        record_mid_stream_failure("L-2", "k1", now=ts)

    assert get_mid_stream_cooldown_until("L-1", "k1", now=35.0) == 75.0
    record_mid_stream_success("L-1", "k1")
    record_mid_stream_success("", "k2")

    assert get_mid_stream_cooldown_until("L-1", "k1", now=35.0) == 0.0
    assert record_mid_stream_failure("L-1", "k1", now=40.0) == (1, 0.0)
    assert get_mid_stream_cooldown_until("L-1", "k2", now=35.0) == 75.0
    assert get_mid_stream_cooldown_until("L-2", "k1", now=35.0) == 75.0


def test_duration_aware_success_prevents_short_tool_calls_from_erasing_long_stream_drops() -> None:
    # 1 or 2 fast < 60s successes after 2 drops must NOT erase failure history
    assert record_mid_stream_failure("XING-1", "k1", now=100.0) == (1, 0.0)
    assert record_mid_stream_failure("XING-1", "k1", now=390.0) == (2, 0.0)
    record_mid_stream_success("XING-1", "k1", duration_s=10.0, now=400.0)
    record_mid_stream_success("XING-1", "k1", duration_s=12.0, now=415.0)
    assert record_mid_stream_failure("XING-1", "k1", now=680.0) == (3, 725.0)

    # Active cooldown must NOT be cancelled even by 3 fast < 60s successes
    for t in (690.0, 695.0, 700.0, 705.0):
        record_mid_stream_success("XING-1", "k1", duration_s=5.0, now=t)
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=705.0) == 725.0

    # Sustained >= 60s success clears cooldown & failure history immediately
    record_mid_stream_success("XING-1", "k1", duration_s=65.0)
    assert get_mid_stream_cooldown_until("XING-1", "k1", now=705.0) == 0.0
    assert record_mid_stream_failure("XING-1", "k1", now=710.0) == (1, 0.0)

    # Healthy key NOT in cooldown clears prior failures after 3 consecutive fast < 60s successes (Cache-Safe)
    assert record_mid_stream_failure("XING-1", "k1", now=720.0) == (2, 0.0)
    for t in (725.0, 730.0, 735.0):
        record_mid_stream_success("XING-1", "k1", duration_s=0.1, now=t)
    assert record_mid_stream_failure("XING-1", "k1", now=740.0) == (1, 0.0)


def test_bounded_capacity_and_thread_safety() -> None:
    # Fill past 4096 cap and verify bounded size
    for i in range(4110):
        record_mid_stream_failure("L-cap", f"k-{i}", now=1000.0 + i * 0.001, threshold=1, cooldown_s=60.0)
    assert len(guard_atom._HEALTH_STATE) <= 4096
    assert get_mid_stream_cooldown_until("L-cap", "k-0", now=1005.0) == 0.0
    assert get_mid_stream_cooldown_until("L-cap", "k-4109", now=1005.0) > 1005.0

    clear_stream_health_state()
    errors: list[BaseException] = []

    def _worker(idx: int) -> None:
        try:
            for step in range(40):
                record_mid_stream_failure("L-thr", f"k-{idx % 4}", now=2000.0 + step)
                get_mid_stream_cooldown_until("L-thr", f"k-{idx % 4}", now=2000.0 + step)
                if step % 15 == 0:
                    record_mid_stream_success("L-thr", f"k-{idx % 4}")
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
