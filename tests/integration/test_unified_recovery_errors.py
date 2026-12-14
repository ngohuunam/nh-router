"""P06 exercises the internal stream error path without migrating any client profiles."""
import asyncio
from dataclasses import replace

import httpx
import pytest

from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
from app.atoms.L3_protocol_bridge.upstream_exec_types import get_active_stream_count
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import response_frames


INACTIVE = {'code': 'USER_INACTIVE', 'message': 'User account is not active'}


def exchange_for(tmp_path, scripts, *, buffered=True, keys=1, preset='standard', unified=True):
    legs = [dict(leg_id=lid, protocol='openai_responses', model_id='gpt-5', base_url='https://93.184.216.34',
                 provider_pcaps={'origin_protocol': 'openai_responses'}, preset=preset,
                 secrets=[f'sk-synthetic-{lid}-{n}' for n in range(keys)]) for lid in ('main', 'blocked', 'backup')]
    ex = OfflineExchange(tmp_path, scripts=scripts, legs=legs, policies=(policy(max_retries=2),) if buffered else ())
    ex.options = replace(ex.options, unified_stream_errors=unified)
    blocked = replace(ex.snap.legs_by_id['blocked'], max_output=100, allow_output_up_to=100)
    ex.snap = replace(ex.snap, legs_by_id={**ex.snap.legs_by_id, 'blocked': blocked})
    return ex


@pytest.mark.parametrize('tap', [True, False])
@pytest.mark.parametrize('source', ['live', 'buffered', 'terminal'])
def test_user_inactive_routes_through_output_gate(tmp_path, observed_stream_translators, tap, source):
    first = response_frames(error=INACTIVE) if source == 'terminal' else httpx.Response(401, json=INACTIVE)
    ex = exchange_for(tmp_path, [first, response_frames(marker='OK', success=True)], buffered=source != 'live')
    if not tap:
        ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'description': 'offline',
                                'parameters': {'type': 'object', 'properties': {}}}]
    response, wire = asyncio.run(ex.run())
    assert response.ok and len(ex.requests) == 2 and b'FAILED_ONLY' not in wire
    assert [(a.leg_id, a.attempt_kind) for a in response.attempts] == [
        ('main', 'upstream_call'), ('blocked', 'gate_blocked'), ('backup', 'upstream_call')]
    assert response.attempts[0].script_action == 'next_leg'
    assert observed_stream_translators == [(tap, {} if tap else {'pb_alias_web_search': 'web_search'})] * (1 + (source == 'terminal'))
    ex.assert_closed()


@pytest.mark.parametrize('case', ['standard', 'legacy', 'issuer', 'fail_fast', 'ambiguous', 'unknown_terminal'])
def test_unified_key_and_stop_boundaries(tmp_path, case):
    error = {'message': 'USER_INACTIVE'} if case == 'ambiguous' else INACTIVE
    first = response_frames(error={'message': 'unknown'}) if case == 'unknown_terminal' else httpx.Response(401, json={'error': error})
    ex = exchange_for(tmp_path, [first, response_frames(marker='OK', success=True)], keys=2,
                      preset='fail_fast' if case == 'fail_fast' else 'standard', unified=case != 'legacy')
    if case == 'issuer':
        ex.payload['input'].insert(0, {'type': 'reasoning', 'id': 'rs_prev', 'encrypted_content': 'ENC_SYNTHETIC', 'summary': []})
    response, wire = asyncio.run(ex.run())
    assert response.ok is (case == 'standard')
    assert response.attempts[0].script_action == ('next_key' if case in ('standard', 'issuer') else 'stop')
    if response.ok:
        assert [a.cred_id for a in response.attempts] == ['main-c0', 'main-c1']
        assert ex.requests[0][2] == ex.requests[1][2]
        ex.assert_closed()
    else:
        assert len(ex.requests) == 1 and not wire and not ex.sidecar.writes
        assert get_active_stream_count() == 0
    if case in ('ambiguous', 'unknown_terminal'):
        assert peek_cred_failures('main-c0', 'main') == 0


@pytest.mark.parametrize('code,action', [('insufficient_quota', 'next_leg'), ('rate_limit_exceeded', 'next_key')])
def test_terminal_subscription_quota_is_not_key_rate_limit(tmp_path, code, action):
    ex = exchange_for(tmp_path, [response_frames(error={'code': code, 'message': 'denied'}),
                                 response_frames(marker='OK', success=True)], keys=2)
    pid = ex.snap.legs_by_id['main'].provider_id
    provider = replace(ex.snap.providers_by_id[pid], billing_mode='subscription')
    ex.snap = replace(ex.snap, providers_by_id={**ex.snap.providers_by_id, pid: provider})
    response, wire = asyncio.run(ex.run())
    assert response.ok and b'FAILED_ONLY' not in wire and len(ex.requests) == 2
    assert response.attempts[0].script_action == action
    assert response.attempts[-1].leg_id == ('backup' if action == 'next_leg' else 'main')
    if action == 'next_leg':
        assert peek_cred_failures('main-c0', 'main') == 0
    ex.assert_closed()
