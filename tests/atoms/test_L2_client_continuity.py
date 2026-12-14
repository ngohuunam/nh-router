import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_client, delete_client, update_client
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.session_continuity import RequestBudget

PRESET = {'client_idle_timeout_s': 300, 'first_content_deadline_s': 285, 'transport_margin_s': 15,
          'independent_provider_reserve_s': 75, 'heartbeat_s': 0}
CLIENT = {'name': 'Test A', 'id': 'cli-a', 'text_tool_template': 'tpl-a'}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    from app.atoms.L2_domain import client_continuity as api
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'unit-test-secret-key-0123456789abcd')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({'default': {'enabled': True, 'idle_s': 49},
        'clients': {'cli-a': {'heartbeat_s': 5}}, 'providers': {'x': 30}, 'legs': {'y': 20}}))
    db = tmp_path / 'clients.db'
    init_database(db)
    with transaction(db) as tx:
        tx.execute("INSERT INTO templates(id,name,sort_order,created_at,updated_at) VALUES ('tpl-a','A',1,0,0)")
        create_client(tx, CLIENT)
        create_client(tx, {**CLIENT, 'id': 'cli-b', 'name': 'Test B'})
    store = SnapshotStore()
    store.refresh_snapshot_from_db(db, force=True)

    def get(cid='cli-a'):
        with read_transaction(db) as rx:
            return api.get_continuity(rx, cid, store.get_current_snapshot())

    return api, db, store, get


def test_modes_restart_snapshot_and_client_isolation(setup):
    api, db, store, get = setup
    before, other = get(), get('cli-b')
    snap = store.get_current_snapshot()
    original_budget = RequestBudget.for_client('cli-a', 7, snapshot=snap)
    assert before['policy_source'] == 'env_client' and before['effective_policy']['heartbeat_s'] == 5
    assert other['policy_source'] == 'env_default' and other['effective_enabled']
    body = {'revision': before['revision'], 'mode': 'enabled', 'configured_policy': PRESET}
    with read_transaction(db) as rx:
        draft = api.preview_continuity(rx, 'cli-a', body, snap)
        assert draft['derived_deadlines'] == dict(primary_s=210, reserve_s=75, margin_s=15, first_s=285, header_s=285, hard_s=3600, idle_s=285)
        assert draft['validation_warnings'] and get() == before
    enabled = api.save_continuity(db, 'cli-a', body, store)
    assert enabled == get() and enabled['configured_policy'] == PRESET and enabled['runtime_synced']
    assert enabled['policy_source'] == 'client' and get('cli-b') == other
    new_snap = store.get_current_snapshot()
    assert (snap.version, snap.catalog_rev) == (new_snap.version, new_snap.catalog_rev)
    assert original_budget.started == 7 and original_budget.policy.heartbeat_s == 5
    policy = RequestBudget.for_client('cli-a', snapshot=new_snap).policy
    assert policy.enabled and policy.heartbeat_s == 0 and policy.idle_s == 285
    assert policy.cap('x', 'y') == 20 and policy.cap('x', 'z') == 30
    fresh = SnapshotStore().refresh_snapshot_from_db(db)
    assert RequestBudget.for_client('cli-a', snapshot=fresh).policy == policy
    disabled = api.save_continuity(db, 'cli-a', {'revision': enabled['revision'], 'mode': 'disabled'}, store)
    assert not disabled['effective_enabled'] and disabled['effective_policy']['heartbeat_s'] == 0
    assert RequestBudget.for_client('cli-a', snapshot=store.get_current_snapshot()).policy.cap('x', 'y') == 20
    reset = api.save_continuity(db, 'cli-a', {'revision': disabled['revision'], 'mode': 'inherit'}, store)
    assert reset['effective_policy'] == before['effective_policy'] and reset['revision'] != before['revision']
    assert reset['mode'] == 'inherit' and get('cli-b') == other


@pytest.mark.parametrize('bad', [None, [], {'enabled': True}, {'heartbeat_s': False}, {'max_dispatches': 1.0},
    {'transport_margin_s': -1}, {'header_deadline_s': 0}, {'independent_provider_reserve_s': 600},
    {'idle_s': float('nan')}, {'idle_s': float('inf')}, {'client_idle_timeout_s': 12}, {'max_dispatches': 25},
    {'idle_s': '3'}, {'heartbeat_s': 3, 'header_deadline_s': 3}, {'providers': {}}, {'token': 'secret'}, {'hard_deadline_s': None}])
def test_invalid_replacement_is_atomic(setup, bad):
    api, db, store, get = setup
    old = api.save_continuity(db, 'cli-a', {'revision': get()['revision'], 'mode': 'enabled', 'configured_policy': PRESET}, store)
    with pytest.raises(ValueError) as error:
        api.save_continuity(db, 'cli-a', {'revision': old['revision'], 'mode': 'enabled', 'configured_policy': bad}, store)
    assert 'secret' not in str(error.value) and old == get()


def test_strict_envelope_nullable_timeout_and_clamped_preview(setup):
    api, db, store, get = setup
    for invalid in [{}, {'mode': False}, {'mode': 'enabled'}, {'mode': 'disabled', 'revision': True},
                    {'mode': 'inherit', 'revision': None}, {'mode': 'enabled', 'revision': 'x', 'token': 'private'}]:
        with pytest.raises(ValueError):
            api.save_continuity(db, 'cli-a', invalid, store)
    cfg = dict(client_idle_timeout_s=None, transport_margin_s=0, hard_deadline_s=40, independent_provider_reserve_s=10)
    result = api.save_continuity(db, 'cli-a', {'mode': 'enabled', 'revision': get()['revision'], 'configured_policy': cfg}, store)
    assert result['configured_policy'] == cfg and result['derived_deadlines']['primary_s'] == 30
    assert result['effective_policy']['heartbeat_s'] == 0


def test_concurrent_tabs_and_recreated_client(setup):
    api, db, store, get = setup
    body = {'revision': get()['revision'], 'mode': 'disabled'}
    def write():
        try:
            return api.save_continuity(db, 'cli-a', body, store)['mode']
        except api.RevisionConflict:
            return 'conflict'
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: write(), range(2))) == ['conflict', 'disabled']
    body['revision'] = get()['revision']
    with transaction(db) as tx:
        update_client(tx, 'cli-a', {'enabled': False})
        delete_client(tx, 'cli-a')
        create_client(tx, CLIENT)
    store.refresh_snapshot_from_db(db, force=True)
    assert write() == 'conflict' and get()['mode'] == 'inherit'


def test_reload_failure_reports_actual_state_and_retry(setup):
    api, db, store, get = setup
    class FailedStore:
        def get_current_snapshot(self):
            return store.get_current_snapshot()
        def refresh_snapshot_from_db(self, *args, **kwargs):
            raise RuntimeError('secret')
    stale = api.save_continuity(db, 'cli-a', {'mode': 'disabled', 'revision': get()['revision']}, FailedStore())
    assert stale == get() and not stale['runtime_synced'] and stale['effective_enabled'] and stale['mode'] == 'disabled'
    assert 'secret' not in json.dumps(stale)
    assert stale['effective_revision'] != stale['revision']
    updated = api.save_continuity(db, 'cli-a', {'mode': 'disabled', 'revision': stale['revision']}, store)
    assert updated['runtime_synced'] and not updated['effective_enabled']


def test_stream_preview_and_snapshot_preserve_flat_legacy_profiles(setup, monkeypatch):
    api, db, store, get = setup
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"stream":{"mode":"buffered"}}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    before = get()
    assert before['effective_policy']['stream'] == {'mode': 'buffered'} and before['configured_policy'] == {}
    body = {'mode': 'enabled', 'revision': before['revision'], 'configured_policy': {'stream': {}}}
    with read_transaction(db) as rx:
        assert api.preview_continuity(rx, 'cli-a', body)['effective_policy']['stream'] == {'mode': 'direct'}
        assert get() == before
        with pytest.raises(ValueError):
            api.preview_continuity(rx, 'cli-a', {**body, 'configured_policy': {'stream': None}})
    old = store.get_current_snapshot()
    saved = api.save_continuity(db, 'cli-a', body, store)
    assert saved == get() and saved['runtime_synced'] and saved['configured_policy']['stream'] == {'mode': 'direct'}
    assert RequestBudget.for_client('cli-a', snapshot=old).policy.stream.mode == 'buffered'
    assert RequestBudget.for_client('cli-a', snapshot=store.get_current_snapshot()).policy.stream.mode == 'direct'
    assert api.save_continuity(db, 'cli-a', {'mode': 'inherit', 'revision': saved['revision']}, store)['mode'] == 'inherit'
    flat = api.save_continuity(db, 'cli-a', {'mode': 'enabled', 'revision': get()['revision']}, store)
    assert 'stream' not in flat['effective_policy']


def test_stream_preserved_on_flat_edits_and_disabled_explicitly(setup, monkeypatch):
    api, db, store, get = setup
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    scope = {'mode': 'buffered', 'provider_ids': ['x']}
    def save(mode, **cfg):
        return api.save_continuity(db, 'cli-a', dict(mode=mode, revision=get()['revision'], configured_policy=cfg), store)
    assert save('enabled', stream=scope)['effective_policy']['stream'] == scope
    assert save('enabled', idle_s=30)['configured_policy'] == dict(stream=scope, idle_s=30)
    off = save('disabled')
    assert not off['effective_enabled'] and off['configured_policy'] == {'stream': {'mode': 'direct'}}
    with pytest.raises(ValueError):
        save('disabled', stream=scope)
    assert get() == off


def test_disabling_inherited_stream_cannot_reactivate_legacy_toggle(setup, monkeypatch):
    api, db, store, get = setup
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"stream":{"mode":"buffered"}}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    body = {'mode': 'disabled', 'revision': get()['revision']}
    with read_transaction(db) as rx:
        preview = api.preview_continuity(rx, 'cli-a', body)
    off = api.save_continuity(db, 'cli-a', body, store)
    assert preview['configured_policy'] == off['configured_policy'] == {'stream': {'mode': 'direct'}}
    assert not off['effective_enabled']


def test_admin_caps_cannot_be_changed_by_client(setup):
    api, db, store, get = setup
    old = get()
    with pytest.raises(ValueError, match='NH_SESSION_CONTINUITY'):
        api.save_continuity(db, 'cli-a', dict(mode='enabled', revision=old['revision'], configured_policy={'legs': {'y': 300}}), store)
    assert get() == old
