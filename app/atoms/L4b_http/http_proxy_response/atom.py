"""[ATOM] L4b_http/http_proxy_response — Bound ingress and map a bridge result to JSON or monitored SSE
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request or BridgedResponse, continuity budget -> Outputs: request bytes or Response
"""
from __future__ import annotations

import asyncio
import logging
import math
from time import monotonic
from typing import Any

import anyio
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from protocol_bridge import InvalidProtocolPayloadError
from starlette.types import Message, Receive, Scope, Send

from app.atoms.L1_persistence.sqlite_tx import SqliteTxError
from app.atoms.L3_protocol_bridge.inbound_adapter import parse_inbound_route
from app.atoms.L3_protocol_bridge.stream_log_flusher import BridgedResponse
from app.atoms.L4b_http.http_proxy_auth import ClosingStreamingResponse, build_proxy_resp_headers
from app.atoms.L4b_http.http_proxy_wait import DownstreamDisconnected, await_proxy_bridge


async def read_proxy_body(request: Request, max_bytes: int, budget: Any) -> bytearray | None:
    if (length := request.headers.get('content-length')) and length.isdigit() and int(length) > max_bytes:
        return None
    chunks = bytearray()
    remaining = budget.remaining()
    async with asyncio.timeout(remaining if math.isfinite(remaining) else None):
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > max_bytes:
                return None
            chunks.extend(chunk)
    return chunks


def stream_protocol(path: str, payload: dict[str, Any]) -> str:
    try:
        route = parse_inbound_route(path, payload)
    except InvalidProtocolPayloadError:
        return ''  # Media or invalid flag: defer validation and error logging to the bridge.
    return route.src_proto if route.client_stream else ''


def bridge_failure(exc: Exception, req_id: str) -> BridgedResponse:
    if isinstance(exc, SqliteTxError):
        error = {'code': 'service_unavailable', 'message': 'Database temporarily unavailable'}
        return BridgedResponse(False, 503, False, {}, {'error': error})
    logging.getLogger(__name__).error('Proxy error request_id=%s: %s', req_id, type(exc).__name__)
    return BridgedResponse(False, 500, False, {}, {'error': {'code': 'internal_error', 'message': 'Internal server error'}})


def monitor_send(send: Send, budget: Any) -> Send:
    async def write(message: Message) -> None:
        try:
            remaining = max(0.0, budget.hard_end - monotonic()) if budget.policy.enabled else None
            async with asyncio.timeout(remaining):
                await send(message)
        except TimeoutError:
            budget.deadline_hit()
            raise
        except OSError:
            budget.disconnect()
            raise

    return write


class _BoundedJSON(JSONResponse):
    budget: Any

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await super().__call__(scope, receive, monitor_send(send, self.budget))


class _MonitoredStream(ClosingStreamingResponse):
    budget: Any

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        started = False

        async def serve() -> None:
            nonlocal started
            started = True
            await self.stream_response(monitor_send(send, self.budget))

        try:
            await await_proxy_bridge(Request(scope, receive), serve(), on_disconnect=self.budget.disconnect, serving=True)
        except DownstreamDisconnected:
            return
        finally:
            if not started and callable(close := getattr(self.body_iterator, 'aclose', None)):
                with anyio.CancelScope(shield=True):
                    await close()


def proxy_response(res: BridgedResponse, headers: dict[str, str], budget: Any) -> Response:
    hdrs = {**build_proxy_resp_headers(res.headers, headers['x-request-id'], sse=res.is_stream), **headers}
    if res.ok and res.is_stream:
        content = res.stream_iter if res.stream_iter is not None else res.chunks
        resp = _MonitoredStream(content, status_code=res.status_code, media_type='text/event-stream', headers=hdrs)
    else:
        body = res.body if res.body is not None else {}
        if not res.ok and not body:
            body = {'error': {'message': 'Proxy request failed', 'code': res.outcome_category or 'proxy_error'}}
        resp = _BoundedJSON(body, status_code=res.status_code, headers=hdrs)
    resp.budget = budget
    return resp
