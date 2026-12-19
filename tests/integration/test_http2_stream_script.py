"""INV-20261216-002/006: known relay terminals follow scripts before commit only."""
import asyncio
import json
from dataclasses import replace

import pytest

from app.atoms.L2_domain.continuity_policy import parse_policy
from app.atoms.L2_domain.session_continuity import RequestBudget
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


RELAY_CODES = ['upstream_http2_stream_error', 'gateway_concurrency_limit']


def exchange_for(tmp_path, monkeypatch, *, tap, mode, code, custom=False, full=False, retries=1):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'default': {'stream': {'mode': mode}}}))
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    steps = [{'action': 'retry', 'times': retries}, {'action': 'next_key'}, {'action': 'next_leg'}]
    script = {'5xx': steps}
    if custom:
        script = {'5xx': [{'action': 'stop'}], 'custom_rules': [{
            'id': 'relay-retry', 'enabled': True, 'status_codes': [502],
            'body_pattern': 'Synthetic transport failure', 'steps': steps}]}
    legs = [dict(leg_id=lid, protocol='openai_responses', model_id='gpt-5', base_url='https://93.184.216.34',
                 provider_pcaps={'origin_protocol': 'openai_responses'}, error_script=script,
                 secrets=[f'sk-synthetic-{lid}-{n}' for n in range(2 if lid == 'main' else 1)])
            for lid in ('main', 'backup')]
    terminal_event = 'response.failed' if code == 'gateway_concurrency_limit' else 'error'
    failed = response_frames(marker='FAILED_ONLY', tools=full, terminal_event=terminal_event, error={
        'code': code, 'message': 'Synthetic transport failure'})
    # Direct can recover only while the shield has not released semantic content.
    failed = failed if full or mode == 'buffered' else [*failed[:2], failed[-1]]
    ex = OfflineExchange(tmp_path, scripts=[failed] * (2 * (1 + retries)) + [
        response_frames(marker='SUCCESS_ONLY', success=True, tools=True)], legs=legs)
    if not tap:
        ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'description': 'offline',
                                'parameters': {'type': 'object', 'properties': {}}}]
    return ex


@pytest.mark.parametrize('tap', [False, True])
@pytest.mark.parametrize('mode', ['direct', 'buffered'])
@pytest.mark.parametrize('custom', [False, True])
@pytest.mark.parametrize('code', RELAY_CODES)
def test_relay_retry_same_pair_then_next_key_then_next_leg(
    tmp_path, monkeypatch, observed_stream_translators, tap, mode, custom, code,
):
    ex = exchange_for(tmp_path, monkeypatch, tap=tap, mode=mode, code=code, custom=custom, retries=2)
    result, wire = asyncio.run(ex.run())
    sent = [a for a in result.attempts if a.attempt_kind == 'upstream_call']
    assert result.ok and b'SUCCESS_ONLY' in wire and b'FAILED_ONLY' not in wire
    assert [(a.leg_id, a.cred_id) for a in sent] == [
        ('main', 'main-c0')] * 3 + [('main', 'main-c1')] * 3 + [('backup', 'backup-c0')]
    assert [a.script_action for a in sent[:-1]] == ['retry', 'retry', 'next_key', 'retry', 'retry', 'next_leg']
    assert [a.status_code for a in sent] == [502] * 6 + [200]
    assert [a.error_code for a in sent[:-1]] == [code] * 6
    assert ex.requests[0] == ex.requests[1] == ex.requests[2] and ex.requests[3] == ex.requests[4] == ex.requests[5]
    assert len({request[2] for request in ex.requests}) == 1
    assert observed_stream_translators == [(tap, {} if tap else {'pb_alias_web_search': 'web_search'})] * 7
    assert all(b'FAILED_ONLY' not in blob for _, blob in ex.sidecar.writes)
    ex.assert_closed()


@pytest.mark.parametrize('tap', [False, True])
@pytest.mark.parametrize('code', RELAY_CODES)
def test_relay_direct_after_content_has_one_terminal_and_no_retry(tmp_path, monkeypatch, tap, code):
    ex = exchange_for(tmp_path, monkeypatch, tap=tap, mode='direct', code=code, full=True)
    _, wire = asyncio.run(ex.run())
    assert len(ex.requests) == 1 and b'FAILED_ONLY' in wire and b'SUCCESS_ONLY' not in wire
    assert wire.count(b'event: error') == 1 and b'response.completed' not in wire
    terminal = json.loads(wire.split(b'event: error\ndata: ', 1)[1])
    assert terminal['code'] == 'server_error' and terminal['upstream_code'] == code
    assert not ex.sidecar.writes
    ex.assert_closed()


@pytest.mark.parametrize('reason', ['script_stop', 'dispatch_limit', 'router_deadline'])
@pytest.mark.parametrize('code', RELAY_CODES)
def test_relay_recovery_respects_stop_and_request_limits(tmp_path, monkeypatch, reason, code):
    ex = exchange_for(tmp_path, monkeypatch, tap=True, mode='buffered', code=code)
    if reason == 'script_stop':
        leg = replace(ex.snap.legs_by_id['main'], error_script={'5xx': [{'action': 'stop'}]})
        ex.snap = replace(ex.snap, legs_by_id={**ex.snap.legs_by_id, 'main': leg})
    settings = {'stream': {'mode': 'buffered'}, 'max_dispatches': 1 if reason == 'dispatch_limit' else 24}
    now = 0
    budget = RequestBudget(parse_policy(json.dumps({'default': settings})), 0, lambda: now)
    ex.options = replace(ex.options, continuity=budget)
    if reason == 'router_deadline':
        class DeadlineStream(TrackedStream):
            async def __aiter__(self):
                nonlocal now
                yield self.frames[0]
                now = 600
                yield self.frames[-1]

        ex.scripts = [DeadlineStream(ex.scripts[0])]
    result, wire = asyncio.run(ex.run())
    assert not result.ok and not wire and len(ex.requests) == 1 and not ex.sidecar.writes
    assert result.status_code == (504 if reason == 'router_deadline' else 502)
    ex.assert_closed()
