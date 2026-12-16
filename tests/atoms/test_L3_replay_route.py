"""Real protocol bridge and temporary SQLite. No network or production credentials."""
import asyncio
import copy
import json
import sqlite3
import time
from contextlib import closing
from dataclasses import replace

import httpx
import pytest

from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE, clear_pause_state, record_pause
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.replay_route import AttemptStore
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram, policy
from tests.sdk.stream_recovery_fixture import response_frames


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    clear_pause_state()
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'cli-acceptance')
    monkeypatch.delenv('NH_RESPONSES_COLD_RESUME_CLIENTS', raising=False)
    monkeypatch.delenv('NH_RESPONSES_REPLAY_FALLBACK_CLIENTS', raising=False)
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"max_dispatches":3}}')
    yield
    clear_pause_state()


def denied(status=429):
    inner = {'error': {'code': CACHE_PAUSE_CODE, 'message': 'synthetic', 'type': 'permission_error'}}
    body = inner if status == 429 else {'error': {'message': json.dumps(inner), 'code': 'upstream_error'}}
    return httpx.Response(status, json=body, headers={'Retry-After': '120'})


@pytest.mark.parametrize('cold', [True, False])
@pytest.mark.parametrize('case', ['user', 'developer', 'tail', 'broken', 'unknown', 'other'])
async def test_dsh_interrupted_summary(tmp_path, monkeypatch, case, cold):
    cid = 'cli-acceptance' if case == 'other' else 'cli-dsh'
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', cid)
    ex = exchange(tmp_path, ([] if cold else [denied()]) + [response_frames(marker='OK', success=True)])
    ex.cli = replace(ex.cli, id=cid)
    ex.snap = replace(ex.snap, clients_by_id={cid: ex.cli})
    if cold:
        set_disabled(ex, 'XING-8')
    items = ex.payload['input']
    summary = {'type': 'summary_text', 'text': 'SYNTHETIC_SUMMARY'}
    if case == 'unknown':
        summary['file_id'] = 'unsupported'
    if case == 'broken':
        items.pop()
    items.append(dict(items[1], id='rs_next', summary=[summary]))
    if case == 'developer':
        items.append({'role': 'developer', 'content': 'context update'})
    if case != 'tail':
        items.append({'role': 'user', 'content': 'tiep tuc'})
    original = copy.deepcopy(ex.payload)
    result, _ = await ex.run()
    assert ex.payload == original
    if case in ('broken', 'unknown', 'other'):
        assert not result.ok and len(ex.requests) == (0 if cold else 1)
        if cold:
            assert result.status_code == 400 and 'replay_blocked' in str(result.body)
        return
    assert result.ok and len(ex.requests) == (1 if cold else 2)
    wire = ex.requests[-1][2]
    assert b'OPAQUE_A' not in wire and b'SYNTHETIC_SUMMARY' not in wire
    assert all(x in wire for x in (b'prior', b'result-1', b'result-2'))
    assert case == 'tail' or b'tiep tuc' in wire
    assert case != 'developer' or b'context update' in wire


def exchange(tmp_path, scripts, buffered=False, **backup):
    base = {'protocol': 'openai_responses', 'provider_pcaps': {'origin_protocol': 'openai_responses'},
            'preset': 'persistent', 'base_url': 'https://93.184.216.34'}
    ex = OfflineExchange(tmp_path, scripts=scripts, policies=(policy(max_retries=2),) if buffered else (), legs=[
        dict(base, leg_id='XING-8', provider_id='primary'), dict(base, leg_id='sibling', provider_id='primary'),
        {**base, 'leg_id': 'backup', 'provider_id': 'other', 'base_url': 'https://93.184.216.35', **backup},
    ])
    ex.payload['input'] += [
        {'type': 'reasoning', 'id': 'rs_old', 'encrypted_content': 'OPAQUE_A', 'summary': []},
        {'role': 'assistant', 'content': [{'type': 'output_text', 'text': 'prior'}]},
        *[{'type': 'function_call', 'id': f'fc_old{i}', 'name': 'web_search', 'arguments': '{}', 'call_id': f'c{i}'} for i in (1, 2)],
        *[{'type': 'function_call_output', 'output': f'result-{i}', 'call_id': f'c{i}'} for i in (2, 1)],
    ]
    ex.payload['tools'] = [{'type': 'function', 'name': 'web_search', 'parameters': {'type': 'object'}}]
    return ex


@pytest.mark.parametrize('status', [429, 502])
@pytest.mark.parametrize('buffered', [False, True])
def test_pause_independent_replay(tmp_path, status, buffered):
    ex = exchange(tmp_path, [denied(status), response_frames(marker='OK', success=True)], buffered)
    original = copy.deepcopy(ex.payload)
    response, wire = asyncio.run(ex.run())
    assert response.ok and wire.count(b'event: response.completed') == 1
    assert ex.payload == original and len(ex.requests) == 2
    first, second = ex.requests
    assert b'OPAQUE_A' in first[2] and '.35/' in second[0]
    assert b'OPAQUE_A' not in second[2] and b'fc_old' not in second[2] and b'rs_old' not in second[2]
    a, b = json.loads(first[2]), json.loads(second[2])
    assert a['tools'] == b['tools'] and a['prompt_cache_key'] == b['prompt_cache_key']
    assert [x.get('call_id') for x in b['input'] if 'call_id' in x] == ['c1', 'c2', 'c2', 'c1']
    assert all(text in str(b['input']) for text in ('prior', 'result-1', 'result-2', 'synthetic acceptance'))
    assert not any('encrypted_content' in item for item in b['input'])
    with closing(sqlite3.connect(ex.db)) as conn:
        events = conn.execute('select event_code,context_json from diagnostic_events').fetchall()
        assert 'compatible' in str(events) and 'OPAQUE_A' not in str(events)
        assert conn.execute('select cached_tokens,input_tokens from request_logs').fetchone() == (80, 100)
    assert ex.sidecar.writes and 'OPAQUE_A' not in str(ex.sidecar.writes)
    ex.assert_closed()


@pytest.mark.parametrize('case', ['disabled', 'missing', 'tool', 'gate', 'protocol'])
def test_unsafe_backup_returns_original_pause(tmp_path, monkeypatch, case):
    options = {'ui_caps': {'TEXT': {'supported': True}}} if case == 'gate' else {}
    if case == 'protocol':
        options.update(protocol='openai', provider_pcaps={'origin_protocol': 'openai'})
    ex = exchange(tmp_path, [denied()], **options)
    if case == 'disabled':
        monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', '')
    if case == 'missing':
        ex.payload['input'] = ex.payload['input'][1:2]
    if case == 'tool':
        ex.payload['input'].pop()
    response, wire = asyncio.run(ex.run())
    assert not wire and not response.ok and response.status_code == 429
    assert int(response.headers['retry-after']) == 120 and response.body['error']['code'] == CACHE_PAUSE_CODE
    assert len(ex.requests) == 1 and not ex.sidecar.writes


def test_paused_first_candidate_cannot_rebind_ciphertext(tmp_path):
    ex = exchange(tmp_path, [response_frames(success=True)])
    record_pause('primary', 'XING-8-c0', 1, {})
    response, _ = asyncio.run(ex.run())
    assert response.ok and len(ex.requests) == 1
    assert '.35/' in ex.requests[0][0] and b'OPAQUE_A' not in ex.requests[0][2]


def test_budget_reserves_compatible_backup_and_never_resets(tmp_path):
    ex = exchange(tmp_path, [httpx.Response(503), response_frames(success=True)])
    budget = RequestBudget.for_client('cli-acceptance')
    assert budget.hard_end - budget.started == 600
    ex.options = replace(ex.options, continuity=budget)
    times = []
    handler = ex.handler
    async def slow(request):
        times.append((budget.attempt_end, budget.hard_end))
        if len(times) == 1:
            budget.clock = lambda: budget.started + 550
        return await handler(request)
    ex.handler = slow
    response, _ = asyncio.run(ex.run())
    assert response.ok and budget.dispatches == 2 and times[0][0] <= budget.started + 540
    assert times[0][1] == times[1][1] and '.35/' in ex.requests[1][0]


def test_429_exhausted_and_concurrent_cooldown_no_dispatch(tmp_path):
    ex = exchange(tmp_path, [denied(), denied()])
    response, _ = asyncio.run(ex.run())
    assert response.status_code == 429 and len(ex.requests) == 2
    async def retry():
        async with httpx.AsyncClient(transport=httpx.MockTransport(ex.handler)) as http:
            return await asyncio.gather(*(bridge_proxy_request(endpoint_path='/v1/responses', headers={},
                payload=ex.payload, client=ex.cli, snapshot=ex.snap, request_id=f'req-retry-{i}',
                http_client=http, sidecar=ex.sidecar, options=ex.options) for i in range(4)))
    results = asyncio.run(retry())
    assert all(r.status_code == 429 and r.body['error']['code'] == CACHE_PAUSE_CODE for r in results)
    assert len(ex.requests) == 2


@pytest.mark.parametrize('buffered', [False, True])
async def test_next_turn_uses_known_owner_and_never_rehomes_ciphertext(tmp_path, buffered):
    ex = exchange(tmp_path, [denied(), response_frames(marker='WIN', success=True), response_frames(success=True)], buffered)
    assert (await ex.run())[0].ok
    ex.payload['input'][1]['encrypted_content'] = 'ENC_WIN'
    ex.payload['input'][1]['id'] = 'rs_WIN'
    async with httpx.AsyncClient(transport=httpx.MockTransport(ex.handler)) as http:
        result = await bridge_proxy_request(endpoint_path='/v1/responses', headers={'x-session-id': 'session-acceptance'},
            payload=ex.payload, client=ex.cli, snapshot=ex.snap, request_id='req-turn-2',
            http_client=http, sidecar=ex.sidecar, options=ex.options)
        if result.stream_iter:
            _ = [chunk async for chunk in result.stream_iter]
    assert result.ok and len(ex.requests) == 3
    assert '.35/' in ex.requests[2][0] and b'ENC_WIN' in ex.requests[2][2]
    ex.assert_closed()


def test_replay_effective_config_matches_deadline_in_admin_view(monkeypatch):
    from app.atoms.L2_domain.continuity_policy import resolve_policy
    for cid, hard, reserve in [('cli-acceptance', 600, 60), ('other', 3600, 0)]:
        p, _ = resolve_policy('{}', cid, {'enabled': True})
        assert (p.hard_deadline_s, p.independent_provider_reserve_s) == (hard, reserve)


def test_short_cap_keeps_primary_eligible(tmp_path, monkeypatch):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{},"providers":{"primary":10}}')
    ex = exchange(tmp_path, [response_frames(success=True)])
    assert asyncio.run(ex.run())[0].ok
    assert '.34/' in ex.requests[0][0] and b'OPAQUE_A' in ex.requests[0][2]


@pytest.mark.parametrize('buffered', [False, True])
def test_long_history_identical_sticky_retry_then_backup(tmp_path, buffered):
    ex = exchange(tmp_path, [httpx.Response(503), httpx.Response(503), response_frames(success=True)], buffered)
    ex.payload['input'][0]['content'][0]['text'] = 'context ' * 20000
    ex.payload['instructions'] = 'test cache identity'
    ex.payload['tools'][0]['parameters']['properties'] = {'name': {'type': 'string'}}
    result, _ = asyncio.run(ex.run())
    assert result.ok and len(ex.requests) == 3
    assert ex.requests[0] == ex.requests[1]
    assert b'OPAQUE_A' in ex.requests[0][2] and b'OPAQUE_A' not in ex.requests[2][2]
    assert '.35/' in ex.requests[2][0]
    assert json.loads(ex.requests[2][2])['input'][0]['content'][0]['text'] == 'context ' * 20000


def test_expired_pause_probe_reopens_credential(tmp_path):
    from app.atoms.L2_domain.cache_pause import pause_remaining
    ex = exchange(tmp_path, [response_frames(success=True)])
    record_pause('primary', 'XING-8-c0', 1, {'retry-after': '22'}, now=100)
    ex.options = replace(ex.options, now_ts=122)
    response, _ = asyncio.run(ex.run())
    assert response.ok and len(ex.requests) == 1 and '.34/' in ex.requests[0][0]
    assert pause_remaining('primary', 'XING-8-c0', 1, now=123) == 0


@pytest.mark.parametrize('failure', ['headers', 'metadata', 'plain'])
def test_two_dispatches_with_independent_candidate(tmp_path, monkeypatch, failure):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"max_dispatches":2}}')
    first = [b'event: response.created\ndata: {"type":"response.created","response":{"id":"r"}}\n\n']
    ex = exchange(tmp_path, [first if failure == 'metadata' else denied(), response_frames(success=True)])
    if failure == 'plain':
        ex.payload['input'] = ex.payload['input'][:1]
    if failure == 'headers':
        handler = ex.handler
        async def broken(request):
            if not ex.requests:
                ex.requests.append((str(request.url), {}, request.content))
                raise httpx.ConnectError('offline', request=request)
            return await handler(request)
        ex.handler = broken
    response, wire = asyncio.run(ex.run())
    assert response.ok and len(ex.requests) == 2 and '.35/' in ex.requests[1][0]
    assert b'OPAQUE_A' not in ex.requests[1][2] and wire.count(b'event: response.completed') == 1
    if failure == 'plain':
        assert ex.requests[0][2] == ex.requests[1][2]


def test_new_request_can_use_an_independently_healthy_credential(tmp_path):
    ex = OfflineExchange(tmp_path, scripts=[response_frames(success=True)], legs=[{
        'leg_id': 'single', 'provider_id': 'only', 'protocol': 'openai_responses',
        'base_url': 'https://93.184.216.34', 'secrets': ['sk-offline-first', 'sk-offline-second'],
    }])
    record_pause('only', 'single-c0', 1, {'retry-after': '7'})
    result, _ = asyncio.run(ex.run())
    assert result.ok and len(ex.requests) == 1 and result.attempts[-1].cred_id == 'single-c1'


def test_replay_gate_rejects_wire_over_context_limit(tmp_path):
    from app.atoms.L2_domain.request_classifier import classify_request
    ex = exchange(tmp_path, [denied()])
    profile = classify_request('/v1/responses', ex.payload)
    leg = ex.snap.legs_by_id['backup']
    limited = replace(leg, allow_context_up_to=profile.estimated_context_tokens)
    ex.snap = replace(ex.snap, legs_by_id={**ex.snap.legs_by_id, 'backup': limited})
    response, _ = asyncio.run(ex.run())
    assert response.status_code == 429 and len(ex.requests) == 1
    with closing(sqlite3.connect(ex.db)) as conn:
        assert conn.execute("select count(*) from diagnostic_events where context_json like '%replay_gate%'").fetchone()[0] == 1
        assert conn.execute("select count(*) from diagnostic_events where event_code='NH_PROVIDER_BUDGET_RESERVED'").fetchone()[0] == 0


def zcode_exchange(tmp_path, monkeypatch, buffered=False):
    monkeypatch.delenv('NH_RESPONSES_REPLAY_CLIENTS', raising=False)
    ex = exchange(tmp_path, [response_frames(marker='B', success=True), response_frames(marker='NEXT', success=True)])
    ex.snap, ex.cli = _make_snapshot_route(aead_key=ex.key, client_id='cli-zcode', legs_spec=[
        {'leg_id': lid, 'protocol': 'openai_responses', 'base_url': f'https://93.184.216.{ip}'}
        for lid, ip in [('XING-9', 34), ('KEYRUO-2', 35), ('td-1', 36)]
    ])
    if buffered:
        ex.options = replace(ex.options, stream_recovery_policies=(replace(policy(), client_ids=('cli-zcode',)),))
    return ex


def set_disabled(ex, *disabled):
    template = ex.snap.templates[0]
    items = tuple({'type': 'leg', 'leg_id': lid, 'enabled': lid not in disabled} for lid in template.leg_ids)
    template = replace(template, items=items)
    ex.snap = replace(ex.snap, templates=(template,), templates_by_id={template.id: template})


async def next_turn(ex):
    async with httpx.AsyncClient(transport=httpx.MockTransport(ex.handler)) as http:
        result = await bridge_proxy_request(endpoint_path='/v1/responses', headers={'x-session-id': 'session-acceptance'},
            payload=ex.payload, client=ex.cli, snapshot=ex.snap, request_id='req-zcode-next',
            http_client=http, sidecar=ex.sidecar, options=ex.options)
        if result.stream_iter:
            _ = [chunk async for chunk in result.stream_iter]
        return result


async def returning_key_exchange(tmp_path, *, buffered=False, shared=False):
    ex = OfflineExchange(tmp_path, scripts=[response_frames(marker='B', success=True), response_frames(success=True)],
        policies=(policy(),) if buffered else (), legs=[{
            'leg_id': 'A', 'provider_id': 'P', 'protocol': 'openai_responses', 'base_url': 'https://93.184.216.34',
            'secrets': ['synthetic-one', 'synthetic-two'], 'provider_extra': {'issuer_scope': 'provider'} if shared else {},
        }])
    now = time.time()
    record_pause('P', 'A-c0', 1, {'retry-after': '30'}, now=now)
    ex.options = replace(ex.options, now_ts=now)
    first, _ = await ex.run()
    assert first.ok and [a.cred_id for a in first.attempts] == ['A-c1']
    assert AttemptStore(ex.sidecar, ex.cli.id, 'session-acceptance').owner('ENC_B')
    ex.payload['input'] += [
        {'type': 'reasoning', 'id': 'rs_B', 'summary': [], 'encrypted_content': 'ENC_B'},
        {'role': 'assistant', 'content': 'prior'}, {'role': 'user', 'content': 'next'},
    ]
    ex.options = replace(ex.options, now_ts=now + 31)
    return ex


@pytest.mark.parametrize('buffered', [False, True], ids=['live', 'buffered'])
@pytest.mark.parametrize('mode', ['off', 'replay', 'shared'])
async def test_select_known_issuer_among_usable_keys(tmp_path, monkeypatch, buffered, mode):
    if mode != 'replay':
        monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    ex = await returning_key_exchange(tmp_path, buffered=buffered, shared=mode == 'shared')
    original = copy.deepcopy(ex.payload)
    result = await next_turn(ex)
    expected = 'A-c0' if mode == 'shared' else 'A-c1'
    assert (result.status_code, [a.cred_id for a in result.attempts], len(ex.requests)) == (200, [expected], 2)
    assert (result.stream_iter is None) is buffered
    sent = json.loads(ex.requests[1][2])
    assert sent['input'][1]['encrypted_content'] == 'ENC_B'
    assert sent['prompt_cache_key'] == original['prompt_cache_key'] and ex.payload == original
    assert [c.cred_id for c in ex.snap.legs_by_id['A'].credentials] == ['A-c0', 'A-c1']
    ex.assert_closed()


@pytest.mark.parametrize('blocked', ['pause', 'limit', 'chain'])
async def test_unavailable_owner_cannot_rehome_ciphertext(tmp_path, monkeypatch, blocked):
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    ex = await returning_key_exchange(tmp_path)
    if blocked == 'pause':
        record_pause('P', 'A-c1', 1, {'retry-after': '30'}, now=ex.options.now_ts)
    elif blocked == 'limit':
        leg = ex.snap.legs_by_id['A']
        other, owner = leg.credentials
        owner = replace(owner, max_requests_per_turn=1, allow_requests_per_turn=1, turn_limit_scope='session')
        ex.snap = replace(ex.snap, legs_by_id={'A': replace(leg, credentials=(other, owner))},
                          credentials_by_id={other.cred_id: other, owner.cred_id: owner})
    else:
        set_disabled(ex, 'A')
    result = await next_turn(ex)
    assert result.status_code == {'pause': 429, 'limit': 400, 'chain': 503}[blocked]
    assert len(ex.requests) == 1 and not result.attempts
    ex.assert_closed()


@pytest.mark.parametrize('buffered', [False, True])
@pytest.mark.parametrize('reenable', [False, True])
async def test_zcode_known_owner_survives_disabled_first_leg(tmp_path, monkeypatch, buffered, reenable):
    ex = zcode_exchange(tmp_path, monkeypatch, buffered)
    set_disabled(ex, 'XING-9')
    history = ex.payload['input']
    ex.payload['input'] = history[:1]
    assert (await ex.run())[0].ok and '.35/' in ex.requests[0][0]
    history[1].update(encrypted_content='ENC_B', id='rs_B')
    ex.payload['input'] = history
    if reenable:
        set_disabled(ex)
    result = await next_turn(ex)
    assert result.ok and len(ex.requests) == 2
    assert '.35/' in ex.requests[1][0] and b'ENC_B' in ex.requests[1][2]
    assert json.loads(ex.requests[1][2])['prompt_cache_key'] == ex.payload['prompt_cache_key']
    assert AttemptStore(ex.sidecar, 'cli-zcode', 'session-acceptance').owner('ENC_B')
    assert not AttemptStore(ex.sidecar, 'cli-zcode', 'other').owner('ENC_B')
    assert not AttemptStore(ex.sidecar, 'other', 'session-acceptance').owner('ENC_B')
    ex.assert_closed()


@pytest.mark.parametrize('disabled', ['chain', 'leg', 'provider'])
async def test_zcode_cold_resume_excludes_unknown_ciphertext(tmp_path, monkeypatch, disabled):
    ex = zcode_exchange(tmp_path, monkeypatch)
    if disabled == 'chain':
        set_disabled(ex, 'XING-9')
    elif disabled == 'leg':
        legs = dict(ex.snap.legs_by_id)
        legs['XING-9'] = replace(legs['XING-9'], enabled=False)
        ex.snap = replace(ex.snap, legs_by_id=legs)
    else:
        providers = dict(ex.snap.providers_by_id)
        providers['prov-0'] = replace(providers['prov-0'], status='disabled')
        ex.snap = replace(ex.snap, providers_by_id=providers)
    original = copy.deepcopy(ex.payload)
    response, _ = await ex.run()
    assert response.ok and len(ex.requests) == 1 and '.35/' in ex.requests[0][0]
    assert ex.payload == original and b'OPAQUE_A' not in ex.requests[0][2]
    sent = json.loads(ex.requests[0][2])
    assert sent['prompt_cache_key'] == original['prompt_cache_key']
    assert [i['call_id'] for i in sent['input'] if 'call_id' in i] == ['c1', 'c2', 'c2', 'c1']
    ex.payload['input'].extend([dict(original['input'][1], id='rs_B', encrypted_content='ENC_B'),
                                {'role': 'assistant', 'content': 'done'}])
    assert (await next_turn(ex)).ok and len(ex.requests) == 2
    assert '.35/' in ex.requests[1][0]
    assert all('encrypted_content' not in item for item in json.loads(ex.requests[1][2])['input'])
    ex.assert_closed()


@pytest.mark.parametrize('case', ['off', 'other_clients', 'incomplete', 'paused', 'known_disabled'])
async def test_zcode_no_unsafe_fallback(tmp_path, monkeypatch, case):
    ex = zcode_exchange(tmp_path, monkeypatch)
    set_disabled(ex, 'XING-9')
    if case in ('off', 'other_clients'):
        monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off' if case == 'off' else 'cli-dsh')
    if case == 'incomplete':
        ex.payload['input'].pop()
    if case == 'paused':
        record_pause('prov-1', 'KEYRUO-2-c0', 1, {})
    if case == 'known_disabled':
        set_disabled(ex)
        history = ex.payload['input']
        ex.payload['input'] = history[:1]
        assert (await ex.run())[0].ok and '.34/' in ex.requests[0][0]
        history[1].update(encrypted_content='ENC_B', id='rs_B')
        ex.payload['input'] = history
        set_disabled(ex, 'XING-9')
    before = len(ex.requests)
    result = await next_turn(ex)
    assert not result.ok and len(ex.requests) == before
    assert result.status_code == (429 if case == 'paused' else 400)


def diag_rows(ex, code):
    with closing(sqlite3.connect(ex.db)) as conn:
        rows = conn.execute(
            'select severity, context_json from diagnostic_events where event_code = ? order by id',
            (code,)).fetchall()
    return [(sev, json.loads(ctx or '{}')) for sev, ctx in rows]


def degraded_exchange(tmp_path, monkeypatch, *, replay='cli-dsh', fallback=True, broken=False):
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', replay)
    if fallback:
        monkeypatch.setenv('NH_RESPONSES_REPLAY_FALLBACK_CLIENTS', 'cli-dsh')
    ex = exchange(tmp_path, [response_frames(marker='OK', success=True)])
    ex.cli = replace(ex.cli, id='cli-dsh')
    ex.snap = replace(ex.snap, clients_by_id={'cli-dsh': ex.cli})
    set_disabled(ex, 'XING-8')
    if broken:
        ex.payload['input'].pop()
    ex.payload['input'].append({'type': 'reasoning', 'id': 'rs_missing',
        'summary': [{'type': 'summary_text', 'text': 'SYNTHETIC_SUMMARY'}]})
    ex.payload['input'].append({'role': 'user', 'content': 'tiep tuc'})
    return ex


def test_replay_degraded_to_cold_resume_when_ciphertext_missing(tmp_path, monkeypatch):
    ex = degraded_exchange(tmp_path, monkeypatch)
    original = copy.deepcopy(ex.payload)
    result, wire = asyncio.run(ex.run())
    assert result.ok and len(ex.requests) == 1 and '.34/' in ex.requests[0][0]
    assert result.status_code == 200 and wire.count(b'event: response.completed') == 1
    assert ex.payload == original
    sent = ex.requests[0][2]
    assert b'OPAQUE_A' not in sent and b'SYNTHETIC_SUMMARY' not in sent
    assert all(x in sent for x in (b'prior', b'result-1', b'result-2', b'tiep tuc'))
    payload = json.loads(sent)
    assert payload['prompt_cache_key'] == original['prompt_cache_key']
    assert [item['call_id'] for item in payload['input'] if 'call_id' in item] == ['c1', 'c2', 'c2', 'c1']
    assert all(item.get('type') != 'reasoning' and 'encrypted_content' not in item for item in payload['input'])
    degraded = diag_rows(ex, 'NH_REPLAY_DEGRADED')
    assert len(degraded) == 1
    severity, ctx = degraded[0]
    assert severity == 'WARNING'
    assert ctx['replay_blocked_reason'] == 'invalid_history' and ctx['degraded_to'] == 'cold_resume'
    assert 'OPAQUE_A' not in str(ctx) and 'SYNTHETIC_SUMMARY' not in str(ctx)
    modes = [c.get('replay_mode') for _, c in diag_rows(ex, 'NH_ISSUER_REPLAY')]
    assert modes and all(m == 'cold_resume' for m in modes)


def test_replay_fallback_disabled_keeps_400(tmp_path, monkeypatch):
    ex = degraded_exchange(tmp_path, monkeypatch, fallback=False)
    result, wire = asyncio.run(ex.run())
    assert not result.ok and result.status_code == 400 and len(ex.requests) == 0 and not wire
    assert result.body['error']['code'] == 'replay_blocked'
    assert result.body['error']['message'] == 'invalid_history'
    assert diag_rows(ex, 'NH_REPLAY_DEGRADED') == []


def test_replay_still_replays_when_compatible(tmp_path, monkeypatch):
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'cli-dsh')
    monkeypatch.setenv('NH_RESPONSES_REPLAY_FALLBACK_CLIENTS', 'cli-dsh')
    ex = exchange(tmp_path, [response_frames(marker='OK', success=True)])
    ex.cli = replace(ex.cli, id='cli-dsh')
    ex.snap = replace(ex.snap, clients_by_id={'cli-dsh': ex.cli})
    set_disabled(ex, 'XING-8')
    original = copy.deepcopy(ex.payload)
    result, wire = asyncio.run(ex.run())
    assert result.ok and len(ex.requests) == 1 and ex.payload == original
    sent = ex.requests[0][2]
    assert b'OPAQUE_A' not in sent and b'prior' in sent
    assert diag_rows(ex, 'NH_REPLAY_DEGRADED') == []
    modes = [c.get('replay_mode') for _, c in diag_rows(ex, 'NH_ISSUER_REPLAY')]
    assert modes == ['compatible']


@pytest.mark.parametrize('case', ['broken', 'missing_and_broken', 'off'])
def test_replay_fallback_contrasts(tmp_path, monkeypatch, case):
    replay = 'off' if case == 'off' else 'cli-dsh'
    ex = degraded_exchange(tmp_path, monkeypatch, replay=replay, broken=case != 'off')
    if case == 'broken':
        # Isolate a missing tool output. The mixed case also needs the second validation pass.
        ex.payload['input'] = [item for item in ex.payload['input'] if item.get('id') != 'rs_missing']
    result, wire = asyncio.run(ex.run())
    assert not result.ok and result.status_code == 400 and len(ex.requests) == 0 and not wire
    expected = 'issuer_mismatch' if case == 'off' else 'invalid_tool_history'
    assert result.body['error']['code'] == 'replay_blocked'
    assert result.body['error']['message'] == expected
    assert diag_rows(ex, 'NH_REPLAY_DEGRADED') == []


@pytest.mark.parametrize('env,replay,cold,fallback', [
    ({}, ('cli-dsh',), ('cli-zcode',), ()),
    ({'NH_RESPONSES_REPLAY_CLIENTS': 'cli-dsh,cli-zcode'}, ('cli-dsh', 'cli-zcode'), (), ()),
    ({'NH_RESPONSES_REPLAY_CLIENTS': 'cli-dsh,cli-zcode',
      'NH_RESPONSES_COLD_RESUME_CLIENTS': 'cli-zcode'}, ('cli-dsh', 'cli-zcode'), ('cli-zcode',), ()),
    ({'NH_RESPONSES_REPLAY_CLIENTS': 'off',
      'NH_RESPONSES_COLD_RESUME_CLIENTS': 'cli-zcode'}, (), ('cli-zcode',), ()),
    ({'NH_RESPONSES_REPLAY_CLIENTS': ' cli-dsh , cli-zcode ',
      'NH_RESPONSES_REPLAY_FALLBACK_CLIENTS': 'OFF,*,cli-dsh'}, ('cli-dsh', 'cli-zcode'), (), ('cli-dsh',)),
])
def test_cold_resume_env_independent_of_replay_env(monkeypatch, env, replay, cold, fallback):
    from app.config import Settings
    for name in ('NH_RESPONSES_REPLAY_CLIENTS', 'NH_RESPONSES_COLD_RESUME_CLIENTS',
                 'NH_RESPONSES_REPLAY_FALLBACK_CLIENTS'):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    settings = Settings()
    assert settings.responses_replay_clients == replay
    assert settings.responses_cold_resume_clients == cold
    assert settings.responses_replay_fallback_clients == fallback
