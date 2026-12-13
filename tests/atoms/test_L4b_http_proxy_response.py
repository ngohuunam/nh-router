"""HTTP adapter preserves real status and releases resources on ASGI 2.4."""
import asyncio
import time
from types import SimpleNamespace

import pytest


@pytest.mark.parametrize('path,expected', [
    ('/v1/images/generations', ''), ('/v1/videos/generations', ''),
    ('/v1beta/models/sample:generateContent', ''), ('/v1beta/models/sample:streamGenerateContent', 'gemini_v1beta'),
    ('/v1/chat/completions', 'openai'), ('/v1/messages', 'anthropic'), ('/v1/responses', 'openai_responses'),
])
def test_streaming_route_is_protocol_aware(path, expected):
    from app.atoms.L4b_http.http_proxy_response import stream_protocol

    assert stream_protocol(path, {'stream': True}) == expected
    assert stream_protocol(path, {'stream': 'true'}) == ''


def test_stream_disconnect_after_headers_on_asgi_24():
    from app.atoms.L4b_http.http_proxy_response import proxy_response

    async def run():
        events = []
        started = asyncio.Event()

        async def stream():
            try:
                yield b'data: 1\n\n'
                started.set()
                await asyncio.Event().wait()
            finally:
                events.append('closed')

        async def receive():
            await started.wait()
            return {'type': 'http.disconnect'}

        async def send(msg):
            events.append(msg['type'])

        budget = SimpleNamespace(disconnect=lambda: events.append('gone'), policy=SimpleNamespace(enabled=False))
        res = SimpleNamespace(ok=True, is_stream=True, stream_iter=stream(), status_code=200, headers={})
        response = proxy_response(res, {'x-request-id': 'req-http', 'x-trace-id': 'trc-http'}, budget)
        await asyncio.wait_for(response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, receive, send), 1)
        assert events == ['http.response.start', 'http.response.body', 'gone', 'closed']

    asyncio.run(run())


@pytest.mark.parametrize('stream', [True, False])
async def test_client_backpressure_cannot_exceed_hard_deadline(stream):
    from app.atoms.L4b_http.http_proxy_response import proxy_response
    from app.atoms.L3_protocol_bridge.stream_log_flusher import BridgedResponse

    events = []

    async def receive():
        await asyncio.Event().wait()

    async def send(message):
        if message.get('body'):
            await asyncio.Event().wait()

    async def source():
        try:
            yield b'data: text\n\n'
        finally:
            events.append('closed')

    budget = SimpleNamespace(deadline_hit=lambda: events.append('deadline'), disconnect=lambda: events.append('gone'),
                             policy=SimpleNamespace(enabled=True), hard_end=time.monotonic() + 0.08)
    result = BridgedResponse(True, 200, stream, {}, body={'ok': True}, stream_iter=source() if stream else None)
    response = proxy_response(result, {'x-request-id': 'req-http'}, budget)
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(response({'type': 'http'}, receive, send), 1)
    assert events == (['deadline', 'closed'] if stream else ['deadline'])
