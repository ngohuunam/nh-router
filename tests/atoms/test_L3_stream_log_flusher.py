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
    assert len(events) == 1
    built = build_request_logged_sse_event(flusher.log_data, log_pk=9)
    assert built["event"] == "request_logged"
    assert built["data"]["id"] == 9
