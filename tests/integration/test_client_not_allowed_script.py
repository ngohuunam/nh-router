"""HTTP 403 client_not_allowed follows stored scripts in offline bridge calls."""
import asyncio
import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.continuity_policy import parse_policy
from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import response_frames


MODES = ['legacy-direct', 'legacy-buffered', 'direct', 'buffered']
RETRY_ROUTE = [{'action': 'retry', 'times': 1, 'delay_ms': 0},
               {'action': 'next_key'}, {'action': 'next_leg'}]


def denied():
    return httpx.Response(403, json={'error': {
        'code': 'client_not_allowed', 'message': 'Synthetic client is not allowed'}})


def exchange_for(tmp_path, monkeypatch, *, mode, script=None, tap=True, failures=1, recovery=None):
    legacy = mode.startswith('legacy')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}' if legacy else json.dumps({
        'default': {'stream': {'mode': mode}}}))
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    legs = [dict(leg_id=lid, protocol='openai_responses', model_id='gpt-5',
                 base_url='https://93.184.216.34', billing_mode='subscription',
                 provider_pcaps={'origin_protocol': 'openai_responses'},
                 secrets=[f'sk-synthetic-{lid}-{n}' for n in range(2 if lid == 'main' else 1)])
            for lid in ('main', 'backup')]
    if script is not None:
        for leg in legs:
            leg['error_script'] = script
    policies = (recovery or policy(max_retries=4),) if mode == 'legacy-buffered' else () if legacy else None
    ex = OfflineExchange(tmp_path, scripts=[denied() for _ in range(failures)] + [
        response_frames(marker='SUCCESS_ONLY', success=True)], legs=legs, policies=policies)
    if not tap:
        ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'description': 'offline',
                                'parameters': {'type': 'object', 'properties': {}}}]
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    with transaction(ex.db) as conn:
        for provider in ex.snap.providers_by_id.values():
            create_provider(conn, dict(id=provider.id, name=provider.name, prefix=provider.prefix,
                base_url=provider.base_url, protocol=provider.protocol, auth_mode='api_key', billing_mode='subscription'))
        for leg in ex.snap.legs_by_id.values():
            create_leg(conn, dict(id=leg.id, provider_id=leg.provider_id, name=leg.name, model_id=leg.model_id))
            for index, cred in enumerate(leg.credentials):
                add_leg_credential(conn, leg.id, dict(id=cred.cred_id, cred_type='api_key', label=cred.label,
                    secret=f'sk-synthetic-{leg.id}-{index}'))
    return ex


def assert_no_automatic_mutations(ex):
    with closing(sqlite3.connect(ex.db)) as conn:
        assert conn.execute(
            "SELECT id FROM leg_credentials WHERE status != 'active' OR cooldown_until > 0").fetchall() == []
        assert conn.execute('SELECT id FROM providers WHERE quota_exhausted_until > 0').fetchall() == []
    for leg in ex.snap.legs_by_id.values():
        assert all(peek_cred_failures(cred.cred_id, leg.id) == 0 for cred in leg.credentials)
    assert get_active_stream_count() == 0


@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('tap', [False, True], ids=['replay', 'tap'])
def test_client_not_allowed_retry_then_next_key_then_next_leg(
    tmp_path, monkeypatch, observed_stream_translators, mode, tap,
):
    ex = exchange_for(tmp_path, monkeypatch, mode=mode, tap=tap, failures=4, script={'4xx': RETRY_ROUTE})
    result, wire = asyncio.run(ex.run())
    sent = [a for a in result.attempts if a.attempt_kind == 'upstream_call']
    assert result.ok and result.status_code == 200 and b'SUCCESS_ONLY' in wire
    assert [(a.leg_id, a.cred_id) for a in sent] == [
        ('main', 'main-c0'), ('main', 'main-c0'), ('main', 'main-c1'), ('main', 'main-c1'), ('backup', 'backup-c0')]
    assert [a.script_action for a in sent[:4]] == ['retry', 'next_key', 'retry', 'next_leg']
    assert [a.status_code for a in sent] == [403] * 4 + [200]
    assert ex.requests[0] == ex.requests[1] and ex.requests[2] == ex.requests[3]
    assert sent[0].key_fingerprint == sent[1].key_fingerprint
    assert sent[2].key_fingerprint == sent[3].key_fingerprint
    assert len({request[2] for request in ex.requests}) == 1
    payload = json.loads(ex.requests[0][2])
    assert payload['prompt_cache_key'] == 'synthetic-cache-identity'
    assert payload['include'] == ['reasoning.encrypted_content']
    assert observed_stream_translators == [(tap, {} if tap else {'pb_alias_web_search': 'web_search'})]
    assert_no_automatic_mutations(ex)
    ex.assert_closed()


@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('explicit', [False, True], ids=['standard', 'explicit-stop'])
def test_client_not_allowed_stop_preserves_http_403(tmp_path, monkeypatch, mode, explicit):
    script = {'4xx': [{'action': 'stop'}]} if explicit else None
    ex = exchange_for(tmp_path, monkeypatch, mode=mode, script=script)
    result, wire = asyncio.run(ex.run())
    assert not result.ok and result.status_code == 403 and not wire
    assert len(ex.requests) == 1 and not ex.streams and not ex.sidecar.writes
    assert [(a.leg_id, a.cred_id, a.status_code, a.script_action) for a in result.attempts] == [
        ('main', 'main-c0', 403, 'stop')]
    assert result.usage is None
    assert_no_automatic_mutations(ex)


@pytest.mark.parametrize('mode', MODES)
@pytest.mark.parametrize('custom_action', ['retry', 'stop'])
def test_client_not_allowed_custom_rule_overrides_4xx_in_both_directions(
    tmp_path, monkeypatch, mode, custom_action,
):
    custom_steps = [{'action': 'retry', 'times': 1, 'delay_ms': 0}, {'action': 'stop'}]
    script = {'4xx': [{'action': 'stop'}] if custom_action == 'retry' else RETRY_ROUTE,
              'custom_rules': [{'id': 'client-override', 'enabled': True, 'status_codes': [403],
                  'body_pattern': 'client_not_allowed',
                  'steps': custom_steps if custom_action == 'retry' else [{'action': 'stop'}]}]}
    ex = exchange_for(tmp_path, monkeypatch, mode=mode, script=script)
    result, wire = asyncio.run(ex.run())
    assert result.ok is (custom_action == 'retry')
    assert result.attempts[0].script_action == custom_action
    if custom_action == 'retry':
        assert result.status_code == 200 and b'SUCCESS_ONLY' in wire
        assert [(a.leg_id, a.cred_id) for a in result.attempts] == [('main', 'main-c0')] * 2
        assert ex.requests[0] == ex.requests[1]
        ex.assert_closed()
    else:
        assert result.status_code == 403 and len(ex.requests) == 1 and not wire and not ex.sidecar.writes
    assert_no_automatic_mutations(ex)


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
def test_client_not_allowed_retry_respects_dispatch_limit(tmp_path, monkeypatch, mode):
    ex = exchange_for(tmp_path, monkeypatch, mode=mode, script={'4xx': RETRY_ROUTE})
    budget = RequestBudget(parse_policy(json.dumps({'default': {
        'stream': {'mode': mode}, 'max_dispatches': 1}})), 0, lambda: 0)
    ex.options = replace(ex.options, continuity=budget)
    result, wire = asyncio.run(ex.run())
    assert not result.ok and len(ex.requests) == 1 and not wire and not ex.sidecar.writes
    assert result.attempts[0].status_code == 403
    assert result.attempts[0].script_action == 'retry'
    assert 'dispatch_limit' in json.dumps(result.body)
    assert budget.dispatches == 1 and budget.dispatch_cap == 1
    assert_no_automatic_mutations(ex)


def test_client_not_allowed_retry_respects_legacy_buffer_retry_limit(tmp_path, monkeypatch):
    ex = exchange_for(tmp_path, monkeypatch, mode='legacy-buffered', script={'4xx': RETRY_ROUTE},
                      recovery=policy(max_retries=0))
    budget = RequestBudget(parse_policy('{}'), 0, lambda: 0)
    ex.options = replace(ex.options, continuity=budget)
    result, wire = asyncio.run(ex.run())
    assert not result.ok and len(ex.requests) == 1 and not wire and not ex.sidecar.writes
    assert result.attempts[0].script_action == 'retry'
    assert 'buffer_retry_limit' in json.dumps(result.body)
    assert budget.dispatches == 1 and budget.dispatch_cap == 1
    assert budget.dispatch_limit_code == 'buffer_retry_limit'
    assert_no_automatic_mutations(ex)


@pytest.mark.parametrize('mode', ['direct', 'buffered'])
@pytest.mark.parametrize('tap', [False, True], ids=['replay', 'tap'])
@pytest.mark.parametrize('status', [None, 403], ids=['no-status', 'explicit-403'])
def test_client_not_allowed_sse_terminal_keeps_existing_auth_guard(
    tmp_path, monkeypatch, observed_stream_translators, mode, tap, status,
):
    ex = exchange_for(tmp_path, monkeypatch, mode=mode, tap=tap, script={'4xx': RETRY_ROUTE, '5xx': RETRY_ROUTE})
    error = {'code': 'client_not_allowed', 'message': 'Synthetic client is not allowed'}
    if status is not None:
        error['status_code'] = status
    frames = response_frames(terminal_event='error', error=error)
    ex.scripts = [[*frames[:2], frames[-1]]]
    result, wire = asyncio.run(ex.run())
    # Structured terminal evidence already maps this auth code to 401, including conflicting numeric 403.
    assert not result.ok and result.status_code == 401
    assert len(ex.requests) == 1 and not wire and not ex.sidecar.writes
    assert result.attempts[0].script_action == 'stop'
    assert observed_stream_translators == [(tap, {} if tap else {'pb_alias_web_search': 'web_search'})]
    assert_no_automatic_mutations(ex)
    ex.assert_closed()
