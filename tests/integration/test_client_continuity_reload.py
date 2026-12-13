"""Exercise a real admin update while a stream is waiting for upstream headers."""
import asyncio

import httpx

from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app
from tests.integration.test_continuity_http import Channel, _statuses


async def test_policy_change_keeps_inflight_stream_and_cache_identity(tmp_path, monkeypatch):
    from app.atoms.L4b_http.http_client_continuity import router

    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    calls = []

    async def upstream(request):
        calls.append((request.url, request.content, request.headers['authorization']))
        if len(calls) == 1:
            await first.heartbeat.wait()
            response = await admin.put(path, json={'mode': 'disabled', 'revision': enabled['revision']})
            assert response.status_code == 200 and response.json()['effective_enabled'] is False
            first.heartbeat.clear()
            await first.heartbeat.wait()
        return _oa_ok_handler(request)

    app, db, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    app.include_router(router)
    path = '/api/clients/cli-cc/session-continuity'
    first, second = Channel(info['client_token']), Channel(info['client_token'])
    origin = 'http://127.0.0.1:8000'
    old = store.get_current_snapshot()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url=origin, headers={'Origin': origin}) as admin:
            before = (await admin.get(path)).json()
            assert before['mode'] == 'inherit' and before['effective_enabled'] is False
            body = {'mode': 'enabled', 'revision': before['revision'], 'configured_policy': {'heartbeat_s': 0.02}}
            enabled = (await admin.put(path, json=body)).json()
            assert enabled['runtime_synced'] and enabled['effective_enabled']
            async with asyncio.timeout(6):
                await first.run(app)
                await second.run(app)
        now = store.get_current_snapshot()
        assert (old.version, old.catalog_rev) == (now.version, now.catalog_rev)
        assert first.heartbeat.is_set() and not second.heartbeat.is_set()
        assert _statuses(db) == [200, 200]
        assert len(calls) == 2 and calls[0] == calls[1]
    finally:
        reset_bridge_pool()


def test_cli_and_rest_share_revision_and_publish_through_daemon(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.atoms.L4a_cli.cli_runtime import run_cli
    from app.atoms.L4b_http.http_client_continuity import router
    from tests.atoms.test_L4b_http_clients import _setup

    app, db, store = _setup(tmp_path, monkeypatch)
    app.include_router(router)
    monkeypatch.setenv('NH_ROUTER_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('NH_ROUTER_DAEMON_FILE', str(tmp_path / 'daemon.json'))
    monkeypatch.setenv('NH_ROUTER_HOST', '127.0.0.1')
    monkeypatch.setenv('NH_ROUTER_PORT', '1')
    monkeypatch.setenv('NH_ROUTER_DAEMON_TOKEN', 'isolated-test')
    monkeypatch.setenv('NH_ROUTER_DB', str(db))
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    monkeypatch.delenv('NH_CLI_DEFAULT_PRINCIPAL', raising=False)
    origin = {'Origin': 'http://127.0.0.1:8000'}
    with TestClient(app, base_url=origin['Origin'], client=('127.0.0.1', 50123)) as api:
        created = api.post('/api/clients', headers=origin, json={'name': 'Test', 'template': 'tpl-main'})
        assert created.status_code == 200
        cid = created.json()['id']
        url = f'/api/clients/{cid}/session-continuity'
        initial = api.get(url).json()
        requests = []

        def reload(request):
            requests.append(request.url.path)
            return api.post(request.url.path, headers={'X-Daemon-Token': request.headers['X-Daemon-Token']})

        original = httpx.Client
        monkeypatch.setattr(httpx, 'Client', lambda **kw: original(transport=httpx.MockTransport(reload), **kw))
        args = ['--json', 'client', 'continuity']
        code, result = run_cli([*args, 'set', cid, '--mode', 'enabled', '--policy-json', '{"idle_s":45}',
                                '--revision', initial['revision']], emit=False)
        assert code == 0 and result['data']['daemon_synced']
        assert requests == ['/api/internal/reload-snapshot']
        saved = api.get(url).json()
        assert saved['runtime_synced'] and saved['effective_revision'] == result['data']['revision']
        assert saved['effective_policy'] == result['data']['effective_policy']
        assert store.get_current_snapshot().clients_by_id[cid].continuity_override['idle_s'] == 45
        reset = api.delete(url, headers=origin, params={'revision': saved['revision']}).json()
        code, result = run_cli([*args, 'get', cid], emit=False)
        assert code == 0 and result['data']['revision'] == reset['revision']
        assert result['data']['mode'] == 'inherit' and not reset['effective_enabled']
