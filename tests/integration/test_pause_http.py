"""HTTP/ASGI boundary for structured rate-limit failures with an isolated mock relay."""
import json

import httpx
import pytest

from app.atoms.L1_persistence.sqlite_tx import read_transaction
from tests.atoms.test_L4b_http_proxy import _seed_proxy_app
from tests.integration.test_continuity_http import Channel, _diagnostic, _statuses, isolated  # noqa: F401
from tests.integration.test_unified_recovery_http import COMMENT, PARTIAL


CODE = 'openai_low_cache_paused'
PRIVATE = 'private payload sk-up-secret-111111'


@pytest.fixture(autouse=True)
def reset_pause(monkeypatch):
    from app.atoms.L2_domain.cache_pause import clear_pause_state

    monkeypatch.setenv('NH_LOW_CACHE_PAUSE_S', '51')
    clear_pause_state()
    yield
    clear_pause_state()


@pytest.mark.parametrize('mode,source', [
    ('json', 'http'), ('legacy', 'http'), ('direct', 'http'), ('buffered', 'http'), ('json', 'gateway'),
    ('direct', 'sse'), ('buffered', 'sse'), ('direct', 'content'), ('direct', 'heartbeat'), ('buffered', 'heartbeat'),
])
async def test_pause_asgi_status_retry_after_and_single_terminal(tmp_path, monkeypatch, mode, source):
    profile = {'stream': {'mode': mode}, 'heartbeat_s': 0.02 if source == 'heartbeat' else 0}
    if mode in ('direct', 'buffered'):
        monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'clients': {'cli-cc': profile}}))
    calls = []

    async def exchange(request):
        calls.append(request.url.path)
        headers = {'Retry-After': '37', 'X-Private': PRIVATE, 'Set-Cookie': PRIVATE}
        error = {'code': CODE, 'message': PRIVATE}
        if source == 'heartbeat':
            await channel.heartbeat.wait()
        if source in ('sse', 'content'):
            headers['content-type'] = 'text/event-stream'
            frame = b'data: ' + json.dumps({'error': error}).encode() + b'\n\n'
            return httpx.Response(200, content=(PARTIAL if source == 'content' else b'') + frame, headers=headers)
        if source == 'gateway':
            nested = json.dumps({'error': {**error, 'type': 'permission_error'}})
            return httpx.Response(502, json={'error': {'code': 'upstream_error', 'message': nested}}, headers=headers)
        return httpx.Response(429, json={'response': {'error': error}}, headers=headers)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'], stream=mode != 'json')
    await channel.run(app)
    assert len(calls) == 1 and _statuses(db) == [429]
    assert _diagnostic(db)['dispatch_count'] == 1
    start, *rest = channel.messages
    assert all(m['type'] == 'http.response.body' for m in rest)
    wire = b''.join(m['body'] for m in rest)
    assert b'private payload' not in wire and b'sk-up-secret' not in wire and b'[DONE]' not in wire
    assert b'sk-up-secret' not in repr(start['headers']).encode()
    if source in ('content', 'heartbeat'):
        assert start['status'] == 200
        assert wire.count(b'"error"') == 1 and (COMMENT in wire) == (source == 'heartbeat')
        assert (b'HELD' in wire) == (source == 'content')
        error = json.loads(wire.rsplit(b'data: ', 1)[1])['error']
        assert error['retry_after'] == 37
    else:
        headers = dict(start['headers'])
        assert start['status'] == 429 and headers[b'retry-after'] == b'37'
        assert b'x-private' not in headers and b'set-cookie' not in headers
        assert b'x-request-id' in headers and b'x-trace-id' in headers
        error = json.loads(wire)['error']
    assert error['code'] == error['upstream_code'] == CODE and error['message'].startswith('429 ')
    with read_transaction(db) as conn:
        attempt, = conn.execute('SELECT status_code, error_code, error_message FROM request_attempts')
        assert tuple(attempt[:2]) == (502 if source == 'gateway' else 429, CODE) and 'private payload' not in attempt[2]
        assert conn.execute("SELECT status FROM leg_credentials WHERE id='cred-1'").fetchone()[0] == 'active'
        event, = conn.execute("SELECT context_json FROM diagnostic_events WHERE event_code='NH_UPSTREAM_RATE_LIMIT'")
        detail = json.loads(event[0])
        assert 'private payload' not in event[0] and 'sk-up-secret' not in event[0]
        assert detail['normalized_status'] == 429 and detail['upstream_code'] == CODE
        assert detail['original_status'] == {'gateway': 502, 'sse': 200, 'content': 200}.get(source, 429)
        assert detail['retry_after_s'] == 37 and detail['retry_after_source'] == 'header'
        assert detail['action'] == ('stop' if source == 'content' else 'next_leg')
        assert detail['failure_scope'] == 'credential' and detail['post_commit'] is (source == 'content')


@pytest.mark.parametrize('header,delay', [(None, '51'), ('invalid', '51'), ('9999999', '3600')])
async def test_pause_http_fallback_and_clamp(tmp_path, monkeypatch, header, delay):
    def exchange(request):
        headers = {'Retry-After': header} if header else {}
        return httpx.Response(429, json={'error': {'code': CODE}}, headers=headers)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'], stream=False)
    await channel.run(app)
    assert _statuses(db) == [429]
    assert dict(channel.messages[0]['headers'])[b'retry-after'] == delay.encode()


@pytest.mark.parametrize('source', ['json', 'sse', 'heartbeat'])
async def test_ordinary_rate_limit_keeps_error_script_status_and_valid_delay(tmp_path, monkeypatch, source):
    from app.atoms.L2_domain.cache_pause import pause_remaining

    if source == 'heartbeat':
        monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"clients":{"cli-cc":{"heartbeat_s":0.02}}}')

    async def exchange(request):
        error = {'code': 'rate_limit_exceeded', 'message': f'{PRIVATE} {CODE}'}
        headers = {'Retry-After': '13', 'X-Private': PRIVATE}
        if source == 'heartbeat':
            await channel.heartbeat.wait()
        if source == 'sse':
            headers['content-type'] = 'text/event-stream'
            return httpx.Response(200, content=b'data: ' + json.dumps({'error': error}).encode() + b'\n\n', headers=headers)
        return httpx.Response(429, json={'error': error}, headers=headers)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'], stream=source != 'json')
    await channel.run(app)
    assert _statuses(db) == [429]
    start, *rest = channel.messages
    assert b'x-private' not in dict(start['headers'])
    wire = b''.join(m['body'] for m in rest)
    assert CODE.encode() not in wire and b'private payload' not in wire
    if source == 'heartbeat':
        assert start['status'] == 200 and wire.startswith(COMMENT) and wire.count(b'data: ') == 1
        error = json.loads(wire.rsplit(b'data: ', 1)[1])['error']
        assert error['retry_after'] == 13
    else:
        assert start['status'] == 429 and dict(start['headers'])[b'retry-after'] == b'13'
        error = json.loads(wire)['error']
    assert error['code'] == 'rate_limit_exceeded' and error['message'].startswith('429 ')
    with read_transaction(db) as conn:
        assert conn.execute("SELECT status FROM leg_credentials WHERE id='cred-1'").fetchone()[0] == 'cooldown'
    assert pause_remaining('prov-oa', 'cred-1', 1) == 0


@pytest.mark.parametrize('status', [400, 429])
async def test_invalid_retry_after_and_echoed_secret_are_not_forwarded(tmp_path, monkeypatch, status):
    def exchange(request):
        headers = {'Retry-After': PRIVATE, 'X-Mirror': PRIVATE}
        return httpx.Response(status, json={'error': {'message': 'denied'}}, headers=headers)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'], stream=False)
    await channel.run(app)
    assert _statuses(db) == [status]
    headers = dict(channel.messages[0]['headers'])
    assert b'x-mirror' not in headers and b'retry-after' not in headers


async def test_post_commit_regular_quota_preserves_code_without_cache_pause(tmp_path, monkeypatch):
    from app.atoms.L2_domain.cache_pause import pause_remaining

    def exchange(request):
        headers = {'Retry-After': '18', 'content-type': 'text/event-stream'}
        frame = b'data: {"error":{"code":"insufficient_quota","message":"denied"}}\n\n'
        return httpx.Response(200, headers=headers, content=PARTIAL + frame)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'])
    await channel.run(app)
    assert _statuses(db) == [429]
    wire = b''.join(part.get('body', b'') for part in channel.messages)
    error = json.loads(wire.rsplit(b'data: ', 1)[1])['error']
    assert error['upstream_code'] == 'insufficient_quota' and error['retry_after'] == 18
    with read_transaction(db) as conn:
        attempt, = conn.execute('SELECT status_code, error_code FROM request_attempts')
        assert tuple(attempt) == (429, 'insufficient_quota')
    assert pause_remaining('prov-oa', 'cred-1', 1) == 0
