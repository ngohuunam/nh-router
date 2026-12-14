"""Unit tests for L3_protocol_bridge/stream_log_flusher."""
from __future__ import annotations

import asyncio
import json

from app.atoms.L3_protocol_bridge.stream_log_flusher import (
    ShieldedLogFlusher,
    StreamPreByteFailure,
    build_request_logged_sse_event,
    format_sse_error_event,
)


def test_sse_error_event_formats_and_prebyte_exception() -> None:
    anth = format_sse_error_event("anthropic", "boom", code="overloaded")
    assert anth.startswith(b"event: error\ndata: ")
    assert json.loads(anth.decode().split("data: ", 1)[1])["error"]["type"] == "overloaded"

    resp_ev = format_sse_error_event("openai_responses", "fail", code="stream_error")
    assert json.loads(resp_ev.decode().split("data: ", 1)[1])["code"] == "stream_error"

    chat_ev = format_sse_error_event("openai", "oops")
    assert json.loads(chat_ev.decode().split("data: ", 1)[1])["error"]["message"] == "oops"

    exc = StreamPreByteFailure("pre-byte err", error_class="timeout", status_code=504)
    assert exc.status_code == 504
    assert exc.error_class == "timeout"


def test_metadata_only_does_not_persist_failure_text_or_mutate_attempt():
    from app.atoms.L3_protocol_bridge.stream_log_flusher import _build_log_bundle
    from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace
    attempt = AttemptTrace(1, 'leg', 'provider', 'model', status_code=503, error_class='5xx',
                           script_action='stop', error_message='private upstream text')
    log, rows = _build_log_bundle(request_id='r', session_id='s', turn_id='t', client={}, request_type='TEXT_TOOL',
                                  selection=None, attempts=[attempt], status_code=502, outcome_category='final_error',
                                  error_class='5xx', error_message=attempt.error_message, metadata_only=True)
    assert not log['final_error_message'] and not rows[0]['error_message']
    assert rows[0]['status_code'] == 503 and rows[0]['script_action'] == 'stop'
    assert attempt.error_message == 'private upstream text'


def test_shielded_log_flusher_idempotent_and_event_builder() -> None:
    events: list[dict[str, object]] = []
    flusher = ShieldedLogFlusher(
        db_path=None,
        log_data={
            "request_id": "req-1",
            "session_id": "s1",
            "turn_id": "t1",
            "client_id": "c1",
            "outcome_category": "success",
            "status_code": 200,
            "cost_vnd": 10.0,
        },
        on_request_logged=lambda ev: events.append(ev),
    )

    async def _run() -> None:
        await flusher.flush_once()
        await flusher.flush_once()

    asyncio.run(_run())
    assert events == []
    built = build_request_logged_sse_event(flusher.log_data, log_pk=9)
    assert built["event"] == "request_logged"
    assert built["data"]["id"] == 9


def test_rem12_fut_none_falls_back_sync_notifies_callback_and_raises_on_non200_db_fail(tmp_path) -> None:
    import sqlite3
    import pytest
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter, register_loop_writer

    db_ok = tmp_path / "rem12_ok.db"
    init_database(db_ok)
    base_ld = {
        "request_id": "req-rem12-1",
        "session_id": "s1",
        "turn_id": "t1",
        "client_id": "cli-1",
        "outcome_category": "final_error",
        "status_code": 502,
        "cost_vnd": 0.0,
    }

    async def _run_ok() -> tuple[int | None, list[dict[str, object]]]:
        loop = asyncio.get_running_loop()
        writer = AsyncSqliteLogWriter(db_ok, batch_size=64, flush_interval_ms=5000)
        await writer.start()
        register_loop_writer(loop, writer)
        events: list[dict[str, object]] = []
        flusher = ShieldedLogFlusher(
            db_path=db_ok,
            log_data=dict(base_ld),
            attempts=[],
            on_request_logged=lambda ev: events.append(ev),
            _best_effort=False,
        )
        try:
            task = asyncio.create_task(flusher.flush_once())
            await asyncio.sleep(0.01)
            # Stop worker before batch flushes -> _resolve_pending_futs sets done_fut to None
            await writer.flush_and_close(timeout_s=2.0)
            pk = await task
            return pk, events
        finally:
            register_loop_writer(loop, None)

    pk_ok, events_ok = asyncio.run(_run_ok())
    assert pk_ok is not None and pk_ok >= 1
    assert len(events_ok) == 1
    assert events_ok[0]["data"]["id"] == pk_ok  # type: ignore[index]
    with sqlite3.connect(db_ok) as rconn:
        row = rconn.execute("SELECT status_code FROM request_logs WHERE id = ?", (pk_ok,)).fetchone()
    assert row is not None and row[0] == 502

    # Broken DB + non-200 + _best_effort=False: when fut resolves None, fallback raises sqlite error
    db_broken = tmp_path / "rem12_broken.db"
    db_broken.write_text("", encoding="utf-8")  # 0-table DB -> flush fails

    async def _run_broken_non200() -> None:
        loop = asyncio.get_running_loop()
        writer = AsyncSqliteLogWriter(db_broken, batch_size=1, flush_interval_ms=10)
        await writer.start()
        register_loop_writer(loop, writer)
        flusher = ShieldedLogFlusher(
            db_path=db_broken,
            log_data={**base_ld, "request_id": "req-rem12-fail", "status_code": 502},
            attempts=[],
            _best_effort=False,
        )
        try:
            await flusher.flush_once()
        finally:
            register_loop_writer(loop, None)
            await writer.flush_and_close(timeout_s=2.0)

    with pytest.raises(sqlite3.Error):
        asyncio.run(_run_broken_non200())

    # Broken DB + status_code=200 + _best_effort=False: does NOT raise and still notifies callback with id=None
    async def _run_broken_200() -> tuple[int | None, list[dict[str, object]]]:
        loop = asyncio.get_running_loop()
        writer = AsyncSqliteLogWriter(db_broken, batch_size=1, flush_interval_ms=10)
        await writer.start()
        register_loop_writer(loop, writer)
        events2: list[dict[str, object]] = []
        flusher = ShieldedLogFlusher(
            db_path=db_broken,
            log_data={**base_ld, "request_id": "req-rem12-200", "status_code": 200, "outcome_category": "success"},
            attempts=[],
            on_request_logged=lambda ev: events2.append(ev),
            _best_effort=False,
        )
        try:
            pk2 = await flusher.flush_once()
            return pk2, events2
        finally:
            register_loop_writer(loop, None)
            await writer.flush_and_close(timeout_s=2.0)

    pk2, events2 = asyncio.run(_run_broken_200())
    assert pk2 is None
    assert events2 == []


def test_build_request_logged_sse_event_contains_all_20_zero_content_keys() -> None:
    ev = build_request_logged_sse_event(
        {
            "request_id": "req-sse", "trace_id": "trc-sse", "session_id": "s1", "turn_id": "t1",
            "client_id": "c1", "provider_id": "p1", "leg_id": "L1", "model_id": "gpt-5",
            "request_type": "VISION", "src_proto": "anthropic", "protocol": "gemini_v1beta",
            "outcome_category": "recovered", "status_code": 200, "final_error_class": "",
            "cost_vnd": 42.5, "latency_ms": 1234.0, "warning_count": 3, "drift_count": 2,
            "config_version": 9, "user_prompt": "DO_NOT_LEAK",
        },
        log_pk=77,
    )
    assert ev["event"] == "request_logged"
    data = ev["data"]
    assert set(data.keys()) == {
        "id", "request_id", "trace_id", "session_id", "turn_id", "client_id", "provider_id",
        "leg_id", "model_id", "request_type", "src_proto", "protocol", "outcome_category",
        "status_code", "final_error_class", "cost_vnd", "latency_ms", "warning_count",
        "drift_count", "config_version",
    }
    assert data["id"] == 77 and data["provider_id"] == "p1" and data["drift_count"] == 2
    assert "user_prompt" not in data
