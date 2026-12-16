import asyncio

import httpx
import pytest

from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget
from app.atoms.L3_protocol_bridge.stream_buffered_recovery import consume_upstream_stream
from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities
from tests.atoms.test_L3_stream_and_response_bridge import _make_open_stream


def test_buffer_limit_returns_no_content_and_closes():
    raw = b'data: {"id":"1","choices":[{"index":0,"delta":{"content":"hello"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
    os_obj, released, _ = _make_open_stream(chunks=[raw], up_proto='openai', src_proto='openai',
        payload={'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True})
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',), max_bytes=10))
    res = asyncio.run(consume_upstream_stream(os_obj, src_proto='openai', session_id='s',
        sidecar=InMemoryLRUSidecar(), client_caps=resolve_client_capabilities('openai'), bridge_to_json=False, recovery=budget))
    assert not res.ok and not res.chunks and res.usage is None
    assert res.terminal_error['code'] == 'buffer_byte_limit'
    assert budget.upstream_bytes == len(raw) and budget.client_bytes == 0 and released['n'] == 1


@pytest.mark.parametrize('code,expected', [('invalid_api_key',401), ('policy_violation',400), ('insufficient_quota',429)])
def test_forbidden_terminal_survives_later_read_failure(code, expected):
    from tests.sdk.stream_recovery_fixture import response_frames
    class BrokenAfterTerminal(httpx.AsyncByteStream):
        async def __aiter__(self):
            for frame in response_frames(error={'code':code, 'message':code}):
                yield frame
            raise httpx.ReadError('connection interrupted')
    os_obj, released, _ = _make_open_stream(chunks=[], up_proto='openai_responses', src_proto='openai_responses',
        payload={'input':'synthetic', 'stream':True})
    os_obj.response = httpx.Response(200, headers={'content-type':'text/event-stream'}, stream=BrokenAfterTerminal())
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',)))
    sc = InMemoryLRUSidecar()
    res = asyncio.run(consume_upstream_stream(os_obj, src_proto='openai_responses', session_id='s',
        sidecar=sc, client_caps=resolve_client_capabilities('openai_responses'), bridge_to_json=False, recovery=budget))
    from app.atoms.L3_protocol_bridge.stream_terminal_error import classify_terminal_stream_error
    assert not res.ok and not res.chunks and res.usage is None and len(sc) == 0
    assert classify_terminal_stream_error(res.terminal_error)[0] == expected
    assert res.terminal_error['code'] == code and released['n'] == 1


async def test_profile_buffer_read_timeout_is_not_a_local_limit():
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer

    class TimeoutStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b': keepalive\n\n'
            raise TimeoutError('read timeout')

    stream, released, _ = _make_open_stream(chunks=[], up_proto='openai_responses', src_proto='openai_responses',
        payload={'input': 'synthetic', 'stream': True})
    stream.response = httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=TimeoutStream())
    buffer = StreamBuffer()
    result = await consume_upstream_stream(stream, src_proto='openai_responses', session_id='s', sidecar=None,
        client_caps=resolve_client_capabilities('openai_responses'), bridge_to_json=False, recovery=buffer)
    assert result.error_class == 'timeout' and buffer.limit is None
    assert released['n'] == 1 and not result.chunks and buffer.client_bytes == 0


@pytest.mark.parametrize('tap', [False, True])
async def test_default_buffer_completes_tool_stream_beyond_old_eight_mib(tap):
    import json
    from dataclasses import replace
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer

    frames = []

    def emit(kind, **fields):
        body = {'type': kind, 'sequence_number': len(frames), **fields}
        frames.append(('event: ' + kind + '\ndata: ' + json.dumps(body, separators=(',', ':')) + '\n\n').encode())

    item = {'id': 'fc_long', 'type': 'function_call', 'call_id': 'call_long', 'name': 'pb_tool', 'arguments': ''}
    emit('response.created', response={'id': 'r_long', 'model': 'gpt-5', 'status': 'in_progress'})
    emit('response.output_item.added', output_index=0, item=item)
    pieces = ['{"text":"'] + ['x' * 8192] * 512 + ['"}']
    for piece in pieces:
        emit('response.function_call_arguments.delta', item_id=item['id'], output_index=0, delta=piece)
    arguments = ''.join(pieces)
    emit('response.function_call_arguments.done', item_id=item['id'], output_index=0, arguments=arguments)
    emit('response.output_item.done', output_index=0, item={**item, 'arguments': arguments})
    emit('response.completed', response={'id': 'r_long', 'model': 'gpt-5', 'status': 'completed',
        'usage': {'input_tokens': 100, 'output_tokens': 20, 'total_tokens': 120}})
    assert sum(map(len, frames)) > 8 * 1024 * 1024
    stream, released, _ = _make_open_stream(chunks=frames, up_proto='openai_responses', src_proto='openai_responses',
        payload={'model': 'gpt-5', 'input': 'synthetic', 'stream': True})
    if not tap:
        stream.effective_tx = replace(stream.effective_tx, tool_alias_map={'pb_tool': 'tool'})
    buffer = StreamBuffer()
    result = await consume_upstream_stream(stream, src_proto='openai_responses', session_id='s', sidecar=None,
        client_caps=resolve_client_capabilities('openai_responses'), bridge_to_json=False, recovery=buffer)
    assert result.ok and result.terminal_error is None and buffer.limit is None
    assert result.usage.input_tokens == 100 and result.usage.output_tokens == 20
    assert buffer.upstream_bytes + buffer.output_bytes > 8 * 1024 * 1024
    assert buffer.output_bytes == buffer.client_bytes == sum(map(len, result.chunks)) and released['n'] == 1
    events = [json.loads(line[6:]) for chunk in result.chunks for line in chunk.decode().splitlines()
        if line.startswith('data: {')]
    done = next(event['item'] for event in events if event.get('type') == 'response.output_item.done')
    assert json.loads(done['arguments']) == {'text': 'x' * (8192 * 512)}
    assert done['name'] == ('pb_tool' if tap else 'tool')
