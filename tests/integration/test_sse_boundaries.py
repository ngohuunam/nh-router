"""SSE commit and terminal behavior with real translators and synthetic HTTP streams."""
import json
import sqlite3
from contextlib import closing

import httpx
import pytest

from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from tests.atoms.test_L3_stream_and_response_bridge import _make_open_stream
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import RecordingSidecar, TrackedStream, response_frames


def _frame(kind, **fields):
    payload = {'type': kind, **fields}
    return f'event: {kind}\ndata: {json.dumps(payload)}\n\n'.encode()


def _exchange(tmp_path, tap, scripts, *, buffered=False):
    exchange = OfflineExchange(tmp_path, scripts=scripts, policies=(policy(),) if buffered else ())
    if not tap:
        exchange.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'parameters': {'type': 'object'}}]
    return exchange


@pytest.mark.parametrize('tap', [True, False])
async def test_empty_prelude_can_retry_before_first_output(tmp_path, tap, observed_stream_translators):
    failed = [_frame('response.created', response={'id': 'resp_discard'}), b': heartbeat\n\n',
              _frame('response.refusal.delta', delta=''), _frame('response.function_call_arguments.delta', delta=''),
              _frame('error', code='upstream_error', message='failed prelude')]
    exchange = _exchange(tmp_path, tap, [failed, response_frames(marker='GOOD', success=True)])
    response, wire = await exchange.run()
    exchange.assert_closed()
    assert response.ok and response.is_stream and len(exchange.requests) == 2
    assert [mode for mode, _ in observed_stream_translators] == [tap, tap]
    assert exchange.requests[0] == exchange.requests[1]
    assert b'resp_discard' not in wire and b'failed prelude' not in wire
    assert wire.count(b'event: response.completed\n') == 1 and b'GOOD' in wire


class _NoReadPastTerminal(TrackedStream):
    async def __aiter__(self):
        for frame in self.frames:
            yield frame
        raise AssertionError('A confirmed terminal error must not wait for further network reads')


@pytest.mark.parametrize('tap', [True, False])
@pytest.mark.parametrize('buffered', [True, False])
async def test_terminal_error_does_not_wait_for_eof(tmp_path, tap, buffered, observed_stream_translators):
    stream = _NoReadPastTerminal([_frame('response.output_text.delta', delta='sent-once'),
                                  _frame('error', code='insufficient_quota', message='quota exhausted')[:-1]])
    exchange = _exchange(tmp_path, tap, [stream], buffered=buffered)
    response, wire = await exchange.run()
    exchange.assert_closed()
    assert [mode for mode, _ in observed_stream_translators] == [tap]
    assert len(exchange.requests) == 1 and not exchange.sidecar.writes
    if buffered:
        assert not response.ok and response.status_code == 429 and wire == b''
    else:
        assert wire.count(b'sent-once') == wire.count(b'event: error\n') == 1
        assert b'429 ' in wire and b'response.completed' not in wire


@pytest.mark.parametrize('tap', [True, False])
async def test_truncated_terminal_emits_only_one_valid_native_error(tmp_path, tap):
    exchange = _exchange(tmp_path, tap, [[_frame('response.output_text.delta', delta='first'),
                                          b'event: error\ndata: {"type":']])
    response, wire = await exchange.run()
    exchange.assert_closed()
    assert response.ok and len(exchange.requests) == 1 and wire.count(b'first') == 1
    assert wire.count(b'event: error\n') == 1 and wire.endswith(b'\n\n')
    assert json.loads(wire.split(b'event: error\ndata: ')[1])['type'] == 'error'
    assert b'response.completed' not in wire and b'[DONE]' not in wire


@pytest.mark.parametrize('tap', [True, False])
async def test_tool_done_then_pause_is_one_terminal_without_replay(tmp_path, tap, observed_stream_translators):
    from app.atoms.L2_domain.cache_pause import clear_pause_state

    tool = {'id': 'fc_1', 'call_id': 'call_1', 'type': 'function_call', 'name': 'run', 'arguments': '{}'}
    cause = {'code': 'openai_low_cache_paused', 'message': 'private pause detail', 'type': 'rate_limit_error'}
    frames = [_frame('response.output_item.done', output_index=0, item=tool),
              _frame('response.failed', response={'status': 'failed', 'error': cause})]
    stream = TrackedStream(frames)
    upstream = httpx.Response(200, headers={'Content-Type': 'text/event-stream', 'Retry-After': '37'}, stream=stream)
    exchange = _exchange(tmp_path, tap, [upstream])
    clear_pause_state()
    try:
        response, wire = await exchange.run()
    finally:
        clear_pause_state()
    assert stream.closed == 1 and len(exchange.requests) == 1 and not exchange.sidecar.writes
    assert [mode for mode, _ in observed_stream_translators] == [tap]
    assert response.ok and response.is_stream and wire.count(b'event: response.output_item.done\n') == 1
    assert wire.count(b'event: error\n') == 1 and wire.endswith(b'\n\n')
    assert b'response.failed' not in wire and b'response.completed' not in wire and b'[DONE]' not in wire
    terminal = json.loads(wire.split(b'event: error\ndata: ')[1])
    assert terminal['type'] == 'error' and terminal['code'] == cause['code']
    assert terminal['retry_after'] == 37
    with closing(sqlite3.connect(exchange.db)) as conn:
        row, = conn.execute('SELECT status_code,final_error_class,final_error_message,total_tokens FROM request_logs')
        event, = conn.execute("SELECT context_json FROM diagnostic_events WHERE event_code='NH_REQUEST_RECOVERY_EXHAUSTED'")
    assert row == (429, '429', cause['code'], 0)
    state = json.loads(event[0])
    assert state['tool_committed'] and state['semantic_committed'] and not state['completed']


@pytest.mark.parametrize('close_failure', [True, False])
async def test_live_stages_sidecar_until_successful_close(close_failure):
    payload = {'model': 'gpt-5', 'stream': True, 'input': 'test'}
    opened, released, _ = _make_open_stream(chunks=response_frames(marker='OK', success=True, tools=True),
        up_proto='openai_responses', src_proto='openai_responses', payload=payload)
    inbound = adapt_inbound_request(endpoint_path='/v1/responses', headers={}, payload=payload,
        client_id='cli', request_id='req-sidecar')
    sidecar = RecordingSidecar()
    release = opened._release_fn

    def close():
        release()
        if close_failure:
            raise RuntimeError('late release failed')

    opened._release_fn = close
    stream = iter_live_sse_stream(opened, inbound=inbound, selection=None,
        client_caps=resolve_client_capabilities('openai_responses'), sidecar=sidecar)
    if close_failure:
        with pytest.raises(RuntimeError, match='late release failed'):
            [chunk async for chunk in stream]
        assert not sidecar.writes
    else:
        assert b'response.completed' in b''.join([chunk async for chunk in stream])
        assert sidecar.writes
    assert released['n'] == 1


@pytest.mark.parametrize('tap', [True, False])
@pytest.mark.parametrize('terminal', ['completed', 'incomplete'])
async def test_responses_terminal_is_not_followed_by_second_terminal(tmp_path, tap, terminal):
    frames = response_frames(success=True)
    frames[-1] = _frame('response.' + terminal, response={'id': 'r1', 'status': terminal,
                       'incomplete_details': {'reason': 'max_output_tokens'} if terminal == 'incomplete' else None})
    frames.append(_frame('error', code='upstream_error', message='after terminal'))
    exchange = _exchange(tmp_path, tap, [frames])
    result, wire = await exchange.run()
    assert result.ok and len(exchange.requests) == 1
    assert wire.count(b'event: response.' + terminal.encode() + b'\n') == 1
    assert b'event: error' not in wire
    if terminal == 'incomplete':
        assert b'response.completed' not in wire
    exchange.assert_closed()


async def test_buffer_observes_semantic_before_commit(tmp_path):
    exchange = _exchange(tmp_path, True, [response_frames(success=True)], buffered=True)
    await exchange.run()
    with closing(sqlite3.connect(exchange.db)) as conn:
        context, = conn.execute("SELECT context_json FROM diagnostic_events WHERE event_code='NH_REQUEST_COMPLETED'").fetchone()
    data = json.loads(context)
    assert data['first_upstream_headers_ms'] <= data['first_upstream_byte_ms'] <= data['first_observed_semantic_ms']
    assert data['first_observed_semantic_ms'] <= data['downstream_commit_ms']


@pytest.mark.parametrize('tap', [True, False])
async def test_mid_argument_disconnect_from_provider_never_replays(tmp_path, tap):
    tool = {'type': 'function_call', 'name': 'lookup', 'call_id': 'call_once', 'id': 'fc_only', 'arguments': ''}
    frames = [_frame('response.output_item.added', output_index=0, item=tool),
              _frame('response.function_call_arguments.delta', output_index=0, item_id='fc_only', delta='{"partial":'),
              _frame('error', code='upstream_error', message='failed during arguments')]
    ex = _exchange(tmp_path, tap, [frames])
    result, wire = await ex.run()
    ex.assert_closed()
    assert result.is_stream and len(ex.requests) == 1 and not ex.sidecar.writes
    assert wire.count(b'partial') == wire.count(b'event: response.output_item.added') == 1
    assert wire.count(b'event: error\n') == 1 and b'response.completed' not in wire
    with closing(sqlite3.connect(ex.db)) as conn:
        assert conn.execute('select status_code,total_tokens from request_logs').fetchone() == (502, 0)
