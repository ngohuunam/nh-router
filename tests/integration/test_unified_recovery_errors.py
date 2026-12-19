"""P06 exercises the internal stream error path without migrating any client profiles."""
import asyncio
import json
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


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
@pytest.mark.parametrize('status,error,allowed', [
    (403, {'code': 'insufficient_quota', 'type': 'permission_error'}, True),
    (429, {'code': 'insufficient_quota'}, True),
    (403, {'code': 'permission_denied', 'message': 'permission denied'}, False),
    (403, {'message': 'quoted insufficient_quota'}, False),
    (403, {'code': 'insufficient_quota', 'type': 'content_policy_violation'}, False),
    (401, {'code': 'insufficient_quota'}, False),
    (403, {'code': 'client_not_allowed'}, False),
])
def test_http_subscription_quota_403_keeps_provider_verdict(tmp_path, monkeypatch, mode, status, error, allowed):
    from app.atoms.L2_domain.error_script_classifier import next_reset_ts
    from tests.integration.test_provider_quota_in_request import (
        calls, exchange, locked_keys, provider_row, quota_until, seed, subscription,
    )

    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'default': {'stream': {'mode': mode}}}))
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    ex = exchange(tmp_path, httpx.Response(status, json={'error': error}))
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', 'subscription'), provider_row('Q', 'topup')])
    subscription(ex)
    ex.options = replace(ex.options, now_ts=100.0)
    res, wire = asyncio.run(ex.run())
    quota = allowed and error['code'] != 'client_not_allowed'
    expected_calls = ['A1', 'B'] if quota else ['A1', 'A2'] if allowed else ['A1']
    assert (res.status_code, calls(res)) == (200 if allowed else status, expected_calls)
    assert res.attempts[0].script_action == ('next_leg' if allowed else 'stop')
    assert quota_until(ex) == (next_reset_ts(1, now=100.0) if quota else 0.0)
    assert locked_keys(ex) == []
    assert peek_cred_failures('A1-c0', 'A1') == 0
    assert b'FAILED_ONLY' not in wire and get_active_stream_count() == 0
    if allowed:
        ex.assert_closed()
    else:
        assert not wire and not ex.sidecar.writes


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
@pytest.mark.parametrize('tap', [False, True])
@pytest.mark.parametrize('scope', ['session', 'turn', 'stop'])
def test_structured_terminal_turn_limit_preserves_scope_and_next_leg(tmp_path, monkeypatch, mode, tap, scope, isolated_ram, observed_stream_translators):
    from tests.sdk.stream_recovery_fixture import TrackedStream
    from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage

    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'default': {'stream': {'mode': mode}}}))
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    from cryptography.fernet import Fernet
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', Fernet.generate_key().decode())
    from app.atoms.L1_persistence.snapshot_ram_cache import reset_snapshot_store
    reset_snapshot_store()
    ex = exchange_for(tmp_path, [], buffered=False)
    ex.snap, ex.cli = _snapshot_route_for_test(ex.key, e_stop=scope == 'stop')
    terminal = {'code': 'session_turn_limit_exceeded', 'status_code': 400, 'message': 'Reached 105 turns'}
    frame = ('event: error\ndata: ' + json.dumps(terminal) + '\n\n').encode()
    ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'description': 'offline',
                            'parameters': {'type': 'object', 'properties': {}}}]
    ex.scripts = [TrackedStream([frame]), TrackedStream(response_frames(marker='OK', success=True, tools=True))]
    monkeypatch.setenv('NH_STREAM_SEMAPHORE_LIMIT', '4')
    res, wire = asyncio.run(ex.run())
    assert ex.streams and all(stream.closed == 1 for stream in ex.streams)
    from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count
    assert get_active_stream_count() == 0
    assert [a.leg_id for a in res.attempts if a.attempt_kind == 'upstream_call'] == (['A'] if scope == 'stop' else ['A', 'B']), (mode, tap, scope, res.attempts, res.status_code)
    assert res.status_code == (400 if scope == 'stop' else 200)
    assert res.attempts[0].error_code == 'turn_limit_reached'
    assert res.ok and b'OK' in wire if scope != 'stop' else not res.ok and not wire
    if scope != 'stop':
        assert [a.attempt_kind for a in res.attempts].count('gate_blocked') == 1


def _snapshot_route_for_test(key, *, e_stop):
    from app.atoms.L0_foundation.crypto_aead import encrypt_secret
    from app.atoms.L1_persistence.snapshot_records import (RoutingSnapshot, SnapshotClient,
        SnapshotCredential, SnapshotLeg, SnapshotProvider, SnapshotTemplate)
    legs = {}
    for pid, lid in (('P', 'A'), ('P', 'A2'), ('Q', 'B')):
        cid = f'{lid}-c0'
        credential = SnapshotCredential(cred_id=cid, leg_id=lid, cred_type='api_key', label='k0',
            secret_ciphertext=encrypt_secret(f'sk-synthetic-{lid}-0', key=key),
            masked_value='***', key_fingerprint=f'fingerprint-{lid}', key_generation=1,
            oauth_email='', oauth_refresh_ciphertext='', oauth_expires_at=0.0, status='active',
            cooldown_until=0.0, sort_order=0)
        legs[lid] = SnapshotLeg(id=lid, provider_id=pid, name=lid, model_id='gpt-5', enabled=True,
            entity_revision=1, key_generation=1, capabilities={r: {'supported': True, 'mode': 'allow'}
                for r in ('TEXT', 'TOOL', 'IMAGE', 'VIDEO')}, catalog_capabilities={},
            protocol_capabilities={'origin_protocol': 'openai_responses'}, max_context=128000,
            allow_context_up_to=128000, max_output=1024, allow_output_up_to=1024, time_windows=(),
            error_script_preset='standard',
            error_script={'turn_limit': [{'action': 'stop'}]} if e_stop and pid == 'P' else {},
            pricing={}, credentials=(credential,))
    providers = {
        'P': SnapshotProvider(id='P', name='P', prefix='P', base_url='https://93.184.216.34',
            protocol='openai_responses', auth_mode='api_key', billing_mode='subscription', status='active',
            balance_api_path='', poll_interval_sec=300, last_balance_vnd=None, quota_unit='tokens',
            quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0, protocol_capabilities={},
            extra={'allow_requests_per_turn': 105, 'max_requests_per_turn': 105, 'turn_limit_scope': 'session'},
            max_requests_per_turn=105, allow_requests_per_turn=105,
            turn_limit_scope='session' if e_stop else 'turn'),
        'Q': SnapshotProvider(id='Q', name='Q', prefix='Q', base_url='https://93.184.216.35',
            protocol='openai_responses', auth_mode='api_key', billing_mode='subscription', status='active',
            balance_api_path='', poll_interval_sec=300, last_balance_vnd=None, quota_unit='tokens',
            quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0, protocol_capabilities={}, extra={}),
    }
    template = SnapshotTemplate(id='tpl-1', name='Main', sort_order=0, leg_ids=('A', 'A2', 'B'))
    client = SnapshotClient(id='cli-acceptance', name='TestClient', token_hash='h', token_ciphertext='c',
        token_masked='m', enabled=True, is_internal=False, assignments={'TEXT_TOOL': 'tpl-1'})
    return RoutingSnapshot(version=1, catalog_rev=1, built_at=1000.0,
        providers_by_id=providers, legs_by_id=legs,
        credentials_by_id={leg.credentials[0].cred_id: leg.credentials[0] for leg in legs.values()},
        templates=(template,), templates_by_id={'tpl-1': template}, template_legs={'tpl-1': ('A', 'A2', 'B')},
        clients_by_id={'cli-acceptance': client}, token_hash_map={'h': 'cli-acceptance'},
        assignments={('cli-acceptance', 'TEXT_TOOL'): 'tpl-1'}), client
