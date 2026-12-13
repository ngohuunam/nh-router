"""Ownership, finite replay and overlap tests using independent request tasks."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from starlette.responses import JSONResponse, StreamingResponse

from app.atoms.L4b_http.http_singleflight import atom, singleflight

CLIENT = SimpleNamespace(id='one', token_hash='token-digest', is_internal=False, enabled=True)
SNAP = SimpleNamespace(version=1, catalog_rev=0)
TEXT = {'object': 'chat.completion', 'choices': [{'message': {'role': 'assistant', 'content': 'success'}, 'finish_reason': 'stop'}]}


class Calls:
    def __init__(self):
        self.app = FastAPI()
        self.requests = self.dispatches = 0
        self.started = asyncio.Event()
        self.ready = asyncio.Event()
        self.waiting = asyncio.Event()
        self.output = JSONResponse(TEXT, headers={'x-private': 'upstream'})

    async def dispatch(self):
        self.dispatches += 1
        self.started.set()
        await self.ready.wait()
        return self.output

    async def call(self, key=b'key', body=b'text', stream=False, disconnect=False, remaining=10):
        self.requests += 1
        headers = [(b'x-nh-singleflight', b'1'), (b'idempotency-key', key)]
        scope = dict(app=self.app, path='/v1/chat/completions', type='http', method='POST', headers=headers, query_string=b'')

        async def receive():
            self.waiting.set()
            if not disconnect:
                await asyncio.Future()
            return {'type': 'http.disconnect'}

        return await singleflight(Request(scope, receive), CLIENT, SNAP, bytearray(body), stream,
                                  {'x-request-id': str(self.requests)}, self.dispatch, remaining=remaining)


async def test_no_duplicate_dispatch_and_no_shared_headers():
    calls = Calls()
    first = asyncio.create_task(calls.call())
    await calls.started.wait()
    follower = asyncio.create_task(calls.call())
    await asyncio.wait_for(calls.waiting.wait(), 1)
    assert (await calls.call(body=b'new')).status_code == 409
    calls.ready.set()
    result, replay = await asyncio.gather(first, follower)
    assert result is calls.output and result.body == replay.body and replay is not result
    assert replay.headers['x-request-id'] == '2' and 'x-private' not in replay.headers
    assert replay.headers['x-nh-singleflight'] == 'replay'
    assert (await calls.call()).headers['x-request-id'] == '4'
    assert (await calls.call(body=b'new')).status_code == 409
    assert calls.dispatches == 1


async def test_follower_disconnect_timeout_and_limit_do_not_cancel_leader(monkeypatch):
    calls = Calls()
    first = asyncio.create_task(calls.call())
    await calls.started.wait()
    with pytest.raises(asyncio.CancelledError):
        await calls.call(disconnect=True)
    assert (await asyncio.wait_for(calls.call(remaining=.01), 1)).status_code == 409
    with monkeypatch.context() as scoped:
        scoped.setattr(atom, '_WAIT', .01)
        assert (await calls.call()).status_code == 409
    followers = []
    for _ in range(4):
        calls.waiting.clear()
        followers.append(asyncio.create_task(calls.call()))
        await asyncio.wait_for(calls.waiting.wait(), 1)
    assert (await asyncio.wait_for(calls.call(), 1)).status_code == 409
    calls.ready.set()
    results = await asyncio.gather(first, *followers)
    assert all(r.status_code == 200 for r in results) and calls.dispatches == 1


@pytest.mark.parametrize('cancel', [False, True])
async def test_failure_wakes_followers_and_releases_slot(cancel):
    calls = Calls()
    calls.output = JSONResponse({'error': {}}, status_code=502)
    leader = asyncio.create_task(calls.call())
    await calls.started.wait()
    waiter = asyncio.create_task(calls.call())
    await asyncio.wait_for(calls.waiting.wait(), 1)
    if cancel:
        leader.cancel()
        with pytest.raises(asyncio.CancelledError):
            await leader
    else:
        calls.ready.set()
        assert (await leader).status_code == 502
    assert (await waiter).status_code == 409
    calls.ready.set()
    assert (await calls.call()).status_code == 502 and calls.dispatches == 2


async def test_replay_expires_from_completion_even_without_more_traffic(monkeypatch):
    calls = Calls()
    monkeypatch.setattr(atom, '_TTL', .04)
    first = asyncio.create_task(calls.call())
    await calls.started.wait()
    await asyncio.sleep(.06)
    calls.ready.set()
    await first
    assert (await calls.call()).headers['x-nh-singleflight'] == 'replay'
    await asyncio.sleep(.06)
    assert not calls.app.state.http_flights
    assert (await calls.call()) is calls.output and calls.dispatches == 2


async def test_active_bound_never_displaces_leader():
    calls = Calls()
    leaders = [asyncio.create_task(calls.call(str(i).encode())) for i in range(64)]
    await asyncio.sleep(0)
    assert (await asyncio.wait_for(calls.call(), 1)).status_code == 503
    assert (await calls.call(key=b'0', body=b'changed')).status_code == 409
    assert len(calls.app.state.http_flights) == calls.dispatches == 64
    calls.ready.set()
    await asyncio.gather(*leaders)
    assert len(calls.app.state.http_flights) == 64


async def test_invalid_key_fails_before_dispatch():
    calls = Calls()
    calls.ready.set()
    result = await calls.call(key=b'private,invalid')
    assert calls.dispatches == 0 and result.status_code == 400 and b'private' not in result.body


async def test_tool_success_records_only_conflict_and_no_result():
    calls = Calls()
    calls.ready.set()
    calls.output = JSONResponse({'choices': [{'message': {'tool_calls': [{'name': 'abc'}]}, 'finish_reason': 'tool_calls'}]})
    assert (await calls.call()).status_code == 200
    assert (await calls.call()).status_code == 409 and calls.dispatches == 1
    entry, = calls.app.state.http_flights.values()
    assert entry.body is None


@pytest.mark.parametrize('abort', [False, True])
async def test_stream_ownership_includes_asgi_close(abort):
    calls = Calls()
    calls.ready.set()
    started, release, closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class Source(StreamingResponse):
        async def __call__(self, scope, receive, send):
            try:
                started.set()
                await release.wait()
            finally:
                closed.set()

    calls.output = Source(iter(()), headers={'x-sse': 'yes'})
    result = await calls.call(stream=True)
    assert result.headers['x-sse'] == 'yes'
    assert (await calls.call(stream=True)).status_code == 409
    task = asyncio.create_task(result({}, None, None))
    await asyncio.wait_for(started.wait(), 1)
    assert (await calls.call(stream=True)).status_code == 409 and calls.dispatches == 1
    if abort:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        release.set()
        await task
    assert closed.is_set()
    entry, = calls.app.state.http_flights.values()
    assert entry.done.is_set() and entry.body is None
    assert (await calls.call(stream=True)).status_code == 409 and calls.dispatches == 1
