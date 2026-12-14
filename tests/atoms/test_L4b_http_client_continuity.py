"""Per-client continuity control plane with real SQLite and an in-process ASGI client."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_client
from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L4b_http.http_client_continuity import router
from app.atoms.L4b_http.http_clients import router as clients_router

URL = '/api/clients/cli-demo/session-continuity'
ORIGIN = {'Origin': 'http://127.0.0.1:8000'}
POLICY = {'mode': 'enabled', 'configured_policy': {'idle_s': 123, 'max_dispatches': 4}}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db = tmp_path / 'continuity.db'
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'test-http-client-continuity-key')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"enabled":false}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.delenv('NH_ADMIN_TOKEN', raising=False)
    init_database(db)
    with transaction(db) as tx:
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl', 'Main', 1, 1, 1)")
        create_client(tx, {'id': 'cli-demo', 'name': 'Demo', 'text_tool_template': 'tpl'})
    app = FastAPI()
    app.state.db_path = db
    app.state.snapshot_cache = SnapshotStore()
    app.state.snapshot_cache.refresh_snapshot_from_db(db, force=True)
    app.state.sse_hub = Mock()
    app.include_router(clients_router)
    app.include_router(router)
    with TestClient(app) as api:
        yield api


def _view(response):
    assert response.status_code == 200, response.text
    assert response.headers['cache-control'] == 'no-store'
    assert 'token' not in response.text and 'sk-client-' not in response.text
    return response.json()


def _summary(client):
    rows = client.get('/api/clients').json()['clients']
    return next(r for r in rows if r['id'] == 'cli-demo')['session_continuity']


def test_get_preview_and_summary(client):
    before = _view(client.get(URL))
    assert before['client_id'] == 'cli-demo' and before['mode'] == 'inherit'
    assert before['revision'] == before['effective_revision']
    assert before['policy_source'] == 'env_default' and before['configured_policy'] == {}
    assert _summary(client) == {'mode': 'inherit', 'effective_enabled': False, 'runtime_synced': True}
    preview = _view(client.post(URL + '/preview', json=POLICY, headers=ORIGIN))
    assert preview['configured_policy'] == POLICY['configured_policy']
    assert preview['effective_policy']['enabled'] and preview['derived_deadlines']['idle_s'] == 123
    assert preview['runtime_synced'] is None
    assert preview['stream_preview'] == before['effective_streams'] == []
    assert _view(client.get(URL)) == before
    client.app.state.sse_hub.broadcast.assert_not_called()


def test_rest_migration_noop_restore_and_strict_envelopes(client):
    rev = _view(client.get(URL))['revision']
    plan = _view(client.post(URL + '/preview', json={'migrate_stream': True}, headers=ORIGIN))
    body = dict(migrate_stream=True, revision=rev, catalog_revision=plan['catalog_revision'])
    result = _view(client.put(URL, json=body, headers=ORIGIN))
    assert result['decision'] == 'keep_legacy' and not result['persisted'] and 'rollback' not in result
    for bad in ({'migrate_stream': True}, {**body, 'mode': 'enabled'}, {**body, 'catalog_revision': True},
                {**body, 'migrate_stream': 1}, {**body, 'restore': {}}, {**POLICY, 'catalog_revision': 0}, {'restore': None}):
        assert client.put(URL, json={**bad, 'revision': rev}, headers=ORIGIN).status_code == 400
    assert client.put(URL, json={**body, 'catalog_revision': 999}, headers=ORIGIN).status_code == 409
    client.app.state.sse_hub.broadcast.assert_not_called()
    saved = _view(client.put(URL, json={**POLICY, 'revision': rev}, headers=ORIGIN))
    restore = {'revision': saved['revision'], 'restore': saved['rollback']}
    assert client.put(URL, json={**restore, 'mode': 'enabled'}, headers=ORIGIN).status_code == 400
    for field in ('client_id', 'revision'):
        wrong = {**restore, 'restore': {**saved['rollback'], field: 'other'}}
        assert client.put(URL, json=wrong, headers=ORIGIN).status_code == 409
    assert _view(client.post(URL + '/preview', json={'restore': saved['rollback']}, headers=ORIGIN))['mode'] == 'inherit'
    assert _view(client.put(URL, json=restore, headers=ORIGIN))['mode'] == 'inherit'
    assert client.put(URL, json=restore, headers=ORIGIN).status_code == 409
    assert client.app.state.sse_hub.broadcast.call_count == 2


def test_save_conflict_reset_publish_and_audit(client):
    before = _view(client.get(URL))
    payload = {**POLICY, 'revision': before['revision']}
    state = client.app.state
    old = state.snapshot_cache.get_current_snapshot()
    saved = _view(client.put(URL, json=payload, headers=ORIGIN))
    assert saved['mode'] == 'enabled' and saved['policy_source'] == 'client'
    assert saved['runtime_synced'] and saved['revision'] == saved['effective_revision'] != before['revision']
    assert _summary(client) == {'mode': 'enabled', 'effective_enabled': True, 'runtime_synced': True}
    state.sse_hub.broadcast.assert_called_once_with('snapshot_reloaded', {'routing_version': old.version, 'catalog_revision': old.catalog_rev})
    assert client.put(URL, json=payload, headers=ORIGIN).status_code == 409
    assert client.post(URL + '/preview', json=payload, headers=ORIGIN).status_code == 409
    assert client.delete(URL, params={'revision': before['revision']}, headers=ORIGIN).status_code == 409
    assert _view(client.get(URL))['revision'] == saved['revision']
    reset = _view(client.delete(URL, params={'revision': saved['revision']}, headers=ORIGIN))
    assert reset['mode'] == 'inherit' and not reset['effective_enabled'] and reset['runtime_synced']
    assert state.sse_hub.broadcast.call_count == 2
    with read_connection(state.db_path) as rx:
        events = query_system_events(rx, event_code='NH_CTRL_MUTATION', component='http.client')['items']
    assert len(events) == 2 and 'idle_s' not in str(events) and 'sk-client-' not in str(events)


def test_failed_reload_reports_old_runtime_and_allows_recovery(client, monkeypatch):
    store = client.app.state.snapshot_cache
    before = _view(client.get(URL))
    with monkeypatch.context() as patch:
        patch.setattr(store, 'refresh_snapshot_from_db', Mock(side_effect=OSError('internal detail')))
        saved = _view(client.put(URL, json={**POLICY, 'revision': before['revision']}, headers=ORIGIN))
    assert saved['runtime_synced'] is False and saved['mode'] == 'enabled'
    assert saved['effective_policy'] == before['effective_policy'] and saved['effective_revision'] == before['revision']
    assert saved['revision'] != before['revision'] and 'internal detail' not in str(saved)
    assert _summary(client) == {'mode': 'enabled', 'effective_enabled': False, 'runtime_synced': False}
    assert _view(client.get(URL))['revision'] == saved['revision']
    client.app.state.sse_hub.broadcast.assert_not_called()
    retry = _view(client.put(URL, json={**POLICY, 'revision': saved['revision']}, headers=ORIGIN))
    assert retry['runtime_synced'] and retry['effective_enabled']


def test_invalid_admin_rules_fail_before_commit(client, monkeypatch):
    before = _view(client.get(URL))
    with monkeypatch.context() as patch:
        patch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"bad"}]')
        response = client.put(URL, headers=ORIGIN, json={**POLICY, 'revision': before['revision']})
        assert response.status_code == 400
    assert _view(client.get(URL)) == before
    client.app.state.sse_hub.broadcast.assert_not_called()


def test_admin_and_csrf(client, monkeypatch):
    assert client.get(URL, headers={**ORIGIN, 'X-Agent-Id': 'agent:test'}).status_code == 403
    assert client.get(URL, headers={**ORIGIN, 'Authorization': 'Bearer proxy'}).status_code == 403
    assert client.put(URL, json=POLICY).status_code == 403
    assert client.post(URL + '/preview', json=POLICY).status_code == 403
    assert client.delete(URL, params={'revision': 'stale'}).status_code == 403
    monkeypatch.setenv('NH_ADMIN_TOKEN', 'unit-admin')
    assert client.get(URL, headers=ORIGIN).status_code == 403
    _view(client.get(URL, headers={'X-Admin-Token': 'unit-admin'}))
    client.app.state.sse_hub.broadcast.assert_not_called()


def test_reject_ambiguous_json_and_invalid_fields(client):
    before = _view(client.get(URL))
    assert client.get(URL.replace('cli-demo', 'missing')).status_code == 404
    assert client.put(URL, json=POLICY, headers=ORIGIN).status_code == 400
    assert client.delete(URL, headers=ORIGIN).status_code == 400
    duplicate = [('revision', 'stale'), ('revision', before['revision'])]
    assert client.delete(URL, params=duplicate, headers=ORIGIN).status_code == 400
    for raw in ('[]', '{', '{"mode":"disabled","mode":"enabled"}', '{"mode":"enabled","configured_policy":{"idle_s":NaN}}'):
        response = client.post(URL + '/preview', content=raw, headers={**ORIGIN, 'Content-Type': 'application/json'})
        assert response.status_code == 400
    for change in ({'revision': True}, {'mode': []}, {'unknown': 'private'}, {'configured_policy': {'enabled': True}},
                   {'configured_policy': {'max_dispatches': '4'}}, {'configured_policy': {'idle_s': False}}):
        response = client.put(URL, json={**POLICY, 'revision': before['revision'], **change}, headers=ORIGIN)
        assert response.status_code == 400 and 'private' not in response.text
    assert _view(client.get(URL)) == before
    client.app.state.sse_hub.broadcast.assert_not_called()
