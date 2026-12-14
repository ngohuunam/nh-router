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
