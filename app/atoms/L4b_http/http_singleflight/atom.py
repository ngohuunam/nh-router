"""[ATOM] L4b_http/http_singleflight — One HTTP dispatch per opted-in flight, bounded completed JSON replay
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, SnapshotClient, RoutingSnapshot, body, dispatch -> Outputs: Response
"""
import asyncio
from collections.abc import Awaitable, Callable
from contextvars import Context
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic

from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.types import Receive, Scope, Send

from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotClient
from app.atoms.L4b_http.http_flight_policy import flight_identity, replay_body
from app.atoms.L4b_http.http_proxy_auth import err_json_response
from app.atoms.L4b_http.http_proxy_wait import await_proxy_bridge

_LOCK = Lock()
_LIMIT, _FOLLOWERS, _WAIT, _TTL = 64, 4, 10.0, 30.0


@dataclass(slots=True)
class _Flight:
    digest: bytes
    loop: asyncio.AbstractEventLoop
    done: asyncio.Event = field(default_factory=asyncio.Event)
    followers: int = 0
    body: bytes | None = field(default=None, repr=False)
    expires: float = float("inf")


class _OwnedStream(Response):
    def __init__(self, source: StreamingResponse, release: Callable[[], None]) -> None:
        self.source, self.release = source, release
        self.background = source.background
        self.status_code, self.raw_headers, self.media_type = source.status_code, source.raw_headers, source.media_type

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            self.source.background = self.background
            await self.source(scope, receive, send)
        finally:
            self.release()


async def singleflight(
    request: Request, client: SnapshotClient, snapshot: RoutingSnapshot, raw_body: bytearray, stream: bool,
    headers: dict[str, str], dispatch: Callable[[], Awaitable[Response]], *, remaining: float = 10.0,
) -> Response:
    try:
        identity = flight_identity(request, client, snapshot, raw_body)
    except ValueError:
        return err_json_response(400, "Invalid idempotency key", "invalid_idempotency_key", headers=headers)
    if identity is None:
        return await dispatch()
    key, digest = identity
    loop = asyncio.get_running_loop()
    with _LOCK:
        if not hasattr(request.app.state, "http_flights"):
            request.app.state.http_flights = {}
        entries: dict[bytes, _Flight] = request.app.state.http_flights
        for old in [k for k, entry in entries.items() if entry.expires <= monotonic()]:
            del entries[old]
        flight = entries.get(key)
        leader = flight is None
        if flight is None:
            if len(entries) >= _LIMIT:
                return err_json_response(503, "Flight capacity reached", "flight_capacity", headers=headers)
            entries[key] = flight = _Flight(digest, loop)
        elif flight.digest != digest:
            return err_json_response(409, "Idempotency key conflict", "idempotency_conflict", headers=headers)
        elif flight.done.is_set() and flight.body is None:
            return err_json_response(409, "No replay available", "flight_unavailable", headers=headers)
        elif stream or flight.followers >= _FOLLOWERS or (flight.loop is not loop and not flight.done.is_set()):
            return err_json_response(409, "Request in progress", "flight_in_progress", headers=headers)
        else:
            flight.followers += 1
    if not leader:
        try:
            if not flight.done.is_set():
                async with asyncio.timeout(min(_WAIT, remaining)):
                    await await_proxy_bridge(request, flight.done.wait(), monitor=True)
            if flight.body is not None and monotonic() < flight.expires:
                return Response(flight.body, media_type="application/json", headers={**headers, "x-nh-singleflight": "replay"})
            return err_json_response(409, "No replay available", "flight_unavailable", headers=headers)
        except TimeoutError:
            return err_json_response(409, "Request in progress", "flight_in_progress", headers=headers)
        finally:
            with _LOCK:
                flight.followers -= 1

    def release() -> None:
        with _LOCK:
            if entries.get(key) is flight:
                del entries[key]
        flight.done.set()

    def complete(body: bytes | None = None) -> None:
        with _LOCK:
            flight.body, flight.expires = body, monotonic() + _TTL
            loop.call_later(_TTL, release, context=Context())
            flight.done.set()

    try:
        result = await dispatch()
        if isinstance(result, StreamingResponse):
            return _OwnedStream(result, complete)
        if 200 <= result.status_code < 300:
            complete(None if stream else replay_body(result))
        else:
            release()
        return result
    except BaseException:
        release()
        raise
