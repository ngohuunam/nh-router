"""Opted-in transport comments are independent of protocol output."""
import asyncio
import json
import time
from types import SimpleNamespace

import pytest

from app.atoms.L3_protocol_bridge.stream_log_flusher import BridgedResponse


def _response(operation, proto, events):
    from app.atoms.L4b_http.http_proxy_heartbeat import HeartbeatResponse

    budget = SimpleNamespace(finished=False, policy=SimpleNamespace(heartbeat_s=0.01, enabled=True), hard_end=time.monotonic()+5,
                             deadline_hit=lambda: events.append('deadline'), heartbeat=lambda: events.append('beat'), headers=lambda: None,
                             disconnect=lambda: events.append('disconnect'))
    return HeartbeatResponse(operation, proto, {'x-request-id': 'req-a', 'x-trace-id': 'trc-a'}, budget)


async def _connected():
    await asyncio.Event().wait()


@pytest.mark.parametrize('proto', ['openai', 'openai_responses', 'anthropic', 'gemini_v1beta'])
def test_post_header_error_is_native_and_single(proto):
    async def run():
        sent, events = [], []
        release = asyncio.Event()

        async def send(message):
            sent.append(message)
            if message.get('body') == b': keepalive\n\n':
                release.set()

        async def operation():
            await release.wait()
            return BridgedResponse(False, 429, False, {}, {'error': {'message': 'private raw text', 'upstream_code': 'quota_exceeded'}})

        await asyncio.wait_for(_response(operation, proto, events)({'type': 'http'}, _connected, send), 1)
        assert events == ['beat']
        assert [m['status'] for m in sent if 'status' in m] == [200]
        assert sent[1]['body'] == b': keepalive\n\n'
        body = b''.join(m.get('body', b'') for m in sent)
        assert body.count(b'data: ') == 1 and b'private' not in body and b'[DONE]' not in body
        assert body.count(b'event: error') == int(proto in {'anthropic', 'openai_responses'})
        result = json.loads(body.split(b'data: ')[1])
        assert result.get('error', result)['upstream_code'] == 'quota_exceeded'
        if proto == 'openai_responses':
            assert result['type'] == 'error' and result['code'] == 'rate_limit_exceeded'
        elif proto == 'anthropic':
            assert result['error']['type'] == 'rate_limit_error'
        elif proto == 'gemini_v1beta':
            assert result['error']['status'] == 'RESOURCE_EXHAUSTED'
        else:
            assert result['error']['code'] == 'rate_limit_exceeded'
        assert sent[-1]['more_body'] is False

    asyncio.run(run())


async def test_stalled_heartbeat_send_releases_bridge_at_hard_deadline():
    events = []

    async def send(message):
        await asyncio.Event().wait()

    async def operation():
        try:
            await asyncio.Event().wait()
        finally:
            events.append('closed')

    response = _response(operation, 'openai', events)
    response.budget.hard_end = time.monotonic() + 0.08
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(response({'type': 'http'}, _connected, send), 1)
    assert events == ['deadline', 'closed']


def test_early_failure_preserves_http_status():
    async def run():
        sent, events = [], []

        async def send(message):
            sent.append(message)

        async def operation():
            return BridgedResponse(False, 400, False, {}, {'error': {'code': 'invalid_request_error'}})

        await _response(operation, 'openai', events)({'type': 'http'}, _connected, send)
        assert not events and sent[0]['status'] == 400
        assert json.loads(sent[1]['body'])['error']['code'] == 'invalid_request_error'

    asyncio.run(run())


async def test_final_result_waiting_for_log_does_not_trigger_early_headers():
    sent, events = [], []

    async def send(message):
        sent.append(message)

    async def operation():
        response.budget.finished = True
        await asyncio.sleep(0.035)
        return BridgedResponse(False, 401, False, {}, {'error': {'code': 'unauthenticated'}})

    response = _response(operation, 'openai', events)
    await response({'type': 'http'}, _connected, send)
    assert not events and sent[0]['status'] == 401


async def test_bridge_finished_during_header_send_skips_pending_comment():
    sent, events = [], []
    sending, finished = asyncio.Event(), asyncio.Event()

    async def send(message):
        sent.append(message)
        if message['type'] == 'http.response.start':
            sending.set()
            await finished.wait()

    async def operation():
        await sending.wait()
        response.budget.finished = True
        finished.set()
        return BridgedResponse(False, 504, False, {}, {'error': {'code': 'router_deadline'}})

    response = _response(operation, 'openai', events)
    response.budget.headers = lambda: events.append('headers')
    await asyncio.wait_for(response({'type': 'http'}, _connected, send), 2)
    assert [m['type'] for m in sent] == ['http.response.start', 'http.response.body']
    assert sent[0]['status'] == 200 and sent[1]['more_body'] is False
    assert json.loads(sent[1]['body'].removeprefix(b'data: '))['error']['message'].startswith('504 ')
    assert events == ['headers']


async def test_disconnect_during_first_comment_keeps_headers_without_counting_beat():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget

    writing = asyncio.Event()
    budget = RequestBudget(ContinuityPolicy(heartbeat_s=0.01), time.monotonic())

    async def operation():
        await asyncio.Event().wait()

    async def receive():
        await writing.wait()
        return {'type': 'http.disconnect'}

    async def send(message):
        if message['type'] == 'http.response.body':
            assert message['body'] == b': keepalive\n\n'
            writing.set()
            await asyncio.Event().wait()

    response = _response(operation, 'openai', [])
    response.budget = budget
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(response({'type': 'http'}, receive, send), 2)
    assert budget.cancel_source == 'downstream_disconnect' and budget.first_header is not None
    assert budget.first_semantic is None and budget.beats == 0


def test_send_failure_closes_iterator_racing_with_heartbeat():
    async def run():
        events = []
        release, ready = asyncio.Event(), asyncio.Event()

        class Iterator:
            async def aclose(self):
                events.append('closed')

        async def send(message):
            if message.get('body'):
                release.set()
                await ready.wait()
                raise OSError('send failed')

        async def operation():
            await release.wait()
            ready.set()
            return BridgedResponse(True, 200, True, {}, stream_iter=Iterator())

        with pytest.raises(OSError):
            await asyncio.wait_for(_response(operation, 'openai', events)({'type': 'http'}, _connected, send), 1)
        assert events == ['disconnect', 'closed']

    asyncio.run(run())


def test_post_content_disconnect_finishes_asgi_and_closes_iterator():
    async def run():
        events = []
        emitted = asyncio.Event()

        async def receive():
            await emitted.wait()
            return {'type': 'http.disconnect'}

        async def send(message):
            if message.get('body', b'').startswith(b'data:'):
                emitted.set()

        async def stream():
            try:
                yield b'data: hello\n\n'
                await asyncio.Event().wait()
            finally:
                events.append('closed')

        async def operation():
            return BridgedResponse(True, 200, True, {}, stream_iter=stream())

        await asyncio.wait_for(_response(operation, 'openai', events)({'type': 'http'}, receive, send), 1)
        assert events == ['disconnect', 'closed']

    asyncio.run(run())
