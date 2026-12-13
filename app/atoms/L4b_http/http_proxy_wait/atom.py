"""[ATOM] L4b_http/http_proxy_wait — Cancel proxy work and drain resources on disconnect
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, bridge awaitable -> Outputs: bridge result or cancellation
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import anyio
from fastapi import Request

_Result = TypeVar("_Result")


class DownstreamDisconnected(asyncio.CancelledError):
    """The sole reader received http.disconnect. Parent cancellations remain distinct."""


async def await_proxy_bridge(
    request: Request, operation: Awaitable[_Result], *, monitor: bool = True,
    on_disconnect: Callable[[], None] | None = None, serving: bool = False,
) -> _Result:
    if not monitor:
        return await operation

    gone = False
    task = None

    async def disconnected() -> None:
        nonlocal gone
        while True:
            message = await request.receive()
            if message["type"] == "http.disconnect":
                if serving and task is not None and task.done():
                    return
                gone = True
                if on_disconnect is not None:
                    on_disconnect()
                if task is not None:
                    task.cancel()
                return
            await asyncio.sleep(0)

    # At ingress let a queued disconnect cancel the coroutine before dispatch.
    watcher = asyncio.create_task(disconnected()) if on_disconnect is not None else None
    task = asyncio.ensure_future(operation)
    if watcher is None:
        watcher = asyncio.create_task(disconnected())
    try:
        try:
            await asyncio.wait((task, watcher), return_when=asyncio.FIRST_COMPLETED)
        finally:
            watcher.cancel()
            if not gone:
                task.cancel()
            await _drain(task, watcher)
        if not watcher.cancelled():
            watcher.result()
        if gone:
            raise DownstreamDisconnected('Proxy client disconnected')
        return task.result()
    except BaseException:
        await close_pending_bridge(task)
        raise


async def _drain(*tasks: asyncio.Future[Any]) -> None:
    # Keep cleanup alive through parent Task.cancel() as well as AnyIO cancellation.
    interrupted = False
    with anyio.CancelScope(shield=True):
        done = asyncio.gather(*tasks, return_exceptions=True)
        while not done.done():
            try:
                await asyncio.shield(done)
            except asyncio.CancelledError:
                interrupted = True
    if interrupted:
        raise asyncio.CancelledError


async def close_pending_bridge(task: asyncio.Future[Any]) -> None:
    """Drain untransferred bridge work even when send races completion."""
    try:
        if not task.done():
            task.cancel()
            await _drain(task)
    finally:
        if task.done() and not task.cancelled() and task.exception() is None:
            iterator = getattr(task.result(), 'stream_iter', None)
            if callable(close := getattr(iterator, 'aclose', None)):
                with anyio.CancelScope(shield=True):
                    await close()
