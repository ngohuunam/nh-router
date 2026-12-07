"""[ATOM] L4b_http/http_proxy_wait — Cancel buffered bridge work on pre-header disconnect
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, bridge awaitable -> Outputs: bridge result or cancellation
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any, TypeVar

import anyio
from fastapi import Request

_Result = TypeVar("_Result")


async def await_proxy_bridge(
    request: Request, operation: Awaitable[_Result], *, monitor: bool = True,
) -> _Result:
    if not monitor:
        return await operation

    async def disconnected() -> None:
        while True:
            message = await request.receive()
            if message["type"] == "http.disconnect":
                return
            await asyncio.sleep(0)

    task = asyncio.ensure_future(operation)
    watcher = asyncio.create_task(disconnected())
    transferred = False
    try:
        finished, _ = await asyncio.wait((task, watcher), return_when=asyncio.FIRST_COMPLETED)
        if watcher in finished:
            watcher.result()
            raise asyncio.CancelledError("Proxy client disconnected before response headers")
        result = task.result()
        transferred = True
        return result
    finally:
        task.cancel()
        watcher.cancel()
        with anyio.CancelScope(shield=True):
            await asyncio.gather(task, watcher, return_exceptions=True)
            if not transferred and task.done() and not task.cancelled() and task.exception() is None:
                result: Any = task.result()
                iterator = getattr(result, "stream_iter", None)
                if callable(close := getattr(iterator, "aclose", None)):
                    await close()
