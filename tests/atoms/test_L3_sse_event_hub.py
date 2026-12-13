"""Unit tests for L3_protocol_bridge/sse_event_hub."""
from __future__ import annotations

import asyncio

import pytest

from app.atoms.L3_protocol_bridge.sse_event_hub import ALLOWED_SSE_EVENTS, SseHub


def test_sse_hub_broadcast_validation_and_delivery() -> None:
    assert "routing_committed" in ALLOWED_SSE_EVENTS

    async def _run() -> list[bytes]:
        hub = SseHub(keepalive_sec=0.05, max_queue=2)
        with pytest.raises(ValueError):
            hub.broadcast("unknown_event", {})

        out: list[bytes] = []
        connected = asyncio.Event()
        published = asyncio.Event()

        async def _consume() -> None:
            async for chunk in hub.stream_events({"version": 1}):
                out.append(chunk)
                if len(out) == 1:
                    connected.set()
                    await published.wait()
                if len(out) >= 2:
                    hub.close()

        task = asyncio.create_task(_consume())
        await asyncio.wait_for(connected.wait(), timeout=2)
        delivered = hub.broadcast("routing_committed", {"version": 2})
        published.set()
        assert delivered == 1
        await task
        return out

    chunks = asyncio.run(_run())
    assert b"event: connected" in chunks[0]
    assert b"event: routing_committed" in chunks[1]


def test_sse_hub_drop_oldest_and_closed_subscribe() -> None:
    async def _run() -> tuple[dict[str, int], bool]:
        hub = SseHub(keepalive_sec=1.0, max_queue=1)
        q = hub.subscribe()
        hub.broadcast("snapshot_reloaded", {"seq": 1})
        hub.broadcast("snapshot_reloaded", {"seq": 2})
        item = q.get_nowait()
        assert item is not None
        hub.unsubscribe(q)
        hub.close()
        q2 = hub.subscribe()
        closed_item = q2.get_nowait()
        return item[1], closed_item is None

    payload, got_none = asyncio.run(_run())
    assert payload == {"seq": 2}
    assert got_none is True
