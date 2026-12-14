"""Exercise the real nhctl parser and SQLite store with a simulated daemon."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_client
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_runtime import run_cli

CID = 'cli-demo'
SET = ('--mode', 'enabled', '--policy-json', '{"idle_s":120,"max_dispatches":4}')


@pytest.fixture
def reloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    db = tmp_path / 'continuity.db'
    monkeypatch.setenv('NH_ROUTER_DB', str(db))
    monkeypatch.setenv('NH_ROUTER_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'test-client-continuity-key')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"enabled":false}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.delenv('NH_CLI_DEFAULT_PRINCIPAL', raising=False)
    init_database(db)
    with transaction(db) as tx:
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl', 'Main', 1, 1, 1)")
        create_client(tx, {'id': CID, 'name': 'Demo', 'text_tool_template': 'tpl'})

    calls = []

    def respond(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json={'ok': True})

    original = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kw: original(transport=httpx.MockTransport(respond), **kw))
    return calls


def _run(action: str, *args: str, expected: int = 0, cid: str = CID) -> dict:
    code, result = run_cli(['client', 'continuity', action, cid, *args, '--json'], emit=False)
    assert code == expected, result
    assert result['ok'] is (code == 0)
    assert 'sk-client-' not in str(result) and 'token' not in str(result.get('data'))
    if code:
        assert result['error']['code']
        return result['error']
    assert result['command'] == f'client continuity {action}'
    return result['data']


def test_schema_and_read_only_preview(reloads):
    code, result = run_cli(['--json', 'schema'], emit=False)
    assert code == 0
    sub = result['data']['commands']['subcommands']['client']['subcommands']['continuity']['subcommands']
    assert set(sub) == {'get', 'validate', 'set', 'enable', 'disable', 'reset'}
    saved = _run('get')
    assert saved['mode'] == 'inherit' and saved['effective_enabled'] is False
    assert saved['runtime_synced'] is None and isinstance(saved['revision'], str)
    assert saved['policy_view'] == 'local_projection'
    preview = _run('validate', *SET)
    assert preview['policy_view'] == 'preview'
    assert preview['configured_policy'] == {'idle_s': 120, 'max_dispatches': 4}
    assert preview['effective_policy']['enabled'] is True
    assert preview['derived_deadlines']['idle_s'] == 120
    assert _run('get') == saved
    assert reloads == []


def test_write_preserve_enabled_reset_and_conflict(reloads):
    initial = _run('get')['revision']
    saved = _run('set', *SET, '--revision', initial)
    assert saved['revision'] != initial and saved['persisted'] and saved['daemon_synced']
    assert saved['runtime_synced'] is None and saved['effective_revision'] is None
    assert saved['policy_view'] == 'local_projection' and saved['effective_enabled']
    assert saved['configured_policy'] == {'idle_s': 120, 'max_dispatches': 4}
    _run('reset', '--revision', initial, expected=4)
    assert len(reloads) == 1
    again = _run('enable', '--revision', saved['revision'])
    assert again['configured_policy'] == saved['configured_policy']
    disabled = _run('disable', '--revision', again['revision'])
    assert disabled['mode'] == 'disabled' and not disabled['effective_enabled']
    assert disabled['configured_policy'] == {}
    enabled = _run('enable', '--revision', disabled['revision'])
    assert enabled['mode'] == 'enabled' and enabled['configured_policy'] == {}
    reset = _run('reset', '--revision', enabled['revision'])
    assert reset['mode'] == 'inherit' and not reset['effective_enabled']
    assert _run('get')['revision'] == reset['revision']
    assert len(reloads) == 5
    assert all(r.method == 'POST' and r.url.path == '/api/internal/reload-snapshot' for r in reloads)


def test_bad_input_and_missing_client_never_reload(reloads):
    saved = _run('get')
    _run('get', cid='missing', expected=3)
    _run('set', *SET, expected=2)
    for invalid in ('{', '[]', '{"enabled":true}', '{"idle_s":true}', '{"idle_s":NaN}', '{"idle_s":20,"idle_s":50}'):
        _run('set', '--revision', saved['revision'], '--mode', 'enabled', '--policy-json', invalid, expected=2)
    assert _run('get') == saved
    assert reloads == []


def test_rbac(reloads, monkeypatch):
    monkeypatch.setenv('NH_CLI_DEFAULT_PRINCIPAL', 'external_agent')
    rev = _run('get')['revision']
    _run('validate', *SET, '--revision', rev)
    for action in ('enable', 'disable', 'reset'):
        _run(action, '--revision', rev, expected=5)
    _run('set', *SET, '--revision', rev, expected=5)
    monkeypatch.setenv('NH_CLI_DEFAULT_PRINCIPAL', 'proxy_client')
    _run('get', expected=5)
    _run('validate', *SET, expected=5)
    assert reloads == []


def test_offline_is_persisted_but_effective_runtime_is_unknown(reloads, monkeypatch):
    def offline(**kwargs):
        raise httpx.ConnectError('offline')

    monkeypatch.setattr(httpx, 'Client', offline)
    result = _run('enable', '--revision', _run('get')['revision'])
    assert result['persisted'] and result['daemon_status'] == 'offline'
    assert result['daemon_synced'] is False and result['runtime_synced'] is False
    assert result['policy_view'] == 'unknown'
    assert result['effective_streams'] is None and _run('get')['effective_streams'] == []
    for key in ('effective_policy', 'effective_enabled', 'effective_revision', 'derived_deadlines', 'policy_source'):
        assert result[key] is None
    assert _run('get')['mode'] == 'enabled'


def test_legacy_schema_read_is_non_mutating_and_write_migrates(reloads, tmp_path):
    db = tmp_path / 'continuity.db'
    with transaction(db) as tx:
        tx.execute('ALTER TABLE clients DROP COLUMN continuity_revision')
        tx.execute('ALTER TABLE clients DROP COLUMN continuity_override_json')
    err = _run('get', expected=4)
    assert err['code'] == 'MIGRATION_REQUIRED' and 'nhctl client list' in err['message']
    _run('validate', *SET, expected=4)
    with transaction(db) as tx:
        assert 'continuity_revision' not in {r[1] for r in tx.execute('PRAGMA table_info(clients)')}
    err = _run('enable', '--revision', 'obsolete', expected=4)
    assert err['code'] == 'CONFLICT'
    assert not reloads
    migrated = _run('get')
    assert migrated['mode'] == 'inherit'
    _run('set', *SET, '--revision', migrated['revision'])
    assert len(reloads) == 1


def test_stream_preview_set_restore_and_stale_rollback(reloads):
    initial = _run('get')
    cfg = {'stream': {'mode': 'buffered', 'provider_ids': ['x']}, 'max_dispatches': 3}
    args = ['--mode', 'enabled', '--policy-json', json.dumps(cfg), '--revision', initial['revision']]
    preview = _run('validate', *args)
    assert preview['configured_policy'] == cfg and not reloads and _run('get') == initial
    saved = _run('set', *args)
    assert _run('get')['effective_policy']['stream'] == cfg['stream']
    receipt = json.dumps(saved['rollback'])
    restore = ['--restore-json', receipt, '--revision', saved['revision']]
    assert _run('validate', *restore)['mode'] == 'inherit' and len(reloads) == 1
    _run('set', *args, expected=4)
    _run('set', '--restore-json', receipt, '--revision', saved['revision'], cid='other', expected=4)
    restored = _run('set', *restore)
    assert restored['mode'] == 'inherit' and restored['effective_policy'] == initial['effective_policy']
    _run('set', '--restore-json', receipt, '--revision', restored['revision'], expected=4)
    assert len(reloads) == 2


def test_migration_does_not_enable_or_reload_inherited_client(reloads):
    initial = _run('get')
    plan = _run('validate', '--migrate-stream')
    args = ['--migrate-stream', '--revision', initial['revision']]
    _run('set', *args, expected=2)
    result = _run('set', *args, '--catalog-revision', str(plan['catalog_revision']))
    assert result['decision'] == 'keep_legacy' and not result['changed']
    assert _run('get') == initial and not reloads


def test_stream_strict_input_and_permissions(reloads, monkeypatch):
    rev = _run('get')['revision']
    for raw in ('{"stream":{"mode":"buffered","provider_ids":[]}}', '{"stream":{"mode":"direct","mode":"buffered"}}'):
        _run('set', '--mode', 'enabled', '--revision', rev, '--policy-json', raw, expected=2)
    _run('validate', '--migrate-stream', '--policy-json', '{}', expected=2)
    _run('validate', '--mode', 'disabled', '--migrate-stream', expected=2)
    monkeypatch.setenv('NH_CLI_DEFAULT_PRINCIPAL', 'external_agent')
    _run('set', '--migrate-stream', '--revision', rev, '--catalog-revision', '0', expected=5)
    assert _run('get')['revision'] == rev and not reloads
