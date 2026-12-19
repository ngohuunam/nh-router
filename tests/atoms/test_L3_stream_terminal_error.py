"""Terminal wire classification and redaction contract."""
import json

import pytest

from app.atoms.L3_protocol_bridge.stream_terminal_error import (
    classify_terminal_stream_error,
    format_terminal_sse_error,
)


@pytest.mark.parametrize(('error', 'status', 'code'), [
    ({'code': 'request_loop_detected'}, 502, 'server_error'),
    ({'status': 429, 'error': {'code': 'upstream_error', 'status': 502}}, 429, 'rate_limit_exceeded'),
    ({'type': 'authentication_error', 'error': {'type': 'upstream_error'}}, 401, 'authentication_error'),
    ({'code': 'prefix_upstream_error_suffix'}, 0, 'stream_error'),
    ({'code': 'upstream_error', 'message': 'relay failed'}, 502, 'server_error'),
    ({'type': 'server_error', 'message': 'failed'}, 502, 'server_error'),
    ({'status_code': 503, 'message': 'unavailable'}, 503, 'server_error'),
    ({'code': 'timeout', 'message': 'deadline'}, 504, 'server_error'),
    ({'code': 'authentication_error', 'message': 'upstream 502'}, 401, 'authentication_error'),
    ({'type': 'server_error', 'message': 'invalid API key, upstream 502'}, 401, 'authentication_error'),
    ({'code': 'insufficient_quota', 'message': 'upstream 502'}, 429, 'rate_limit_exceeded'),
    ({'code': 'rate_limit_exceeded', 'message': 'upstream 502'}, 429, 'rate_limit_exceeded'),
    ({'code': 'content_policy_violation', 'message': 'upstream 502'}, 400, 'invalid_request_error'),
    ({'code': 'invalid_request_error', 'message': 'upstream 502'}, 400, 'invalid_request_error'),
    ({'status_code': 403, 'code': 'server_error', 'message': '502 relay'}, 401, 'authentication_error'),
    ({'status_code': 400, 'code': 'upstream_error', 'message': '502 relay'}, 400, 'invalid_request_error'),
    ({'status_code': 503, 'code': 'invalid_request_error', 'message': '502 relay'}, 400, 'invalid_request_error'),
    ({'status_code': 502, 'code': 'content_policy_violation', 'message': '502 relay'}, 400, 'invalid_request_error'),
    ({'code': 'upstream_stream_read_error', 'message': 'Upstream response stream was interrupted'}, 502, 'server_error'),
    ({'code': 'upstream_stream_read_error', 'message': 'Connection closed by peer'}, 502, 'server_error'),
    ({'code': 'upstream_stream_read_error', 'message': ''}, 502, 'server_error'),
    ({'code': 'upstream_http2_stream_error', 'message': 'Synthetic transport failure'}, 502, 'server_error'),
    ({'code': 'gateway_concurrency_limit', 'message': 'Synthetic gateway busy'}, 502, 'server_error'),
    ({'code': 'upstream_stream_read_error', 'message': 'invalid API key; upstream 502'}, 401, 'authentication_error'),
    ({'code': 'upstream_stream_read_error', 'message': 'insufficient quota; upstream 502'}, 429, 'rate_limit_exceeded'),
    ({'code': 'upstream_stream_read_error', 'message': 'content policy denied; upstream 502'}, 400, 'invalid_request_error'),
    ({'code': 'upstream_stream_read_error', 'message': 'invalid request; upstream 502'}, 400, 'invalid_request_error'),
    ({'code': 'upstream_stream_read_error', 'status_code': 403}, 401, 'authentication_error'),
    ({'code': 'upstream_stream_read_error', 'status_code': 429}, 429, 'rate_limit_exceeded'),
    ({'code': 'upstream_stream_read_error', 'status_code': 400}, 400, 'invalid_request_error'),
    ({'code': 'unrecognized_vendor_failure', 'message': 'oops'}, 0, 'stream_error'),
    ({'code': 'error', 'message': 'Upstream response stream was interrupted'}, 0, 'stream_error'),
    ({'code': 'prefix_upstream_stream_read_error_suffix', 'message': 'interrupted'}, 0, 'stream_error'),
    ({'code': 'other_error', 'message': 'upstream_stream_read_error'}, 0, 'stream_error'),
])
def test_classification_requires_positive_transient_evidence(error, status, code):
    assert classify_terminal_stream_error(error) == (status, code)


@pytest.mark.parametrize('kind', [
    'upstream_error', 'upstream_stream_read_error', 'upstream_http2_stream_error', 'gateway_concurrency_limit',
])
@pytest.mark.parametrize('proto', ['openai_responses', 'openai', 'anthropic', 'gemini_v1beta'])
def test_native_terminal_has_redacted_cause_and_one_frame(proto, kind):
    raw = format_terminal_sse_error(
        proto, {'code': kind, 'message': 'Upstream response stream was interrupted opaque-secret-value\npeer'},
        known_secrets=('opaque-secret-value',),
    )
    assert raw.endswith(b'\n\n') and raw.count(b'\n\n') == 1
    assert b'opaque-secret-value' not in raw
    data = json.loads(next(line[6:] for line in raw.decode().splitlines() if line.startswith('data: ')))
    err = data if proto == 'openai_responses' else data['error']
    expected = {'anthropic': 'api_error', 'gemini_v1beta': 502}.get(proto, 'server_error')
    assert err.get('code', err.get('type')) == expected
    if proto == 'gemini_v1beta':
        assert err['status'] == 'UNAVAILABLE'
    assert err['message'].startswith('502 ') and '[REDACTED]' in err['message']
    assert err['upstream_code'] == kind
    if proto == 'openai_responses':
        assert data['type'] == 'error' and data['param'] is None


@pytest.mark.parametrize('kind', ['authentication_error', 'insufficient_quota', 'content_policy_violation', 'invalid_request_error'])
def test_nontransient_status_precedes_misleading_5xx_cause(kind):
    raw = format_terminal_sse_error('openai_responses', {'code': kind, 'message': 'provider returned 502 server_error'})
    err = json.loads(raw.decode().split('data: ', 1)[1])
    assert err['code'] != 'server_error'
    assert err['message'].startswith(('401 ', '429 ', '400 '))


def test_transport_and_timeout_without_terminal():
    assert classify_terminal_stream_error(message='socket gone', error_class='transport_error') == (502, 'server_error')
    assert classify_terminal_stream_error(message='deadline', error_class='timeout') == (504, 'server_error')


@pytest.mark.parametrize('proto', ['openai_responses', 'openai', 'anthropic', 'gemini_v1beta'])
@pytest.mark.parametrize('kind', ['upstream_error', 'authentication_error', 'insufficient_quota', 'content_policy_violation'])
def test_native_error_is_accepted_by_unchanged_bridge_parser(proto, kind):
    from protocol_bridge import create_stream_translator

    raw = format_terminal_sse_error(proto, {'code': kind, 'message': 'provider 502'})
    translator = create_stream_translator(proto, 'openai_responses', model_id='offline-model', issuer_id='leg:cred', session_id='s')
    translator.feed_sse_bytes(raw)
    translator.finalize()
    assert translator.terminal_error is not None and not translator.is_complete
    assert 'provider 502' in translator.terminal_error['message']
    data = json.loads(raw.decode().split('data: ', 1)[1])
    error = data if proto == 'openai_responses' else data['error']
    if kind == 'insufficient_quota':
        assert error.get('code', error.get('type')) == {'anthropic': 'rate_limit_error', 'gemini_v1beta': 429}.get(proto, 'rate_limit_exceeded')
    if proto == 'gemini_v1beta':
        assert isinstance(error['code'], int) and error['status']


@pytest.mark.parametrize('proto', ['openai_responses', 'openai', 'anthropic', 'gemini_v1beta'])
def test_nested_pause_uses_native_envelope_and_safe_retry_after(proto):
    code = 'openai_low_cache_paused'
    terminal = {'type': 'response.failed', 'response': {'status': 'failed', 'error': {
        'code': code, 'message': 'private relay text opaque-secret', 'retry_after': 400,
    }}}
    assert classify_terminal_stream_error(terminal) == (429, code)
    raw = format_terminal_sse_error(proto, terminal, headers={'Retry-After': '42'}, known_secrets=('opaque-secret',))
    assert raw.count(b'data: ') == 1 and b'[DONE]' not in raw and b'private' not in raw and b'opaque-secret' not in raw
    data = json.loads(raw.split(b'data: ')[1])
    error = data if proto == 'openai_responses' else data['error']
    assert error['message'].startswith('429 ') and error['upstream_code'] == code and error['retry_after'] == 42
    assert error.get('code', error.get('type')) == {'anthropic': 'rate_limit_error', 'gemini_v1beta': 429}.get(proto, code)
    if proto == 'gemini_v1beta':
        assert error['status'] == 'RESOURCE_EXHAUSTED'


def test_post_commit_pause_uses_matching_key_generation_and_skips_streaks():
    from app.atoms.L2_domain.cache_pause import clear_pause_state, pause_remaining
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
    from app.atoms.L2_domain.stream_health_guard import get_mid_stream_cooldown_until
    from tests.atoms.test_L3_stream_post_byte_outcome import _open_stream, _fail

    code = 'openai_low_cache_paused'
    opened = _open_stream(cred={'id': 'pause-terminal', 'key_generation': 7})
    opened.response.headers['retry-after'] = '27'
    terminal = {'response': {'error': {'code': code, 'message': 'sk-live-secret'}}}
    clear_pause_state()
    try:
        for ts in (100, 101, 102):
            action, result, shape, status = _fail(opened, terminal_error=terminal, ts=ts)
            assert (action, result, status) == ('stop', code, 429) and 'sk-live-secret' not in str(shape)
        assert pause_remaining('prov-xing', 'pause-terminal', 7, now=103) == 26
        assert pause_remaining('prov-xing', 'pause-terminal', 8, now=103) == 0
        assert peek_cred_failures('pause-terminal', 'XING-1') == 0
        assert get_mid_stream_cooldown_until('XING-1', 'pause-terminal', now=103) == 0
        assert _fail(opened, aborted=True, terminal_error=terminal, ts=105)[3] == 499
        assert _fail(opened, err_cls='router_deadline', terminal_error=terminal, ts=106)[3] == 504
        assert pause_remaining('prov-xing', 'pause-terminal', 7, now=107) == 22
    finally:
        clear_pause_state()
