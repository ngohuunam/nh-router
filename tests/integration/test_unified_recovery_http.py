"""P08 ASGI lifecycle with per-client stream profiles, a mock relay and isolated SQLite."""
import asyncio
import json
import time

import httpx
import pytest
from protocol_bridge.stream_openai import OpenAIChatStreamParser

from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L3_protocol_bridge.upstream_exec_types import get_active_stream_count
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app
from tests.integration.test_continuity_http import Channel, _diagnostic, _statuses, isolated  # noqa: F401
from tests.sdk.stream_recovery_fixture import TrackedStream


COMMENT = b': keepalive\n\n'
PARTIAL = b'data: {"id":"test","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"HELD"}}]}\n\n'


def _setup(tmp_path, monkeypatch, exchange, *, mode='buffered', heartbeat=True):
    profile = {'stream': {'mode': mode}, 'heartbeat_s': 0.02 if heartbeat else 0, 'first_content_deadline_s': 60}
    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'clients': {'cli-cc': profile}}))
    app, db, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, exchange)
    return app, db, Channel(info['client_token'])


def _check_stream(channel, diag):
    start, *parts = channel.messages
    assert start['type'] == 'http.response.start' and start['status'] == 200
    assert dict(start['headers'])[b'content-type'].startswith(b'text/event-stream')
    assert all(m['type'] == 'http.response.body' for m in parts)
    assert all(m['more_body'] for m in parts[:-1])
    assert parts[-1]['more_body'] is False
    beats = diag['heartbeat_count']
    assert beats > 0 and [m['body'] for m in parts[:beats]] == [COMMENT] * beats
    parser = OpenAIChatStreamParser()
    for line in (COMMENT * beats).decode().splitlines():
        assert not list(parser.feed_sse_line(line))
    assert not parser.is_complete and not parser.terminal_error
    wire = b''.join(m['body'] for m in parts[beats:])
    assert COMMENT not in wire and b'HELD' not in wire
    return wire


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
async def test_same_pair_retry_after_heartbeat_delivers_one_success(tmp_path, monkeypatch, mode):
    calls = []

    async def exchange(request):
        calls.append(request.content)
        await channel.heartbeat.wait()
        if len(calls) == 1:
            return httpx.Response(502, json={'error': {'type': 'upstream_error'}})
        return _oa_ok_handler(request)

    app, db, channel = _setup(tmp_path, monkeypatch, exchange, mode=mode)
    await channel.run(app)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert _statuses(db) == [200]
    with read_transaction(db) as conn:
        assert conn.execute('SELECT total_tokens FROM request_logs').fetchone()[0] == 12
    diag = _diagnostic(db)
    assert diag['recovery_mode'] == ('live' if mode == 'direct' else 'buffered')
    assert diag['same_pair_retry_count'] == 1 and diag['dispatch_count'] == 2
    assert diag['semantic_committed'] and diag['completed']
    wire = _check_stream(channel, diag)
    assert wire.count(b'"hi"') == wire.count(b'[DONE]') == 1 and b'"error"' not in wire


@pytest.mark.parametrize('status,code', [(401, 'authentication_error'), (504, 'server_error')])
async def test_buffered_failure_after_heartbeat_sends_one_terminal(tmp_path, monkeypatch, status, code):
    offset = 0
    # Move only the budget clock. Leave the event loop and ASGI transport timers untouched.
    monkeypatch.setattr('app.atoms.L2_domain.session_continuity.atom.monotonic', lambda: time.monotonic() + offset)

    class Relay(TrackedStream):
        async def __aiter__(self):
            nonlocal offset
            yield PARTIAL
            await channel.heartbeat.wait()
            if status == 504:
                offset = 60
                yield b'data: [DONE]\n\n'
            else:
                yield b'data: {"error":{"code":"authentication_error","status_code":401,"message":"private relay text"}}\n\n'

    relay = Relay([])

    def exchange(request):
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=relay)

    app, db, channel = _setup(tmp_path, monkeypatch, exchange)
    await channel.run(app)
    assert relay.closed == 1 and _statuses(db) == [status]
    diag = _diagnostic(db)
    assert diag['recovery_mode'] == 'buffered' and diag['dispatch_count'] == 1
    assert not diag['semantic_committed'] and not diag['completed']
    if status == 504:
        assert diag['cancellation_source'] == 'router_deadline' and diag['deadline_remaining_ms'] == 0
    wire = _check_stream(channel, diag)
    assert wire.startswith(b'data: ') and wire.endswith(b'\n\n') and b'private' not in wire
    error = json.loads(wire.removeprefix(b'data: '))['error']
    assert error['code'] == code and error['message'].startswith(f'{status} ')


@pytest.mark.parametrize('heartbeat', [False, True])
@pytest.mark.parametrize('phase', ['read', 'backoff'])
async def test_disconnect_stops_buffered_work_and_logs_once(tmp_path, monkeypatch, phase, heartbeat):
    events = []

    async def disconnect():
        if heartbeat:
            await channel.heartbeat.wait()
        channel.incoming.put_nowait({'type': 'http.disconnect'})
        try:
            await asyncio.Event().wait()
        finally:
            events.append('cancelled')

    class Relay(TrackedStream):
        async def __aiter__(self):
            yield PARTIAL
            assert get_active_stream_count() == 1
            if phase == 'read':
                await disconnect()
            yield b'data: {"error":{"code":"upstream_error","message":"relay failed"}}\n\n'

    relay = Relay([])

    def exchange(request):
        events.append('dispatch')
        return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=relay)

    async def backoff(delay_ms):
        events.append('backoff')
        assert get_active_stream_count() == 0
        await disconnect()

    monkeypatch.setattr('app.atoms.L3_protocol_bridge.upstream_http_executor.atom.maybe_sleep_retry', backoff)
    app, db, channel = _setup(tmp_path, monkeypatch, exchange, heartbeat=heartbeat)
    with pytest.raises(asyncio.CancelledError):
        await channel.run(app)
    assert events == (['dispatch', 'cancelled'] if phase == 'read' else ['dispatch', 'backoff', 'cancelled'])
    assert relay.closed == 1 and _statuses(db) == [499]
    diag = _diagnostic(db)
    assert diag['recovery_mode'] == 'buffered' and diag['dispatch_count'] == 1
    assert diag['cancellation_source'] == 'downstream_disconnect'
    assert not diag['semantic_committed'] and not diag['completed']
    if heartbeat:
        start, *parts = channel.messages
        assert start['type'] == 'http.response.start' and start['status'] == 200
        assert len(parts) == diag['heartbeat_count'] > 0
        assert all(m['type'] == 'http.response.body' and m['body'] == COMMENT and m['more_body'] for m in parts)
    else:
        assert not channel.messages and diag['heartbeat_count'] == 0
