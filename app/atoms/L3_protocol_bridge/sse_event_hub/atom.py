"""[ATOM] L3_protocol_bridge/sse_event_hub — Thread-safe SSE broadcast hub with drop-oldest queues and keep-alive
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: event name, payload dict -> Outputs: SSE event stream bytes
"""
from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator, Mapping
from contextlib import suppress
from typing import Any

ALLOWED_SSE_EVENTS = frozenset({"connected", "snapshot_reloaded", "routing_committed", "request_logged"})
SSE_KEEPALIVE_SEC = 10.0


def _running_loop() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


def _drop_oldest_put(
    q: asyncio.Queue[tuple[str, dict[str, Any]] | None],
    item: tuple[str, dict[str, Any]] | None,
) -> int:
    if q.full():
        raw_q = getattr(q, "_queue", None)
        if raw_q and raw_q[0] is None:
            return 1 if item is None else 0
        with suppress(asyncio.QueueEmpty):
            q.get_nowait()
    with suppress(asyncio.QueueFull):
        q.put_nowait(item)
        return 1
    return 0


def _push_sse(
    loop: asyncio.AbstractEventLoop,
    q: asyncio.Queue[Any],
    running: Any,
    item: Any,
) -> int:
    if running is loop:
        return _drop_oldest_put(q, item)
    if not loop.is_closed():
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(_drop_oldest_put, q, item)
            return 1
    return 0


class SseHub:
    def __init__(self, *, keepalive_sec: float = SSE_KEEPALIVE_SEC, max_queue: int = 256) -> None:
        self._keepalive_sec = float(keepalive_sec)
        self._max_queue = int(max_queue)
        self._lock = threading.Lock()
        self._closed = False
        self._subs: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue[tuple[str, dict[str, Any]] | None]]] = []

    def subscribe(self) -> asyncio.Queue[tuple[str, dict[str, Any]] | None]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[tuple[str, dict[str, Any]] | None] = asyncio.Queue(maxsize=self._max_queue)
        with self._lock:
            if self._closed:
                q.put_nowait(None)
            else:
                self._subs.append((loop, q))
        return q

    def unsubscribe(self, q: asyncio.Queue[tuple[str, dict[str, Any]] | None]) -> None:
        with self._lock:
            self._subs = [(lp, sq) for lp, sq in self._subs if sq is not q]

    def _push_all(self, item: tuple[str, dict[str, Any]] | None, *, require_open: bool = False) -> int:
        with self._lock:
            if require_open and self._closed:
                return 0
            self._subs = [(lp, sq) for lp, sq in self._subs if not lp.is_closed()]
            subs = list(self._subs)
        running = _running_loop()
        return sum(_push_sse(loop, q, running, item) for loop, q in subs)

    def broadcast(self, event: str, data: Mapping[str, Any] | None = None) -> int:
        if event not in ALLOWED_SSE_EVENTS:
            raise ValueError(f"Unsupported SSE event: {event!r}")
        return self._push_all((event, dict(data or {})), require_open=True)

    def close(self) -> None:
        with self._lock:
            self._closed = True
        self._push_all(None)

    async def stream_events(self, initial_data: Mapping[str, Any] | None = None) -> AsyncIterator[bytes]:
        if self._closed:
            return
        q = self.subscribe()
        try:
            init_json = json.dumps(dict(initial_data or {}), ensure_ascii=False, default=str)
            yield f"event: connected\ndata: {init_json}\n\n".encode("utf-8")
            while True:
                try:
                    item = await asyncio.wait_for(q.get(), timeout=self._keepalive_sec)
                except TimeoutError:
                    yield b": keep-alive\n\n"
                else:
                    if item is None:
                        break
                    ev_json = json.dumps(item[1], ensure_ascii=False, default=str)
                    yield f"event: {item[0]}\ndata: {ev_json}\n\n".encode("utf-8")
        finally:
            self.unsubscribe(q)
