"""Unit tests for L0_foundation/log_correlation."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.atoms.L0_foundation.log_correlation import (
    ERROR_RESERVE_SLOTS,
    MAX_ERROR_MSG_CHARS,
    MAX_EVENT_DETAIL_BYTES,
    MAX_EVENTS_PER_REQUEST,
    MAX_WIRE_SHAPE_BYTES,
    LogCorrelationContext,
    RequestEventCollector,
    bind_log_context,
    get_active_secrets,
    get_event_collector,
    get_log_context,
    parse_time_bound,
    parse_utc_timestamp,
    record_context_event,
    sanitize_trace_id,
    utc_iso_ms,
)
from app.config import Settings


def test_constants_utc_iso_ms_and_trace_id_sanitization() -> None:
    assert MAX_EVENTS_PER_REQUEST == 64
    assert ERROR_RESERVE_SLOTS == 4
    assert MAX_WIRE_SHAPE_BYTES == 4096
    assert MAX_ERROR_MSG_CHARS == 1024
    assert MAX_EVENT_DETAIL_BYTES == 4096

    iso = utc_iso_ms(1763942400.125)
    assert iso.endswith("Z") and "T" in iso and "." in iso

    assert sanitize_trace_id("trc-valid_0123", fallback_request_id="req-999") == "trc-valid_0123"
    assert sanitize_trace_id("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01") == (
        "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    )
    assert sanitize_trace_id("bad trace\n", fallback_request_id="req-abcdef1234") == "trc-abcdef1234"
    assert sanitize_trace_id(None).startswith("trc-")


def test_collector_cap_error_reserve_dedupe_and_thread_safety() -> None:
    col = RequestEventCollector(max_events=6, reserve_error_slots=4)
    assert col.append({"severity": "INFO", "event_code": "E1"}, dedupe_key=("protocol_bridge", "E1", "f", 1)) is True
    assert col.append({"severity": "INFO", "event_code": "E1"}, dedupe_key=("protocol_bridge", "E1", "f", 1)) is False
    assert col.append({"severity": "WARNING", "event_code": "E2"}) is True
    # 2 non-error slots filled (6 - 4 = 2), next WARNING must drop while ERROR fits into reserved 4 slots
    assert col.append({"severity": "WARNING", "event_code": "E3"}) is False
    assert col.dropped_events == 1
    for i in range(4):
        assert col.append({"severity": "ERROR", "event_code": f"ERR_{i}"}) is True
    assert col.append({"severity": "ERROR", "event_code": "ERR_OVER"}) is False
    assert col.dropped_events == 2

    ctx = LogCorrelationContext(request_id="req-cap", trace_id="trc-cap", session_id="s1", turn_id="t1")
    drained = col.drain_with_cap_summary(ctx)
    assert len(drained) == 7
    assert drained[-1]["event_code"] == "NH_EVENT_CAP_REACHED"
    assert drained[-1]["context_json"] == {"max_events": 6, "dropped_events": 2}
    assert col.snapshot() == []

    # Concurrent appends from worker threads
    tcol = RequestEventCollector(max_events=64)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda idx: tcol.append({"severity": "WARNING", "event_code": f"W_{idx}"}),
                range(100),
            )
        )
    assert sum(1 for r in results if r) == 60
    assert tcol.dropped_events == 40


def test_bind_log_context_resets_on_exception_and_isolates_async_tasks() -> None:
    assert get_log_context() is None
    assert get_event_collector() is None
    assert get_active_secrets() == ()

    with pytest.raises(RuntimeError):
        with bind_log_context(
            LogCorrelationContext(request_id="req-err", trace_id="trc-err"),
            collector=RequestEventCollector(),
            active_secrets=("sec-outer-1",),
        ):
            assert get_log_context() is not None
            raise RuntimeError("boom")

    assert get_log_context() is None
    assert get_event_collector() is None
    assert get_active_secrets() == ()

    async def _worker(idx: int) -> tuple[str, tuple[str, ...], list[str]]:
        rid = f"req-task-{idx:02d}"
        tid = f"trc-task-{idx:02d}"
        col = RequestEventCollector()
        ctx = LogCorrelationContext(request_id=rid, trace_id=tid, session_id=f"s-{idx}")
        with bind_log_context(ctx, collector=col, active_secrets=(f"secret-{idx}",)):
            await asyncio.sleep(0.005)
            with bind_log_context(attempt_no=idx + 1, leg_id=f"leg-{idx}", active_secrets=(f"legsec-{idx}",)):
                await asyncio.sleep(0.005)
                record_context_event({"severity": "WARNING", "event_code": f"CODE_{idx}"})
                cur = get_log_context()
                secs = get_active_secrets()
                assert cur is not None and cur.attempt_uid == f"{rid}:a{idx + 1}"
            assert get_active_secrets() == (f"secret-{idx}",)
        return rid, secs, [e["request_id"] for e in col.snapshot()]

    async def _run_all() -> list[tuple[str, tuple[str, ...], list[str]]]:
        return await asyncio.gather(*(_worker(i) for i in range(12)))

    outcomes = asyncio.run(_run_all())
    for idx, (rid, secs, ev_rids) in enumerate(outcomes):
        assert secs == (f"secret-{idx}", f"legsec-{idx}")
        assert ev_rids == [rid]


def test_settings_logging_v040_fields_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    s = Settings()
    assert s.max_db_mb == 512
    assert s.diag_debug_retention_days == 7
    assert s.log_queue_maxsize == 2048
    assert s.log_file_max_bytes == 10 * 1024 * 1024
    assert s.log_file_backups == 5

    monkeypatch.setenv("NH_ROUTER_MAX_DB_MB", "10")
    with pytest.raises(ValueError, match="max_db_mb"):
        Settings()


def test_parse_time_bound_relative_iso_epoch_and_validation() -> None:
    now = 1_764_000_000.0
    assert parse_time_bound(1700000000) == 1700000000.0
    assert parse_time_bound("1700000000.5") == 1700000000.5
    assert parse_time_bound("2026-11-27T00:00:00Z") == parse_utc_timestamp("2026-11-27T00:00:00+00:00")
    assert parse_time_bound("30s", now_ts=now) == now - 30.0
    assert parse_time_bound("15m", now_ts=now) == now - 900.0
    assert parse_time_bound("1h", now_ts=now) == now - 3600.0
    assert parse_time_bound("24H", now_ts=now) == now - 86400.0
    assert parse_time_bound("7d", now_ts=now) == now - 7 * 86400.0
    assert parse_time_bound("2w", now_ts=now) == now - 14 * 86400.0
    assert parse_utc_timestamp("6h", now_ts=now) == now - 6 * 3600.0
    assert parse_time_bound("60d", now_ts=100.0) == 0.0
    for bad in (True, "", "   ", -5, float("nan"), "10x", "not-a-time"):
        with pytest.raises(ValueError):
            parse_time_bound(bad, now_ts=now)
