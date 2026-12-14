"""P10: compare CLI and REST against the same temporary catalog and runtime snapshot."""
import json

import pytest

from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider, update_provider
from app.atoms.L1_persistence.sqlite_tx import transaction
from tests.atoms.test_L4a_cli_client_continuity import _run
from tests.atoms.test_L4b_http_client_continuity import ORIGIN, POLICY, URL, _view, client


@pytest.fixture
def api(client, monkeypatch, tmp_path):
    state = client.app.state
    monkeypatch.setenv('NH_ROUTER_DB', str(state.db_path))
    monkeypatch.setenv('NH_ROUTER_DATA_DIR', str(tmp_path))
    monkeypatch.delenv('NH_CLI_DEFAULT_PRINCIPAL', raising=False)
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"providers":{"x":200},"legs":{"l":90}}')
    with transaction(state.db_path) as tx:
        create_provider(tx, dict(id='x', name='X', prefix='X', protocol='openai', auth_mode='api_key', billing_mode='topup',
                                 base_url='https://93.184.216.34', extra={'buffered_stream_recovery': True, 'private': 'omit-me'}))
        create_leg(tx, dict(id='l', name='L', model_id='m', provider_id='x'))
    state.snapshot_cache.refresh_snapshot_from_db(state.db_path, force=True)
    yield client


def _same(rest, cli):
    assert 'omit-me' not in str(rest) + str(cli)
    for key in ('mode', 'revision', 'policy_source', 'configured_policy', 'effective_policy', 'effective_streams', 'catalog_revision'):
        assert rest[key] == cli[key]
    return rest['effective_streams'][0]


def test_convert_flat_save_and_rollback(api):
    before = _view(api.get(URL))
    assert _same(before, _run('get'))['source'] == 'provider_toggle'
    saved = _view(api.put(URL, headers=ORIGIN, json={**POLICY, 'revision': before['revision']}))
    plan = _view(api.post(URL + '/preview', headers=ORIGIN, json={'migrate_stream': True}))
    cli = _run('validate', '--migrate-stream')
    assert plan['stream_preview'] == cli['stream_preview'] and plan['decision'] == 'convert'
    route = _same(plan, cli)
    assert (route['mode'], route['source'], route['attempt_cap_s'], route['max_dispatches']) == ('buffered', 'profile', 90, 4)
    change = dict(migrate_stream=True, revision=saved['revision'], catalog_revision=plan['catalog_revision'])
    converted = _view(api.put(URL, headers=ORIGIN, json=change))
    assert converted['persisted'] and _same(converted, _run('get')) == route
    again = _view(api.put(URL, headers=ORIGIN, json={**change, 'revision': converted['revision']}))
    assert not again['persisted'] and again['decision'] == 'already_migrated'
    assert api.app.state.sse_hub.broadcast.call_count == 2
    undo = {'restore': converted['rollback'], 'revision': converted['revision']}
    draft = _view(api.post(URL + '/preview', headers=ORIGIN, json=undo))
    assert _same(draft, _run('validate', '--restore-json', json.dumps(undo['restore'])))['source'] == 'provider_toggle'
    restored = _view(api.put(URL, headers=ORIGIN, json=undo))
    assert restored['configured_policy'] == POLICY['configured_policy'] and restored['effective_streams'] == saved['effective_streams']
    manual = {'mode': 'enabled', 'revision': restored['revision'], 'configured_policy': {'stream': {'mode': 'buffered', 'provider_ids': ['x']}}}
    scoped = _view(api.put(URL, headers=ORIGIN, json=manual))
    flat = _view(api.put(URL, headers=ORIGIN, json={**POLICY, 'revision': scoped['revision']}))
    assert flat['configured_policy']['stream'] == manual['configured_policy']['stream']
    assert _same(flat, _run('get')) == route


def test_admin_rule_wins_and_explains_conflict(api, monkeypatch):
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"guard","leg_ids":["l"],"max_retries":0,"max_duration_s":60}]')
    draft = {'mode': 'enabled', 'configured_policy': {'stream': {'mode': 'direct'}}}
    plan = _view(api.post(URL + '/preview', headers=ORIGIN, json=draft))
    cli = _run('validate', '--mode', 'enabled', '--policy-json', json.dumps(draft['configured_policy']))
    row = _same(plan, cli)
    assert (row['source'], row['mode'], row['first_s'], row['max_dispatches']) == ('env:guard', 'buffered', 60, 1)
    assert (row['provider_cap_s'], row['leg_cap_s'], row['attempt_cap_s']) == (200, 90, 90)
    saved = _view(api.put(URL, headers=ORIGIN, json={**draft, 'revision': plan['revision']}))
    assert _same(saved, _run('get')) == row
    for result in (plan, cli, saved, _view(api.get(URL))):
        assert any('guard' in msg for msg in result['validation_warnings'])
    invalid = {'mode': 'enabled', 'configured_policy': {'providers': {'x': 900}}, 'revision': saved['revision']}
    rejected = api.put(URL, headers=ORIGIN, json=invalid)
    assert rejected.status_code == 400 and 'NH_SESSION_CONTINUITY' in rejected.text
    assert _view(api.get(URL))['revision'] == saved['revision']


def test_stale_catalog_does_not_change_runtime_projection(api):
    before = _view(api.get(URL))
    with transaction(api.app.state.db_path) as tx:
        update_provider(tx, 'x', {'extra': {'buffered_stream_max_duration_s': 100}})
    assert _view(api.get(URL))['effective_streams'][0]['first_s'] == 240
    assert _run('get')['effective_streams'][0]['first_s'] == 100
    draft = _view(api.post(URL + '/preview', headers=ORIGIN, json=POLICY))
    cli = _run('validate', '--mode', 'enabled', '--policy-json', json.dumps(POLICY['configured_policy']))
    assert draft['stream_preview'] == cli['stream_preview'] and _same(draft, cli)['first_s'] == 100
    change = dict(migrate_stream=True, revision=before['revision'], catalog_revision=before['catalog_revision'])
    assert api.put(URL, headers=ORIGIN, json=change).status_code == 409
    api.app.state.sse_hub.broadcast.assert_not_called()
