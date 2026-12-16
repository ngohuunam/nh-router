"""P08: verify the final recovery event and persisted logs, including failed attempts."""
import asyncio
import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import httpx
import pytest

from app.atoms.L2_domain.continuity_policy import parse_policy
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.upstream_exec_types import get_active_stream_count
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram  # noqa: F401
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


def terminal(exchange, status):
    with closing(sqlite3.connect(exchange.db)) as db:
        assert db.execute('select status_code, user_prompt from request_logs').fetchall() == [(status, '')]
        rows = db.execute("select event_code, context_json from diagnostic_events where source='session_continuity'")
        (code, event), = [(code, json.loads(raw)) for code, raw in rows if 'recovery_outcome' in raw]
        assert event['status_code'] == status and event['dispatch_count'] == len(exchange.requests)
        assert get_active_stream_count() == 0
        for table in ('request_logs', 'request_attempts', 'diagnostic_events'):
            for row in db.execute(f'select * from {table}'):
                assert 'PRIVATE_' not in str(row), table
    return code, event


def profiled(tmp_path, scripts, mode, *, preset='standard', cap=1, clock=lambda: 0):
    leg = dict(leg_id='primary', protocol='openai_responses', model_id='gpt-5', base_url='https://93.184.216.34',
               provider_pcaps={'origin_protocol': 'openai_responses'}, preset=preset)
    ex = OfflineExchange(tmp_path, scripts=scripts, legs=[leg])
    ex.payload['input'][0]['content'][0]['text'] = 'PRIVATE_PROMPT'
    policy = parse_policy(json.dumps({'default': {'stream': {'mode': mode}, 'max_dispatches': cap}}))
    ex.options = replace(ex.options, continuity=RequestBudget(policy, 0, clock))
    return ex


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
@pytest.mark.parametrize('preset,expected', [('standard', 'dispatch_limit'), ('fail_fast', 'script_stop')])
async def test_same_failure_different_stop_reasons(tmp_path, mode, preset, expected):
    failure = httpx.Response(503, json={'error': {'message': 'PRIVATE_PROMPT echoed by upstream'}})
    ex = profiled(tmp_path, [failure], mode, preset=preset)
    response, wire = await ex.run()
    assert not wire and response.status_code == 502 and len(ex.requests) == 1
    assert response.attempts[0].script_action == ('stop' if preset == 'fail_fast' else 'retry')
    code, event = terminal(ex, 502)
    assert code == 'NH_REQUEST_RECOVERY_EXHAUSTED' and event['recovery_outcome'] == expected
    assert event['first_semantic_content_ms'] is None and not event['completed']


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
async def test_retry_success_omits_first_error_body(tmp_path, mode):
    ex = profiled(tmp_path, [httpx.Response(503, text='PRIVATE_BODY'),
                            response_frames(marker='PRIVATE_OUTPUT', success=True, tools=True)], mode, cap=2)
    response, wire = await ex.run()
    assert response.ok and b'PRIVATE_OUTPUT' in wire and ex.requests[0] == ex.requests[1]
    code, event = terminal(ex, 200)
    assert code == 'NH_REQUEST_RECOVERY_SUCCEEDED' and event['recovery_outcome'] == 'recovered'
    assert event['completed'] and event['same_pair_retry_count'] == 1
    ex.assert_closed()


@pytest.mark.parametrize('mode,expected', [('direct', 'post_commit_failure'), ('buffered', 'script_stop')])
async def test_stream_error_keeps_client_protocol_and_omits_message_in_db(tmp_path, mode, expected):
    frames = response_frames(marker='PRIVATE_DELTA', error={'code': 'upstream_error', 'message': 'PRIVATE_ERROR'})
    ex = profiled(tmp_path, [frames], mode, preset='fail_fast')
    _, wire = await ex.run()
    if mode == 'direct':
        assert wire.count(b'event: error') == 1 and b'PRIVATE_ERROR' in wire
    else:
        assert not wire
    _, event = terminal(ex, 502)
    assert event['recovery_outcome'] == expected and event['semantic_committed'] == (mode == 'direct')
    ex.assert_closed()


@pytest.mark.parametrize('expected,status', [('router_deadline', 504), ('buffer_byte_limit', 502)])
async def test_buffer_limit_precedes_script_stop(tmp_path, monkeypatch, expected, status):
    from app.atoms.L3_protocol_bridge import stream_and_response_bridge
    original = stream_and_response_bridge.atom.resolve_stream_recovery

    def smaller_buffer(*args, **kwargs):
        buffer = original(*args, **kwargs)
        buffer.max_bytes = 8 * 1024 * 1024
        return buffer

    monkeypatch.setattr(stream_and_response_bridge.atom, 'resolve_stream_recovery', smaller_buffer)
    now = 0

    class Limited(TrackedStream):
        async def __aiter__(self):
            nonlocal now
            yield self.frames[0]
            if expected == 'router_deadline':
                now = 600
                yield self.frames[1]
            else:
                yield b':' + b'x' * (8 * 1024 * 1024)

    ex = profiled(tmp_path, [Limited(response_frames(marker='PRIVATE_TEMP'))], 'buffered', clock=lambda: now)
    response, wire = await ex.run()
    assert response.status_code == status and not wire and not ex.sidecar.writes
    code, event = terminal(ex, status)
    assert code == ('NH_REQUEST_DEADLINE_EXHAUSTED' if status == 504 else 'NH_REQUEST_RECOVERY_EXHAUSTED')
    assert event['recovery_outcome'] == expected and not event['semantic_committed']
    ex.assert_closed()


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
async def test_http_writer_deadline_cancellation_logs_504(tmp_path, mode):
    reading = asyncio.Event()

    class Waiting(TrackedStream):
        async def __aiter__(self):
            yield b''.join(self.frames[:6])
            reading.set()
            await asyncio.Event().wait()

    ex = profiled(tmp_path, [Waiting(response_frames(marker='PRIVATE_DELTA'))], mode)
    task = asyncio.create_task(ex.run())
    try:
        await asyncio.wait_for(reading.wait(), 3)
        ex.options.continuity.deadline_hit()
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    code, event = terminal(ex, 504)
    assert code == 'NH_REQUEST_DEADLINE_EXHAUSTED' and event['cancellation_source'] == 'router_deadline'
    assert event['semantic_committed'] == (mode == 'direct')
    ex.assert_closed()
