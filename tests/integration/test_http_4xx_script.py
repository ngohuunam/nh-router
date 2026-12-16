"""HTTP 404/405 obey the stored Error Script through real offline bridge calls."""
import asyncio
import json

import httpx
import pytest

from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import response_frames


@pytest.mark.parametrize('status', [404, 405])
@pytest.mark.parametrize('mode', ['legacy-direct', 'legacy-buffered', 'direct', 'buffered'])
@pytest.mark.parametrize('tap', [False, True])
def test_404_405_retry_then_next_key_then_next_leg(tmp_path, monkeypatch, observed_stream_translators, status, mode, tap):
    legacy = mode.startswith('legacy')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}' if legacy else json.dumps({
        'default': {'stream': {'mode': mode}}}))
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    script = {'4xx': [{'action': 'retry', 'times': 1, 'delay_ms': 0},
                      {'action': 'next_key'}, {'action': 'next_leg'}]}
    legs = [dict(leg_id=lid, protocol='openai_responses', model_id='gpt-5', base_url='https://93.184.216.34',
                 provider_pcaps={'origin_protocol': 'openai_responses'}, error_script=script,
                 secrets=[f'sk-synthetic-{lid}-{n}' for n in range(2 if lid == 'main' else 1)])
            for lid in ('main', 'backup')]
    failures = [httpx.Response(status, json={'error': {'code': 'model_not_found', 'message': 'Unavailable'}})
                for _ in range(4)]
    ex = OfflineExchange(tmp_path, scripts=[*failures, response_frames(marker='OK', success=True)], legs=legs,
                         policies=(policy(max_retries=4),) if mode == 'legacy-buffered' else () if legacy else None)
    if not tap:
        ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'description': 'offline',
                                'parameters': {'type': 'object', 'properties': {}}}]
    result, wire = asyncio.run(ex.run())
    sent = [a for a in result.attempts if a.attempt_kind == 'upstream_call']
    assert result.ok and result.status_code == 200 and b'OK' in wire
    assert [(a.leg_id, a.cred_id) for a in sent] == [
        ('main', 'main-c0'), ('main', 'main-c0'), ('main', 'main-c1'), ('main', 'main-c1'), ('backup', 'backup-c0')]
    assert [a.script_action for a in sent[:4]] == ['retry', 'next_key', 'retry', 'next_leg']
    assert [a.status_code for a in sent] == [status] * 4 + [200]
    assert ex.requests[0] == ex.requests[1] and ex.requests[2] == ex.requests[3]
    assert len({request[2] for request in ex.requests}) == 1
    assert observed_stream_translators == [(tap, {} if tap else {'pb_alias_web_search': 'web_search'})]
    ex.assert_closed()
