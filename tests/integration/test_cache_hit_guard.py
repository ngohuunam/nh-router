"""Completion → next selection, real SDK and MockTransport, no network or live catalog."""
import asyncio
import json
from dataclasses import replace

import httpx
import pytest
from cryptography.fernet import Fernet
from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L2_domain.draft_ops_engine import add_hook, create_draft
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L2_domain.routing_selector import simulate
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions
from tests.atoms.test_L3_stream_and_response_bridge import _build_two_leg_db_snapshot
from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route, _RawStream


def response(mode, cached):
    usage = {'prompt_tokens': 100, 'completion_tokens': 1, 'total_tokens': 101}
    if cached is not None:
        usage['prompt_tokens_details'] = {'cached_tokens': cached}
    base = {'id': 'chatcmpl-x', 'model': 'gpt-4o', 'created': 1000}
    msg = {'role': 'assistant', 'content': 'ok'}
    if mode == 'json':
        return httpx.Response(200, json={**base, 'object': 'chat.completion', 'usage': usage,
            'choices': [{'index': 0, 'message': msg, 'finish_reason': 'stop'}]})
    chunk = {**base, 'object': 'chat.completion.chunk'}
    data = [
        {**chunk, 'choices': [{'index': 0, 'delta': msg, 'finish_reason': None}]},
        {**chunk, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]},
        {**chunk, 'choices': [], 'usage': usage},
    ]
    chunks = [f'data: {json.dumps(item)}\n\n'.encode() for item in data] + [b'data: [DONE]\n\n']
    return httpx.Response(200, headers={'content-type': 'text/event-stream'}, stream=_RawStream(chunks))


@pytest.mark.parametrize('mode,low,count,reset', [('json', 0, 5, 8), ('live', 39, 8, 10), ('buffered', 29, 5, 8)])
def test_bridge_skips_guarded_leg_and_recovers(mode, low, count, reset):
    key = Fernet.generate_key()
    specs = [{'leg_id': lid, 'model_id': 'gpt-4o', 'base_url': f'https://93.184.216.{ip}'}
             for lid, ip in [('a', 34), ('b', 35)]]
    snap, cli = _make_snapshot_route(aead_key=key, legs_spec=specs, client_id=f'guard-{mode}')
    hook = {'type': 'hook', 'hook_type': 'cache_hit_guard', 'id': 'watch'}
    items = (hook, {'type': 'leg', 'leg_id': 'a'}, {'type': 'leg', 'leg_id': 'b'})
    tpl = replace(snap.templates[0], items=items)
    snap = replace(snap, templates=(tpl,), templates_by_id={tpl.id: tpl})
    seen = []

    def handler(req):
        seen.append(req.url.host)
        return response(mode, None if len(seen) == 1 else low if req.url.host.endswith('.34') else 51)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for i in range(1 + count + reset + 1):
                blocked = count < i <= count + reset
                sim = simulate(snap, client_id=cli.id)
                assert sim.leg_id == ('b' if blocked else 'a'), (i, sim.steps)
                payload = {'model': 'router', 'stream': mode != 'json', 'messages': [{'role': 'user', 'content': 'hello'}]}
                result = await bridge_proxy_request(endpoint_path='/v1/chat/completions', headers={}, payload=payload,
                    client=cli, snapshot=snap, request_id=f'cache-{mode}-{i}', http_client=client,
                    options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=False), sidecar=InMemoryLRUSidecar(),
                    buffer_stream=mode == 'buffered')
                assert result.ok, result.body
                if result.stream_iter is not None:
                    assert b'[DONE]' in b''.join([chunk async for chunk in result.stream_iter])
                assert len(seen) == i + 1 and seen[-1].endswith('.35' if blocked else '.34')
                if blocked:
                    assert result.attempts[0].attempt_kind == 'gate_blocked'
                    assert 'cache_hit_guard' in result.attempts[0].gate_reason
                    assert not result.attempts[0].cred_id

    asyncio.run(run())
    assert all(c.status == 'active' and not c.cooldown_until for c in snap.credentials_by_id.values())


def test_committed_guard_survives_refresh_and_logs_block_without_dispatch(tmp_path, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', key)
    monkeypatch.setenv('NH_ALLOW_LOOPBACK_UPSTREAM', '1')
    db = tmp_path / 'guard.db'
    _build_two_leg_db_snapshot(db, key)
    ctx = build_ui_admin_context({'origin': 'http://127.0.0.1', 'host': '127.0.0.1'}, method='POST', client_host='127.0.0.1')
    draft = create_draft(db, ctx)
    add_hook(db, ctx, draft['draft_id'], template_id='tpl-1', hook_type='cache_hit_guard', position=0)
    commit_draft(db, ctx, draft['draft_id'], base_version=draft['base_version'])
    ports = []

    def handler(req):
        ports.append(req.url.port)
        if len(ports) == 1:
            return httpx.Response(502, json={'error': {'message': 'temporary'}})
        return response('json', 0 if req.url.port == 9400 else 99)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            for i in range(7):
                snap = refresh_snapshot_from_db(db, force=True)
                cli = snap.clients_by_id['cli-assistant']
                if i == 6:
                    tpl = replace(snap.templates[0], items=snap.templates[0].items[:2], leg_ids=('L1',))
                    snap = replace(snap, templates=(tpl,), templates_by_id={tpl.id: tpl})
                result = await bridge_proxy_request(endpoint_path='/v1/chat/completions', headers={},
                    payload={'model': 'router', 'messages': [{'role': 'user', 'content': 'test'}]},
                    client=cli, snapshot=snap, db_path=db, request_id=f'guard-db-{i}', http_client=client)
                assert result.status_code == (503 if i == 6 else 200), result.body
                if i == 6:
                    assert result.outcome_category == 'gate_blocked_all'

    asyncio.run(run())
    assert ports == [9400] * 6 + [9401]
    with read_transaction(db) as conn:
        for i in (5, 6):
            attempt = get_request_detail(conn, f'guard-db-{i}')['attempts'][0]
            assert attempt['leg_id'] == 'L1' and attempt['attempt_kind'] == 'gate_blocked'
            assert 'cache_hit_guard' in attempt['gate_reason'] and '<30%' in attempt['gate_reason']
        assert simulate(conn, client_id='cli-assistant').leg_id == 'L2'
        assert simulate(conn, template_id='tpl-1').leg_id == 'L1'
