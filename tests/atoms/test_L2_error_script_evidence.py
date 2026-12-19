import json

import pytest


@pytest.mark.parametrize('code', ['insufficient_quota', 'insufficient_balance', 'insufficient_funds', 'payment_required'])
def test_confirmed_subscription_quota_requires_exact_consistent_code(code):
    from app.atoms.L2_domain.error_script_evidence import confirmed_subscription_quota

    cause = {'code': code, 'type': 'permission_error', 'message': 'Monthly subscription quota exhausted'}
    for obj in (cause, {'error': cause}, {'response': {'status': 'failed', 'error': cause}}):
        for body in (obj, json.dumps(obj), json.dumps(obj).encode()):
            assert confirmed_subscription_quota(body)


@pytest.mark.parametrize('body', [
    {'message': 'insufficient_quota'}, {'error': {'message': '{"code":"insufficient_quota"}'}},
    {'error': {'code': 'insufficient_quota_extra'}}, {'error': {'type': 'insufficient_quota'}},
    {'code': 'invalid_api_key', 'error': {'code': 'insufficient_quota'}},
    {'error': {'code': 'insufficient_quota', 'type': 'authentication_error'}},
    {'error': {'code': 'insufficient_quota', 'status_code': 401}},
    {'error': {'code': 'insufficient_quota', 'http_status': 400}},
    {'error': {'code': 'insufficient_quota', 'status': '401'}},
    {'error': {'code': 'insufficient_quota', 'upstream_code': 'content_policy_violation'}},
    {'response': {'error': {'code': 'content_policy_violation'}}, 'code': 'insufficient_quota'},
    '{"error":{"code":"invalid_api_key","code":"insufficient_quota"}}',
    'insufficient_quota',
])
def test_quoted_or_conflicting_subscription_quota_is_not_confirmed(body):
    from app.atoms.L2_domain.error_script_evidence import confirmed_subscription_quota

    assert not confirmed_subscription_quota(body)


@pytest.mark.parametrize('envelope', [
    {'code': 'API_KEY_AUTH_OVERLOADED', 'message': 'API key authentication overloaded'},
    {'error': {'code': 'API_KEY_AUTH_OVERLOADED', 'type': 'server_error', 'status_code': 503}},
    {'response': {'status': 'failed', 'error': {'code': 'API_KEY_AUTH_OVERLOADED'}}},
])
def test_auth_overload_requires_http_503(envelope):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    for body in (envelope, json.dumps(envelope), json.dumps(envelope).encode()):
        result = classify_evidence(body, http_status=503)
        assert (result.status, result.wire_code, result.loop, result.relay) == (503, 'server_error', False, False)
        for status in (0, 400, 401, 403, 502):
            assert classify_evidence(body, http_status=status).status == 401


@pytest.mark.parametrize('conflict', [
    {'type': 'authentication_error'}, {'status_code': 403}, {'http_status': '429'},
    {'error': {'code': 'invalid_api_key'}}, {'response': {'error': {'type': 'content_policy_violation'}}},
    {'error': {'code': 'insufficient_quota'}}, {'upstream_code': 'USER_INACTIVE'},
])
def test_auth_overload_never_overrides_structured_denial(conflict):
    from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure

    body = json.dumps({'code': 'API_KEY_AUTH_OVERLOADED', **conflict})
    assert classify_upstream_failure(status_code=503, body_text=body).force_stop


def test_auth_overload_needs_exact_code():
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    for body in ({'message': 'API_KEY_AUTH_OVERLOADED'}, {'type': 'API_KEY_AUTH_OVERLOADED'},
                 {'code': 'API_KEY_AUTH_OVERLOADED_EXTRA'}, {'code': 'api_key_auth_overloaded'},
                 '{"code":"invalid_api_key","code":"API_KEY_AUTH_OVERLOADED"}'):
        assert classify_evidence(body, http_status=503).status != 503


def test_confirmed_inactive_requires_unambiguous_structured_code():
    from app.atoms.L2_domain.error_script_evidence import confirmed_inactive

    cause = {'code': 'USER_INACTIVE', 'message': 'User account is not active'}
    for obj in (cause, {'error': cause}, {'response': {'status': 'failed', 'error': cause}}):
        assert confirmed_inactive(obj) and confirmed_inactive(json.dumps(obj))
    for obj in ('USER_INACTIVE', {'message': json.dumps(cause)}, {'type': 'USER_INACTIVE'},
                {'code': 'user_inactive'}, {'error': {'code': 'USER_INACTIVE_extra'}},
                {'code': 'invalid_request_error', 'error': cause}, {**cause, 'status_code': 429},
                {**cause, 'type': 'content_policy_violation'}, {**cause, 'message': 'insufficient quota'}):
        assert not confirmed_inactive(obj)
    assert not confirmed_inactive('{"code":"invalid_request_error","code":"USER_INACTIVE"}')


@pytest.mark.parametrize('body', [
    'request_loop_detected', '{"code":"request_loop_detected"}',
    '{"error":{"message":"request_loop_detected"}}', '{"error":{"type":"request_loop_detected"}}',
    '{"error":{"code":"prefix_request_loop_detected"}}', '{"error":{"code":"REQUEST_LOOP_DETECTED"}}',
    '{"error":{"code":"request_loop_detected"}', '{"error":"upstream_error"}',
    '{"error":{"message":"upstream_error"}}', '{"error":{"message":"Upstream request failed"}}',
    '{"error":{"type":"upstream_error","code":"invalid_request_error"}}',
    '{"error":{"code":"request_loop_detected","type":"authentication_error"}}',
    '{"error":{"code":"request_loop_detected","message":"invalid parameter"}}',
    '{"error":{"code":"upstream_error","message":"insufficient funds"}}',
    '{"error":{"code":"upstream_error","message":"content policy violation"}}',
    '{"status":429,"error":{"code":"request_loop_detected","status":502}}',
])
def test_http_400_needs_positive_unambiguous_evidence(body):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence
    result = classify_evidence(body, http_status=400)
    assert not result.loop and not result.relay


@pytest.mark.parametrize('wrapper', ['upstream_error', 'invalid_request_error', 'error'])
def test_explicit_loop_is_guarded_before_rc11(wrapper):
    from app.atoms.L2_domain.error_script_evidence import allow_rc11, classify_evidence
    value = {'error': {'code': 'request_loop_detected', 'type': wrapper, 'message': 'Request loop detected'}}
    for body in (value, json.dumps(value), json.dumps(value).encode()):
        assert classify_evidence(body, http_status=400).loop
        assert not allow_rc11(400, body)
        for status in [401, 402, 403, 429, 422, 503]:
            assert not classify_evidence(body, http_status=status).loop
    assert allow_rc11(400, {'error': {'type': 'invalid_request_error', 'message': 'signature mismatch'}})


@pytest.mark.parametrize('field', ['type', 'code'])
def test_structured_relay_evidence(field):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence
    result = classify_evidence({'error': {field: 'upstream_error', 'message': 'Upstream request failed'}}, http_status=400)
    assert result.relay and result.status == 502 and not result.loop


def test_loop_message_can_include_hostname():
    from app.atoms.L2_domain.error_script_evidence import classify_evidence
    body = {'error': {'code': 'request_loop_detected', 'message': 'loop to https://auth.example.invalid'}}
    assert classify_evidence(body, http_status=400).loop


@pytest.mark.parametrize('envelope', ['root', 'error', 'response'])
def test_http2_stream_error_is_exact_relay_evidence(envelope):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    cause = {'code': 'upstream_http2_stream_error', 'message': 'Synthetic transport failure'}
    obj = cause if envelope == 'root' else {'error': cause} if envelope == 'error' else {
        'type': 'response.failed', 'response': {'status': 'failed', 'error': cause}}
    for body in (obj, json.dumps(obj), json.dumps(obj).encode()):
        result = classify_evidence(body)
        assert (result.status, result.wire_code, result.relay, result.loop) == (502, 'server_error', True, False)
    if envelope == 'error':
        for status in (400, 502):
            assert classify_evidence(obj, http_status=status).relay


@pytest.mark.parametrize('cause,status', [
    ({'status_code': 403}, 401), ({'status_code': 429}, 429), ({'status_code': 400}, 400),
    ({'type': 'authentication_error'}, 401), ({'type': 'insufficient_quota'}, 429),
    ({'type': 'content_policy_violation'}, 400), ({'type': 'invalid_request_error'}, 400),
])
def test_http2_relay_does_not_override_denial(cause, status):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    result = classify_evidence({'error': {'code': 'upstream_http2_stream_error', **cause}})
    assert result.status == status and not result.relay


@pytest.mark.parametrize('body', [
    {'type': 'upstream_http2_stream_error'}, {'code': 'prefix_upstream_http2_stream_error_suffix'},
    {'code': 'UPSTREAM_HTTP2_STREAM_ERROR'}, {'message': 'upstream_http2_stream_error'},
    {'error': {'message': '{"code":"upstream_http2_stream_error"}'}},
    '{"code":"invalid_api_key","code":"upstream_http2_stream_error"}',
])
def test_http2_relay_rejects_quoted_or_ambiguous_code(body):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    result = classify_evidence(body)
    assert result.status in (0, 401) and not result.relay


@pytest.mark.parametrize('envelope', ['root', 'error', 'response'])
def test_gateway_concurrency_is_exact_relay_evidence(envelope):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    cause = {'code': 'gateway_concurrency_limit', 'message': 'Synthetic gateway busy; not target raw'}
    obj = cause if envelope == 'root' else {'error': cause} if envelope == 'error' else {
        'type': 'response.failed', 'response': {'status': 'failed', 'error': cause}}
    for body in (obj, json.dumps(obj), json.dumps(obj).encode()):
        result = classify_evidence(body)
        assert (result.status, result.wire_code, result.relay, result.loop) == (502, 'server_error', True, False)
    if envelope == 'error':
        for status in (400, 502):
            assert classify_evidence(obj, http_status=status).relay


@pytest.mark.parametrize('conflict,status', [
    ({'status_code': 403}, 401), ({'http_status': '429'}, 429), ({'status': 400}, 400),
    ({'type': 'authentication_error'}, 401), ({'type': 'insufficient_quota'}, 429),
    ({'type': 'content_policy_violation'}, 400), ({'type': 'invalid_request_error'}, 400),
    ({'code': 'invalid_api_key'}, 401),
])
def test_gateway_concurrency_never_overrides_denial(conflict, status):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    result = classify_evidence({'error': {'code': 'gateway_concurrency_limit'}, **conflict})
    assert result.status == status and not result.relay


@pytest.mark.parametrize('body', [
    {'type': 'gateway_concurrency_limit'}, {'code': 'prefix_gateway_concurrency_limit_suffix'},
    {'code': 'GATEWAY_CONCURRENCY_LIMIT'}, {'message': 'gateway_concurrency_limit'},
    {'error': {'message': '{"code":"gateway_concurrency_limit"}'}},
    '{"code":"invalid_api_key","code":"gateway_concurrency_limit"}',
    {'error': {'code': 'unknown_gateway_code', 'message': 'Synthetic gateway busy'}},
])
def test_gateway_concurrency_rejects_untrusted_or_unknown_code(body):
    from app.atoms.L2_domain.error_script_evidence import classify_evidence

    result = classify_evidence(body)
    assert result.status in (0, 401) and not result.relay
