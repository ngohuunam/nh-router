"""Exact HTTP/SSE pause evidence and bounded Error Script decisions."""
import json
from dataclasses import replace
from email.utils import formatdate

import pytest

from app.atoms.L2_domain.error_script_engine import (
    PRESET_SCRIPTS, ErrorScriptCursor, classify_upstream_failure, guard_stream_failure, step_error_script,
)
from app.atoms.L2_domain.error_script_evidence import classify_evidence


CODE = 'openai_low_cache_paused'
CAUSE = {'code': CODE, 'type': 'rate_limit_error', 'message': 'Low cache hit rate'}
BODY = json.dumps({'error': CAUSE})
CURSOR = ErrorScriptCursor('pause-test', 'primary', 2, ('primary',))
NOW = 1_700_000_000.0
PERMISSION = {'error': {'code': CODE, 'message': 'synthetic', 'type': 'permission_error'}}
WRAPPED = {'error': {'message': json.dumps(PERMISSION), 'code': 'upstream_error'}}


def _classify():
    return classify_upstream_failure(status_code=429, body_text=BODY, billing_mode='subscription')


class Terminal(RuntimeError):
    sse_terminal = True

    def __init__(self, error):
        super().__init__('denied')
        self.terminal_error = error


@pytest.mark.parametrize('envelope', [CAUSE, {'error': CAUSE}, {'type': 'response.failed', 'response': {'status': 'failed', 'error': CAUSE}}])
def test_exact_structured_http_and_sse(envelope):
    for obj in (envelope, json.dumps(envelope), json.dumps(envelope).encode()):
        for status in (0, 429):
            ev = classify_evidence(obj, http_status=status)
            assert (ev.status, ev.wire_code, ev.loop, ev.relay) == (429, CODE, False, False)
    exc = Terminal(envelope)
    for status in (429, 502):
        cls = classify_upstream_failure(status_code=status, body_text='denied', exc=exc, sse_terminal=True)
        assert (cls.failure_kind, cls.error_class, cls.status_code) == (CODE, '429', 429)
        assert not guard_stream_failure(cls, status=status, body='denied', exc=exc).force_stop
    cls = classify_upstream_failure(status_code=429, body_text=json.dumps(envelope), billing_mode='subscription')
    assert (cls.failure_kind, cls.error_class, cls.status_code) == (CODE, '429', 429)
    assert not cls.is_client_4xx and not cls.force_stop and not cls.force_next_leg and cls.quota_exhausted_until is None


@pytest.mark.parametrize('status,envelope', [
    (429, PERMISSION), (502, PERMISSION), (502, {**PERMISSION, 'status_code': 429}),
    (502, WRAPPED), (502, {'error': {'code': 'server_error', 'upstream_code': CODE}}),
    (429, {'error': {'code': 429, 'status': 'RESOURCE_EXHAUSTED', 'upstream_code': CODE}}),
    (429, {'error': {'type': 'rate_limit_error', 'upstream_code': CODE}}),
    (502, {'error': {'code': 'upstream_error', 'upstream_code': CODE}}),
])
def test_permission_pause_and_gateway_envelopes(status, envelope):
    ev = classify_evidence(envelope, http_status=status)
    assert ev.wire_code == CODE and ev.status == 429
    http = classify_upstream_failure(status_code=status, body_text=json.dumps(envelope))
    assert (http.failure_kind, http.status_code) == (CODE, 429)
    terminal = {'type': 'response.failed', 'response': {'status': 'failed', **envelope}}
    assert classify_evidence(terminal).wire_code == CODE
    sse = classify_upstream_failure(status_code=502, exc=Terminal(terminal), sse_terminal=True, body_text='denied')
    assert (sse.failure_kind, sse.status_code) == (CODE, 429)
    assert step_error_script(CURSOR, sse, PRESET_SCRIPTS['persistent'], ['backup']).directive == 'next_leg'


@pytest.mark.parametrize('status', [429, 502])
def test_http_nested_error_message_without_wrapper_code(status):
    body = json.dumps({'error': {'message': json.dumps(PERMISSION)}})
    cls = classify_upstream_failure(status_code=status, body_text=body)
    assert (cls.failure_kind, cls.status_code) == (CODE, 429)
    assert classify_evidence(body).wire_code != CODE


def test_relay_wrapping_must_be_exact_and_bounded():
    for envelope in (
        {'error': {'message': 'quoted ' + json.dumps(PERMISSION), 'code': 'upstream_error'}},
        {'error': {'message': json.dumps(WRAPPED), 'code': 'upstream_error'}},
        {'error': {'message': json.dumps(PERMISSION), 'code': 'invalid_request_error'}},
        {'error': {'upstream_code': CODE, 'code': 'insufficient_quota'}},
        {'error': {'upstream_code': CODE, 'code': 'authentication_error'}},
        {'error': {'code': 'upstream_error', 'status_code': 403, 'message': json.dumps(PERMISSION)}},
    ):
        assert classify_evidence(envelope, http_status=502).wire_code != CODE
    for status in (400, 401, 402, 403):
        assert classify_evidence(WRAPPED, http_status=status).wire_code != CODE


@pytest.mark.parametrize('body', [
    CODE, BODY[:-1], json.dumps({'type': CODE}), json.dumps({'message': BODY}),
    json.dumps({'code': CODE.upper()}), json.dumps({'code': CODE + '_extra'}),
    json.dumps({'data': CAUSE}), json.dumps({'error': {'message': CODE}}),
    json.dumps({'error': CAUSE, 'status_code': 401}), json.dumps({'code': 'USER_INACTIVE', 'error': CAUSE}),
    json.dumps({**CAUSE, 'type': 'authentication_error'}), json.dumps({**CAUSE, 'type': 'insufficient_quota'}),
    json.dumps({**CAUSE, 'type': 'content_policy_violation'}), json.dumps({**CAUSE, 'status': 'completed'}),
    '{"code":"invalid_request_error","code":"openai_low_cache_paused"}',
])
def test_text_malformed_or_conflict_does_not_pause(body):
    assert classify_evidence(body).wire_code != CODE
    assert classify_evidence(body, http_status=429).wire_code != CODE
    assert classify_upstream_failure(status_code=429, body_text=body).failure_kind != CODE


def test_preserve_quota_turn_limit_auth_and_ordinary_429():
    for status in (400, 401, 402, 403, 503):
        assert classify_evidence(BODY, http_status=status).wire_code != CODE
        assert classify_upstream_failure(status_code=status, body_text=BODY).failure_kind != CODE
    quota = json.dumps({'error': {'code': 'insufficient_quota', 'message': CODE}})
    assert classify_upstream_failure(status_code=429, body_text=quota, billing_mode='subscription').failure_kind == 'provider_quota_exhausted'
    assert classify_upstream_failure(status_code=429, body_text=BODY, turn_limit_patterns=['Low cache']).error_class == 'turn_limit'
    generic = classify_upstream_failure(status_code=429, body_text=json.dumps({'message': CODE}))
    assert step_error_script(CURSOR, generic, PRESET_SCRIPTS['persistent'], now=NOW).directive == 'retry'
    assert step_error_script(CURSOR, classify_upstream_failure(status_code=503), None).directive == 'retry'


@pytest.mark.parametrize('unified', [False, True])
def test_persistent_skips_retry_and_rotation_but_keeps_limits(unified):
    cls = _classify()
    script = PRESET_SCRIPTS['persistent']
    skipped = [{'id': 'primary'}, {'id': 'disabled', 'status': 'disabled'}, {'id': 'waiting', 'status': 'cooldown', 'cooldown_until': NOW + 1}]
    dec = step_error_script(CURSOR, cls, script, skipped, now=NOW, unified=unified, response_headers={'Retry-After': '37'})
    assert dec.directive == dec.script_action == 'next_leg' and not dec.retry_delay_ms
    assert not dec.mutations and dec.provider_quota_until is None
    keys = [*skipped, {'id': 'backup', 'key_generation': 7}]
    dec = step_error_script(CURSOR, cls, script, keys, now=NOW, unified=unified)
    assert dec.directive == 'next_leg' and dec.next_cred_id is None and not dec.mutations
    assert step_error_script(replace(CURSOR, leg_attempts=5), cls, script, keys, now=NOW).directive == 'next_leg'
    assert step_error_script(replace(CURSOR, total_attempts=23), cls, script, keys, now=NOW).directive == 'stop'


def test_pause_custom_rules_stop_threshold_and_generation():
    cls = _classify()
    script = {'custom_rules': [{'id': 'hard', 'status_codes': [429], 'steps': [
        {'action': 'retry', 'times': 2}, {'action': 'mark_key_dead'}, {'action': 'next_key'}, {'action': 'stop'},
    ]}]}
    dec = step_error_script(CURSOR, cls, script, ['backup'], now=NOW)
    assert dec.directive == 'stop' and dec.matched_rule_id == 'hard'
    assert not dec.mutations
    assert step_error_script(CURSOR, cls, PRESET_SCRIPTS['fail_fast'], ['backup']).directive == 'stop'
    assert step_error_script(CURSOR, replace(cls, force_stop=True), None, ['backup']).directive == 'stop'
    dec = step_error_script(CURSOR, cls, None, current_key_generation=3, now=NOW)
    assert not dec.mutations
    for script in ({'auto_lock_keys': False}, {'429': [{'action': 'cooldown_key', 'after_failures': 2}, {'action': 'next_leg'}]}):
        assert not step_error_script(CURSOR, cls, script, now=NOW).mutations


@pytest.mark.parametrize('raw,expected', [('7', 7), ('99999999', 3600), (formatdate(NOW + 52, usegmt=True), 52)])
def test_retry_after_delta_and_date(raw, expected):
    from app.atoms.L2_domain.cache_pause import pause_seconds
    assert pause_seconds({'rEtRy-AfTer': raw}, now=NOW) == expected


def test_retry_after_without_pause_fallback(monkeypatch):
    from app.atoms.L2_domain.cache_pause import retry_after_seconds
    monkeypatch.setenv('NH_LOW_CACHE_PAUSE_S', '90')
    assert retry_after_seconds(None) is None
    assert retry_after_seconds({'Retry-After': 'malformed'}) is None
    assert retry_after_seconds({'Retry-After': '23'}) == 23
    assert retry_after_seconds({'retry-after': formatdate(NOW + 9, usegmt=True)}, now=NOW + 0.5) == 9


def test_invalid_retry_after_and_config(monkeypatch):
    from app.atoms.L2_domain.cache_pause import pause_seconds
    monkeypatch.delenv('NH_LOW_CACHE_PAUSE_S', raising=False)
    assert pause_seconds(None) == 60
    monkeypatch.setenv('NH_LOW_CACHE_PAUSE_S', '81')
    for raw in ('', 'NaN', 'inf', '-1', '1e3', '2.4', '0', '7, 8', formatdate(NOW - 1, usegmt=True), 'bad date',
                'Xxx, 14 Nov 2023 22:14:12 GMT', 'Tue, 14 Nov 2023 22:14:12 GMT garbage'):
        assert pause_seconds({'Retry-After': raw}, now=NOW) == 81
    assert pause_seconds({'Retry-After': '2', 'retry-after': '3'}) == 81
    assert pause_seconds({'Retry-After': '9' * 5000}) == 3600
    for raw in ('', 'NaN', 'inf', '-1', '0', 'n/a'):
        monkeypatch.setenv('NH_LOW_CACHE_PAUSE_S', raw)
        assert pause_seconds({}) == 60
    monkeypatch.setenv('NH_LOW_CACHE_PAUSE_S', '100000')
    assert pause_seconds({}) == 3600


def test_pause_is_scoped_and_single_probe_survives_concurrent_refresh():
    from concurrent.futures import ThreadPoolExecutor
    from app.atoms.L2_domain.cache_pause import acquire_probe, clear_pause_state, pause_remaining, probe_success, record_pause

    key = ('provider-test', 'credential-test', 3)
    clear_pause_state()
    try:
        assert all(acquire_probe(*key, now=NOW) for _ in range(3))
        assert record_pause(*key, {'Retry-After': '20'}, now=NOW) == 20
        assert record_pause(*key, {'Retry-After': '2'}, now=NOW + 1) == 19
        assert pause_remaining(*key, now=NOW + 19.5) == 1
        assert not acquire_probe(*key, now=NOW + 19.5)
        for other in [('provider-test', 'credential-test', 4), ('provider-test', 'other', 3), ('other', 'credential-test', 3)]:
            assert pause_remaining(*other, now=NOW) == 0 and acquire_probe(*other, now=NOW)
        assert pause_remaining(*key, now=NOW + 20) == 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            probes = list(pool.map(lambda _: acquire_probe(*key, now=NOW + 20), range(20)))
        assert sum(probes) == 1
        assert pause_remaining(*key, now=NOW + 20) == 60
        assert record_pause(*key, {'Retry-After': '7'}, now=NOW + 22) == 7
        probe_success(*key)
        assert pause_remaining(*key, now=NOW + 23) == 6
        assert acquire_probe(*key, now=NOW + 29)
        assert not acquire_probe(*key, now=NOW + 30)
        assert acquire_probe(*key, now=NOW + 89)
        probe_success(*key)
        assert all(acquire_probe(*key, now=NOW + 90) for _ in range(2))
    finally:
        clear_pause_state()
