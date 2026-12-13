"""Opt-in and replay policy at the authenticated HTTP boundary."""
from types import SimpleNamespace

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse

from app.atoms.L4b_http.http_flight_policy import flight_identity, replay_body

CAP = (b'x-nh-singleflight', b'1')
KEY = (b'idempotency-key', b'private-key')
CLIENT = dict(id='client-1', token_hash='opaque', enabled=True, is_internal=False)


def identity(headers=(CAP, KEY), body=b'{}', version=7, catalog=3, client=None, **scope):
    request = Request(dict(type='http', method='POST', path='/v1/messages', query_string=b'', headers=list(headers)) | scope)
    return flight_identity(request, SimpleNamespace(**(CLIENT | (client or {}))),
                           SimpleNamespace(version=version, catalog_rev=catalog), bytearray(body))


def test_requires_opt_in_key_and_enabled_client():
    assert identity(()) is identity((CAP,)) is identity((KEY,)) is None
    assert identity(((CAP[0], b'true'), KEY)) is identity((CAP, CAP, KEY)) is None
    assert identity(client={'enabled': False}) is None
    first = identity()
    assert first == identity((CAP, (b'x-nh-idempotency-key', KEY[1])))
    assert len(first) == 2 and all(isinstance(item, bytes) and len(item) == 32 for item in first)
    assert 'private-key' not in repr(first)


@pytest.mark.parametrize('keys', [(KEY, KEY), (KEY, (b'x-nh-idempotency-key', b'x'))]
                         + [((KEY[0], val),) for val in [b'', b' ', b'a,b', b'a\nb', b'x' * 129]])
def test_ambiguous_or_invalid_key_fails_closed(keys):
    with pytest.raises(ValueError) as caught:
        identity((CAP, *keys))
    assert 'private-key' not in str(caught.value)


def test_separate_principal_and_key_digest():
    key, _ = identity()
    assert key != identity((CAP, (KEY[0], b'other')))[0]
    for change in [{'id': 'client-2'}, {'token_hash': 'rotated'}, {'is_internal': True}]:
        assert key != identity(client=change)[0]


def test_fingerprint_keeps_semantic_headers_repetitions_full_payload_and_url():
    key, digest = identity()
    assert identity((CAP, KEY, (b'x-trace-id', b'xyz'), (b'x-request-id', b'123'))) == (key, digest)
    for kwargs in [dict(path='/v1/responses'), dict(raw_path=b'/%761/messages'), dict(query_string=b'a=1'),
                   dict(body=b'{ }'), dict(catalog=4), dict(version=8), dict(scheme='https')]:
        other_key, other_digest = identity(**kwargs)
        assert other_key == key and other_digest != digest
    a, b = (b'anthropic-beta', b'a'), (b'anthropic-beta', b'b')
    assert identity((CAP, KEY, a, b)) != identity((CAP, KEY, b, a))
    for name in [b'x-session-id', b'x-turn-id', b'user-agent', b'x-org', b'accept', b'x-unknown']:
        assert identity((CAP, KEY, (name, b'abc')))[1] != digest


CHAT = {'object': 'chat.completion', 'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': 'ok'}}]}
MESSAGE = {'type': 'message', 'role': 'assistant', 'content': [{'type': 'text', 'text': 'yes'}], 'stop_reason': 'end_turn'}
ITEM = {'type': 'message', 'role': 'assistant', 'status': 'completed', 'content': [{'type': 'output_text', 'text': 'ok'}]}
RESPONSES = {'object': 'response', 'status': 'completed', 'output': [ITEM], 'error': None}
CANDIDATE = {'finishReason': 'STOP', 'content': {'role': 'model', 'parts': [{'text': 'ok'}]}}
GEMINI = {'candidates': [CANDIDATE]}


@pytest.mark.parametrize('data', [CHAT, MESSAGE, RESPONSES, GEMINI])
def test_complete_text_only(data):
    result = JSONResponse(data)
    assert replay_body(result) is result.body


@pytest.mark.parametrize('data', [
    None, [], {}, {'data': [CHAT]}, {'choices': [None]}, CHAT | {'error': {'message': 'error'}},
    CHAT | {'choices': CHAT['choices'] * 2}, CHAT | {'choices': [CHAT['choices'][0] | {'finish_reason': 'length'}]},
    CHAT | {'choices': [{'finish_reason': 'stop', 'message': CHAT['choices'][0]['message'] | {'tool_calls': [{}]}}]},
    CHAT | {'choices': [{'finish_reason': 'stop', 'message': CHAT['choices'][0]['message'] | {'function_call': {}}}]},
    MESSAGE | {'content': [{'type': 'tool_use'}]}, MESSAGE | {'stop_reason': 'max_tokens'},
    RESPONSES | {'output': [ITEM, {'type': 'function_call'}]}, RESPONSES | {'status': 'incomplete'},
    RESPONSES | {'output': [ITEM | {'type': 'web_search_call'}]}, RESPONSES | {'output': [ITEM | {'status': 'incomplete'}]},
    GEMINI | {'candidates': [CANDIDATE | {'content': {'role': 'model', 'parts': [{'text': 'ok', 'functionCall': {}}]}}]},
    GEMINI | {'candidates': [CANDIDATE | {'finishReason': 'MAX_TOKENS'}]}, CHAT | GEMINI,
    CHAT | {'tool_calls': [{'id': 'call-x'}]}, RESPONSES | {'incomplete_details': {'reason': 'max_output_tokens'}},
    GEMINI | {'candidates': [CANDIDATE | {'functionCall': {}}]}, MESSAGE | {'error': {}},
])
def test_uncertain_error_tool_and_nonfinal_results_never_replayed(data):
    assert replay_body(JSONResponse(data)) is None


def test_byte_bound_and_content_types():
    assert replay_body(JSONResponse(CHAT, status_code=500)) is None
    assert replay_body(StreamingResponse(iter(()))) is None
    assert replay_body(Response(b'bad', media_type='application/json')) is None
    assert replay_body(Response(JSONResponse(CHAT).body, media_type='text/event-stream')) is None
    assert replay_body(JSONResponse(CHAT | {'model': 'x' * 65536})) is None
