"""Raw ASGI receive/send + real bridge + isolated SQLite/MockTransport."""
import asyncio
import json

import httpx
import pytest
from protocol_bridge.stream_openai import OpenAIChatStreamParser

from app.atoms.L0_foundation.log_correlation import get_log_context
from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app


class Channel:
    def __init__(self, token, *, stream=True, upload=False):
        path = '/v1/chat/completions'
        self.scope = {
            'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'},
            'method': 'POST', 'scheme': 'http', 'http_version': '1.1', 'path': path,
            'raw_path': path.encode(), 'root_path': '', 'query_string': b'',
            'server': ('offline', 80), 'client': ('127.0.0.1', 1),
            'headers': [(b'content-type', b'application/json'), (b'authorization', f'Bearer {token}'.encode())],
        }
        self.messages = []
        self.receiving = False
        self.heartbeat = asyncio.Event()
        self.incoming = asyncio.Queue()
        payload = {'model': 'gpt-4o', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': stream}
        self.incoming.put_nowait({'type': 'http.request', 'body': json.dumps(payload).encode(), 'more_body': upload})

    async def receive(self):
        assert not self.receiving, 'concurrent ASGI readers'
        self.receiving = True
        try:
            return await self.incoming.get()
        finally:
            self.receiving = False

    async def send(self, message):
        self.messages.append(message)
        if message.get('body') == b': keepalive\n\n':
            self.heartbeat.set()

    async def run(self, app):
        context = get_log_context()
        before = asyncio.all_tasks()
        try:
            async with asyncio.timeout(5):
                await app(self.scope, self.receive, self.send)
        finally:
            assert get_log_context() is context
            assert not self.receiving
            assert get_active_stream_count() == 0
            assert not (asyncio.all_tasks() - before)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    yield
    reset_bridge_pool()


def _statuses(path):
    with read_transaction(path) as conn:
        return [row[0] for row in conn.execute('SELECT status_code FROM request_logs')]


def _diagnostic(path):
    with read_transaction(path) as conn:
        events = query_diagnostic_events(conn, source='session_continuity')['items']
        terminal, = [ev for ev in events if 'heartbeat_count' in ev['context']]
        return terminal['context']


@pytest.mark.parametrize('mode', ['live', 'buffered', 'retry'])
async def test_heartbeat_is_transport_only(tmp_path, monkeypatch, mode):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"clients":{"cli-cc":{"heartbeat_s":0.02}}}')
    if mode == 'buffered':
        monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"buffer","client_ids":["cli-cc"]}]')
    calls = []

    async def exchange(request):
        calls.append(request.content)
        if mode == 'retry' and len(calls) == 1:
            return httpx.Response(502, json={'error': {'type': 'upstream_error'}})
        await channel.heartbeat.wait()
        return _oa_ok_handler(request)

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'])
    await channel.run(app)
    assert len(calls) == (2 if mode == 'retry' else 1) and len(set(calls)) == 1
    assert _statuses(db) == [200]
    start, *rest = channel.messages
    assert start['status'] == 200
    assert dict(start['headers'])[b'x-accel-buffering'] == b'no'
    assert all(m['type'] == 'http.response.body' for m in rest)
    assert rest[0]['body'] == b': keepalive\n\n'
    assert rest[-1]['more_body'] is False
    parser = OpenAIChatStreamParser()
    assert not [event for line in rest[0]['body'].decode().splitlines() for event in parser.feed_sse_line(line)]
    assert not parser.is_complete
    content = b''.join(m['body'] for m in rest[1:])
    for line in content.decode().splitlines():
        parser.feed_sse_line(line)
    assert parser.is_complete and not parser.terminal_error
    assert content.count(b'[DONE]') == 1 and content.count(b'"hi"') == 1
    assert b': keepalive' not in content[content.index(b'data:'):]
    diag = _diagnostic(db)
    assert diag['heartbeat_count'] == sum(m['body'] == b': keepalive\n\n' for m in rest)
    assert diag['semantic_committed']


@pytest.mark.parametrize('mode', ['json', 'live', 'buffered', 'heartbeat'])
async def test_cancel_during_upstream_wait_logs_once(tmp_path, monkeypatch, mode):
    if mode == 'heartbeat':
        monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"clients":{"cli-cc":{"heartbeat_s":0.02}}}')
    if mode == 'buffered':
        monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"buffer","client_ids":["cli-cc"]}]')
    events = []

    async def exchange(request):
        events.append('dispatch')
        try:
            if mode == 'heartbeat':
                await channel.heartbeat.wait()
            channel.incoming.put_nowait({'type': 'http.disconnect'})
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            events.append('released')

    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'], stream=mode != 'json')
    with pytest.raises(asyncio.CancelledError):
        await channel.run(app)
    assert events == ['dispatch', 'released']
    assert bool(channel.messages) == (mode == 'heartbeat')
    assert all(m.get('body', b'') in (b'', b': keepalive\n\n') for m in channel.messages)
    assert _statuses(db) == [499]
    diag = _diagnostic(db)
    assert diag['cancellation_source'] == 'downstream_disconnect'
    assert not diag['semantic_committed'] and not diag['tool_committed']
    assert (diag['heartbeat_count'] > 0) == (mode == 'heartbeat')


async def test_request_body_counts_against_deadline(tmp_path, monkeypatch):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"clients":{"cli-cc":{"first_content_deadline_s":0.05}}}')
    calls = []
    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, calls.append)
    channel = Channel(info['client_token'], upload=True)
    await channel.run(app)
    assert channel.messages[0]['status'] == 408 and not calls


async def test_disconnect_in_retry_backoff_prevents_second_call(tmp_path, monkeypatch):
    calls = []

    def exchange(request):
        calls.append('dispatch')
        return httpx.Response(502, json={'error': {'type': 'upstream_error'}})

    async def backoff(delay_ms):
        calls.append('backoff')
        channel.incoming.put_nowait({'type': 'http.disconnect'})
        await asyncio.Event().wait()

    monkeypatch.setattr('app.atoms.L3_protocol_bridge.upstream_http_executor.atom.maybe_sleep_retry', backoff)
    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    channel = Channel(info['client_token'])
    with pytest.raises(asyncio.CancelledError):
        await channel.run(app)
    assert calls == ['dispatch', 'backoff']
    assert _statuses(db) == [499]
