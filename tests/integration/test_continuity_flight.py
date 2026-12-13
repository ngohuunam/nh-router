"""Single-flight across the real data-plane router and offline bridge."""
import asyncio
import json

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_client
from app.atoms.L1_persistence.repo_logs_metrics import query_request_logs
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app

PATH = '/v1/chat/completions'
BODY = {'model': 'gpt-4o', 'messages': [{'role': 'user', 'content': 'hello'}]}
PRIVATE = 'private-flight-secret'
CAP = {'x-nh-singleflight': '1'}
KEY = {'idempotency-key': PRIVATE}
OPT = CAP | KEY


@pytest.fixture(autouse=True)
def cleanup_pool():
    yield
    reset_bridge_pool()


def _client(app, info):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver',
                             headers={'authorization': 'Bearer ' + info['client_token']})


async def test_one_dispatch_one_log_and_private_key_absent(tmp_path, monkeypatch, caplog):
    seen = []
    started, release = asyncio.Event(), asyncio.Event()

    async def upstream(request):
        seen.append(request)
        started.set()
        await asyncio.wait_for(release.wait(), 5)
        return _oa_ok_handler(request)

    app, path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    async with _client(app, info) as client:
        leader = asyncio.create_task(client.post(PATH, headers=OPT, json=BODY))
        await asyncio.wait_for(started.wait(), 5)
        waiter = asyncio.create_task(client.post(PATH, headers=OPT, json=BODY))
        async with asyncio.timeout(2):
            while not waiter.done() and not any(entry.followers for entry in app.state.http_flights.values()):
                await asyncio.sleep(0)
        assert not waiter.done()
        release.set()
        result, replay = await asyncio.gather(leader, waiter)
        retry = await client.post(PATH, headers=OPT | {'x-trace-id': 'trc-independent'}, json=BODY)
        assert len(seen) == 1 and result.status_code == replay.status_code == retry.status_code == 200
        assert result.content == replay.content == retry.content
        assert len({r.headers['x-request-id'] for r in (result, replay, retry)}) == 3
        assert retry.headers['x-nh-singleflight'] == replay.headers['x-nh-singleflight'] == 'replay'
        for r in (result, replay, retry):
            assert PRIVATE not in r.text + str(r.headers)
    assert PRIVATE not in caplog.text + str(seen[0].headers) + str(seen[0].url) + seen[0].content.decode()
    assert not set(OPT).intersection(seen[0].headers)
    with read_transaction(path) as db:
        logs = query_request_logs(db, page=1, page_size=20)
        assert logs['total'] == 1 and PRIVATE not in json.dumps(logs)
        assert PRIVATE not in str([tuple(row) for row in db.execute('SELECT * FROM diagnostic_events')])


async def test_auth_principal_payload_and_headers(tmp_path, monkeypatch):
    seen = []

    def upstream(request):
        seen.append(request)
        return _oa_ok_handler(request)

    app, path, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    with transaction(path) as db:
        other = create_client(db, {'id': 'cli-2', 'name': 'Other', 'text_tool_template': 'tpl-main', 'token': 'sk-other-token-000'})
    store.refresh_snapshot_from_db(path, force=True)
    async with _client(app, info) as client:
        first = await client.post(PATH, headers=OPT, json=BODY)
        assert first.status_code == 200
        for token, expected in [('wrong', 401), (info['off_token'], 403), (other['token'], 200)]:
            r = await client.post(PATH, headers=OPT | {'authorization': 'Bearer ' + token}, json=BODY)
            assert r.status_code == expected and 'x-nh-singleflight' not in r.headers
        for url, extra, body in [(PATH, {'x-session-id': 'other'}, BODY), (PATH, {'x-turn-id': 'other'}, BODY),
                                 (PATH, {'x-org': 'other'}, BODY), (PATH, {}, BODY | {'temperature': 0.1}),
                                 (PATH + '?route=other', {}, BODY), ('/v1/responses', {}, BODY)]:
            r = await client.post(url, headers=OPT | extra, json=body)
            assert r.status_code == 409 and r.json()['error']['code'] == 'idempotency_conflict'
        assert len(seen) == 2


async def test_no_opt_in_and_invalid_key(tmp_path, monkeypatch):
    seen = []

    def upstream(request):
        seen.append(request)
        return _oa_ok_handler(request)

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    async with _client(app, info) as client:
        for headers in [CAP, CAP, KEY, KEY, {'x-nh-idempotency-key': PRIVATE}]:
            assert (await client.post(PATH, headers=headers, json=BODY)).status_code == 200
        duplicate = await client.post(PATH, headers=OPT | {'x-nh-idempotency-key': PRIVATE}, json=BODY)
        assert duplicate.status_code == 400 and PRIVATE not in duplicate.text
        assert len(seen) == 5
        assert all(PRIVATE not in str(request.headers) for request in seen)


async def test_tool_call_result_only_once(tmp_path, monkeypatch):
    seen = []

    def upstream(request):
        seen.append(request)
        body = _oa_ok_handler(request).json()
        tool = {'id': 'call_1', 'type': 'function', 'function': {'name': 'ping', 'arguments': '{}'}}
        body['choices'][0].update(finish_reason='tool_calls', message={'role': 'assistant', 'content': None, 'tool_calls': [tool]})
        return httpx.Response(200, json=body)

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    payload = BODY | {'tools': [{'type': 'function', 'function': {'name': 'ping', 'parameters': {'type': 'object'}}}]}
    async with _client(app, info) as client:
        first = await client.post(PATH, headers=OPT, json=payload)
        assert first.status_code == 200 and first.json()['choices'][0]['message']['tool_calls'][0]['id'] == 'call_1'
        duplicate = await client.post(PATH, headers=OPT, json=payload)
        assert duplicate.status_code == 409 and duplicate.json()['error']['code'] == 'flight_unavailable'
        assert len(seen) == 1 and 'call_1' not in duplicate.text


@pytest.mark.parametrize('heartbeat', [0, .01])
async def test_sse_conflict_until_last_frame_and_no_resume(tmp_path, monkeypatch, heartbeat):
    seen = []
    started, release = asyncio.Event(), asyncio.Event()
    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'clients': {'cli-cc': {'heartbeat_s': heartbeat}}}))

    class Delayed(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield (b'data: {"id":"cmpl","object":"chat.completion.chunk","model":"gpt-4o",'
                   b'"choices":[{"index":0,"delta":{"role":"assistant","content":"ok"},"finish_reason":null}]}\n\n')
            started.set()
            await asyncio.wait_for(release.wait(), 5)
            yield (b'data: {"id":"cmpl","object":"chat.completion.chunk","model":"gpt-4o",'
                   b'"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n')
            yield b'data: [DONE]\n\n'

    def upstream(request):
        seen.append(request)
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=Delayed())

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    async with _client(app, info) as client:
        async def post():
            return await client.post(PATH, headers=OPT, json=BODY | {'stream': True})

        first = asyncio.create_task(post())
        try:
            await asyncio.wait_for(started.wait(), 10)
            overlap = await asyncio.wait_for(post(), 2)
            assert overlap.status_code == 409 and len(seen) == 1
        finally:
            release.set()
            result = await first
        assert result.status_code == 200 and result.text.count('[DONE]') == 1
        assert get_active_stream_count() == 0
        duplicate = await post()
        assert duplicate.status_code == 409 and duplicate.json()['error']['code'] == 'flight_unavailable'
        assert len(seen) == 1
