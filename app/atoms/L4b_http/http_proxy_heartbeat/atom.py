"""[ATOM] L4b_http/http_proxy_heartbeat — Opt-in transport comments while waiting for first SSE content
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: bridge factory, protocol, budget -> Outputs: ASGI messages
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from app.atoms.L3_protocol_bridge.stream_log_flusher import BridgedResponse
from app.atoms.L3_protocol_bridge.stream_terminal_error import format_terminal_sse_error
from app.atoms.L4b_http.http_proxy_auth import build_proxy_resp_headers
from app.atoms.L4b_http.http_proxy_response import monitor_send, proxy_response
from app.atoms.L4b_http.http_proxy_wait import DownstreamDisconnected, await_proxy_bridge, close_pending_bridge


class HeartbeatResponse(StreamingResponse):
    def __init__(
        self, operation: Callable[[], Awaitable[BridgedResponse]], protocol: str, headers: dict[str, str], budget: Any,
    ) -> None:
        hdrs = build_proxy_resp_headers(headers, headers['x-request-id'], sse=True)
        super().__init__((), media_type='text/event-stream', headers=hdrs)
        self.operation = operation
        self.protocol = protocol
        self.correlation = headers
        self.budget = budget
        self.streaming = False

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await await_proxy_bridge(
                Request(scope, receive), self.stream_response(send), on_disconnect=self.budget.disconnect, serving=True,
            )
        except DownstreamDisconnected:
            if not self.streaming:
                raise

    async def stream_response(self, send: Send) -> None:
        send = monitor_send(send, self.budget)
        task = asyncio.ensure_future(self.operation())
        started = False
        try:
            while not task.done():
                await asyncio.wait((task,), timeout=self.budget.policy.heartbeat_s)
                if task.done():
                    break
                if not started and not self.budget.finished:
                    await send({'type': 'http.response.start', 'status': 200, 'headers': self.raw_headers})
                    started = True
                    self.budget.headers()
                # The bridge may have finalized while ASGI was writing the headers.
                if task.done() or self.budget.finished:
                    await asyncio.wait((task,))
                    break
                await send({'type': 'http.response.body', 'body': b': keepalive\n\n', 'more_body': True})
                self.budget.heartbeat()
            res = task.result()
            response = proxy_response(res, self.correlation, self.budget)
        except BaseException:
            await close_pending_bridge(task)
            raise

        async def forward(message: Message) -> None:
            if not started or message['type'] != 'http.response.start':
                await send(message)

        if isinstance(response, StreamingResponse):
            # Invoke only the writer. __call__ would start a second receive watcher.
            self.streaming = True
            await response.stream_response(forward)
        elif not started:
            await send({'type': 'http.response.start', 'status': response.status_code, 'headers': response.raw_headers})
            await send({'type': 'http.response.body', 'body': response.body})
        else:
            status = res.status_code if not res.ok else 502
            original = res.body.get('error') if isinstance(res.body, dict) else None
            cause: dict[str, Any] = {'status_code': status}
            if isinstance(original, dict) and isinstance(code := original.get('upstream_code'), str):
                cause['code'] = code
            error = format_terminal_sse_error(self.protocol, cause, headers=res.headers)
            await send({'type': 'http.response.body', 'body': error, 'more_body': False})
