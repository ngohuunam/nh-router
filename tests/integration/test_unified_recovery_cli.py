"""P09: isolated CLI -> SQLite -> ASGI reload -> next request's frozen stream policy."""
import json
from types import SimpleNamespace as NS

import httpx
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_client
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider, update_provider
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer, StreamRecoveryBudget, resolve_stream_recovery
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
from tests.atoms.test_L4a_cli_client_continuity import CID, _run
from tests.atoms.test_L4b_http_clients import _setup


def _recovery(snapshot, pid):
    opts = ExecutionOptions(continuity=RequestBudget.for_client(CID, snapshot=snapshot))
    candidate = NS(provider=snapshot.providers_by_id[pid], leg=snapshot.legs_by_id[pid + '-1'],
                   credentials=('demo',), gate=NS(allowed=True))
    return resolve_stream_recovery(opts, CID, NS(candidates=(candidate,)), True)


def test_cli_convert_twice_and_restore_snapshot(tmp_path, monkeypatch):
    app, db, store = _setup(tmp_path, monkeypatch)
    monkeypatch.setenv('NH_ROUTER_DB', str(db))
    monkeypatch.setenv('NH_ROUTER_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('NH_ROUTER_DAEMON_TOKEN', 'isolated-test')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"providers":{"x":200},"legs":{"x-1":180}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.delenv('NH_CLI_DEFAULT_PRINCIPAL', raising=False)
    with transaction(db) as tx:
        create_client(tx, dict(id=CID, name='demo', text_tool_template='tpl-main'))
        for pid in ('x', 'y'):
            create_provider(tx, dict(id=pid, name=pid, prefix=pid, protocol='openai', auth_mode='api_key', billing_mode='topup',
                                     base_url='https://example.org', extra={'buffered_stream_recovery': pid == 'x'}))
            create_leg(tx, dict(id=pid + '-1', name=pid, model_id=pid, provider_id=pid))
    calls = []
    with TestClient(app, base_url='http://127.0.0.1:8000', client=('127.0.0.1', 50123)) as api:
        def reload(request):
            calls.append(request.url.path)
            return api.post(request.url.path, headers={'X-Daemon-Token': request.headers['X-Daemon-Token']})

        original = httpx.Client
        monkeypatch.setattr(httpx, 'Client', lambda **kw: original(transport=httpx.MockTransport(reload), **kw))
        cfg = {'client_idle_timeout_s': 300, 'max_dispatches': 4}
        saved = _run('set', '--mode', 'enabled', '--policy-json', json.dumps(cfg), '--revision', _run('get')['revision'])
        rev = saved['revision']
        old = store.get_current_snapshot()
        assert isinstance(_recovery(old, 'x'), StreamRecoveryBudget) and _recovery(old, 'y') is None
        plan = _run('validate', '--migrate-stream', '--revision', rev)
        assert plan['decision'] == 'convert' and plan['configured_policy']['stream']['provider_ids'] == ['x']
        x, y = plan['stream_preview']
        assert x['leg_id'] == 'x-1' and x['before']['source'] == 'provider_toggle'
        assert (x['before']['first_s'], x['before']['max_dispatches'], x['before']['user_inactive']) == (240, 2, 'stop')
        assert (x['after']['first_s'], x['after']['max_dispatches'], x['after']['user_inactive']) == (285, 4, 'error_script')
        assert x['after']['attempt_cap_s'] == 180 and y['after']['mode'] == 'direct'
        assert _run('get')['revision'] == rev and len(calls) == 1 and store.get_current_snapshot() is old
        with transaction(db) as tx:
            update_provider(tx, 'x', {'extra': {'buffered_stream_max_duration_s': 120}})
        _run('set', '--migrate-stream', '--revision', rev, '--catalog-revision', str(plan['catalog_revision']), expected=4)
        plan = _run('validate', '--migrate-stream')
        assert plan['stream_preview'][0]['before']['first_s'] == 120
        args = ['--migrate-stream', '--catalog-revision', str(plan['catalog_revision'])]
        with monkeypatch.context() as scoped:
            scoped.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"op","leg_ids":["x-1"],"max_retries":0}]')
            keep = _run('set', *args, '--revision', rev)
            assert keep['decision'] == 'keep_admin' and keep['retained_rules'] == ['op'] and keep['revision'] == rev
        result = _run('set', *args, '--revision', rev)
        assert result['changed'] and result['daemon_synced'] and result['revision'] != rev
        current = store.get_current_snapshot()
        assert current.clients_by_id[CID].continuity_revision == result['revision']
        assert type(_recovery(current, 'x')) is StreamBuffer and _recovery(current, 'y') is None
        assert _recovery(old, 'x').policy.max_duration_s == 240
        _run('set', *args, '--revision', rev, expected=4)
        again = _run('set', *args, '--revision', result['revision'])
        assert not again['changed'] and again['revision'] == result['revision']
        assert again['configured_policy'] == result['configured_policy'] and store.get_current_snapshot() is current
        restored = _run('set', '--restore-json', json.dumps(result['rollback']), '--revision', result['revision'])
        final = store.get_current_snapshot()
        assert restored['configured_policy'] == cfg and restored['effective_policy'] == saved['effective_policy']
        assert final.clients_by_id[CID].continuity_revision == restored['revision'] != rev
        assert _recovery(final, 'x').policy.max_duration_s == 120 and _recovery(final, 'y') is None
        assert calls == ['/api/internal/reload-snapshot'] * 3
