"""Real cancellation scopes with isolated transports and tiny deadlines."""
import asyncio
import json
import sqlite3

import httpx
import pytest

from app.atoms.L3_protocol_bridge.upstream_exec_types import get_active_stream_count
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram, policy  # noqa: F401
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


def diagnostics(exchange):
    with sqlite3.connect(exchange.db) as conn:
        assert conn.execute('select count(*) from request_logs').fetchone() == (1,)
        return {code: json.loads(ctx) for code, ctx in conn.execute(
            "select event_code, context_json from diagnostic_events where source='session_continuity'")}


@pytest.mark.parametrize('phase', ['connect', 'prime', 'buffer', 'json'])
def test_absolute_timeout_stops_attempt(tmp_path, monkeypatch, phase):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"first_content_deadline_s":0.35}}')
    policies = (policy(),) if phase == 'buffer' else ()
    exchange = OfflineExchange(tmp_path, scripts=[], policies=policies)
    exchange.payload['stream'] = phase != 'json'
    closed = []

    class Stalled(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b': prelude\n\n'
            await asyncio.Event().wait()

        async def aclose(self):
            closed.append(True)

    async def handler(req):
        exchange.requests.append(req)
        if phase in ('connect', 'json'):
            await asyncio.Event().wait()
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=Stalled())

    exchange.handler = handler
    response, wire = asyncio.run(asyncio.wait_for(exchange.run(), 6))
    assert response.status_code == 504 and not wire
    assert len(exchange.requests) == 1 and get_active_stream_count() == 0
    assert len(closed) == int(phase in ('prime', 'buffer'))
    assert diagnostics(exchange)['NH_REQUEST_DEADLINE_EXHAUSTED']['cancellation_source'] == 'router_deadline'
    assert len(response.attempts) == 1 and response.attempts[0].status_code == 504


def test_dispatch_storm_stops_before_second_call(tmp_path, monkeypatch):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"max_dispatches":1}}')
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(503)])
    response, _ = asyncio.run(exchange.run())
    assert len(exchange.requests) == 1 and response.status_code == 502
    assert response.body['error']['code'] == 'dispatch_limit'
    assert get_active_stream_count() == 0


def test_timed_out_domain_releases_sse_slot(tmp_path, monkeypatch):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"first_content_deadline_s":3,"independent_provider_reserve_s":2.5}}')
    legs = [{'leg_id': lid, 'provider_id': pid, 'protocol': 'openai_responses', 'model_id': 'gpt-5',
             'base_url': f'https://93.184.216.{ip}', 'provider_pcaps': {'origin_protocol': 'openai_responses'}}
            for lid, pid, ip in [('first', 'relay', 34), ('sibling', 'relay', 34), ('last', 'backup', 35)]]
    exchange = OfflineExchange(tmp_path, scripts=[], legs=legs)
    stream = TrackedStream(response_frames(marker='OK', success=True))

    async def handler(req):
        exchange.requests.append(req.url.host)
        if req.url.host.endswith('34'):
            await asyncio.Event().wait()
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=stream)

    exchange.handler = handler
    response, wire = asyncio.run(asyncio.wait_for(exchange.run(), 6))
    assert response.ok and wire.count(b'event: response.completed') == 1
    assert exchange.requests == ['93.184.216.34', '93.184.216.35']
    assert get_active_stream_count() == 0 and stream.closed == 1
    assert diagnostics(exchange)['NH_REQUEST_RECOVERY_SUCCEEDED']['retry_count'] == 1
