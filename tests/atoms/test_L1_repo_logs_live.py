"""Frozen v1 live snapshots reuse historical log read models."""
import asyncio
import json
import pytest
from pathlib import Path

from app.atoms.L1_persistence.repo_logs_live import build_live_logged_event
from app.atoms.L1_persistence.repo_logs_query import get_request_detail, query_turn_logs
from app.atoms.L1_persistence.repo_logs_sessions import query_session_logs
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.stream_log_flusher import ShieldedLogFlusher

ROOT = Path(__file__).resolve().parents[2]


def test_frozen_schema_fixture_and_api_parity(tmp_path):
    db = tmp_path / 'live.db'
    init_database(db)
    with transaction(db) as conn:
        pk = record_request_log(conn, {'request_id': 'r1', 'session_id': 's1', 'turn_id': 't1',
                                      'timestamp': 10, 'input_tokens': 100, 'cached_tokens': 75,
                                      'output_tokens': 20, 'user_prompt': 'NEVER_SEND', 'client_label': 'tinysecret'})
    data = build_live_logged_event(db, pk, known_secrets=('tinysecret',))['data']
    schema = json.loads((ROOT / 'docs/design/flying-logs-schema-v1.json').read_text())
    fixture = json.loads((ROOT / 'tests/fixtures/flying-logs/request-logged-v1.json').read_text())['data']
    assert set(data) == set(schema['properties']) == set(fixture)
    for key in ('request', 'prompt', 'session'):
        assert set(data[key]) == set(schema['$defs'][key]['properties']) == set(fixture[key])
        assert data[key]['revision'] == pk
        assert data[key]['primary_limit'] is None
    assert 'tinysecret' not in json.dumps(data)
    assert 'NEVER_SEND' not in json.dumps(data)
    with read_transaction(db) as conn:
        rows = [get_request_detail(conn, 'r1'), query_turn_logs(conn)['items'][0], query_session_logs(conn)['items'][0]]
    for key, row in zip(('request', 'prompt', 'session'), rows):
        for field in ('input_tokens', 'output_tokens', 'total_tokens', 'cache_pct', 'limit_usage', 'cost_vnd'):
            assert data[key][field] == row[field]


def test_sync_callback_only_after_commit_and_no_callback_without_persistence(tmp_path):
    db = tmp_path / 'sync.db'
    init_database(db)
    seen = []
    def callback(ev):
        with read_transaction(db) as conn:
            assert get_request_detail(conn, ev['data']['request_id']) is not None
        seen.append(ev)
    asyncio.run(ShieldedLogFlusher(db, {'request_id': 'sync'}, on_request_logged=callback).flush_once())
    assert seen[0]['data']['schema_version'] == 1
    asyncio.run(ShieldedLogFlusher(None, {'request_id': 'none'}, on_request_logged=callback).flush_once())
    assert len(seen) == 1


def test_uncommitted_connection_never_publishes(tmp_path):
    db = tmp_path / 'outer.db'
    init_database(db)
    seen = []
    with transaction(db) as conn:
        asyncio.run(ShieldedLogFlusher(conn, {'request_id': 'outer'}, on_request_logged=seen.append).flush_once())
        assert seen == []


@pytest.mark.parametrize('scope', ['turn', 'session'])
@pytest.mark.parametrize('case', ['success', 'failed', 'fallback', 'reactive', 'prior'])
def test_all_limit_counters_match_api_and_leg_primary(tmp_path, monkeypatch, scope, case):
    from test_L1_repo_logs_limit_usage import _seed_base
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'unit-live-key')
    db = tmp_path / 'limits.db'
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, p_lim=(8, 10, 'session'), l_lim=(3, 5, scope), c_lim=(4, 6, 'turn'))
        base = {'session_id': 's1', 'turn_id': 't1', 'provider_id': 'prov-x', 'leg_id': 'X-1',
                'key_fingerprint': meta['fp'], 'timestamp': 10, 'status_code': 200,
                'session_source': 'header', 'turn_source': 'header', 'model_id': 'gpt-test'}
        record_request_log(conn, {**base, 'request_id': 'history'})
        current = {**base, 'request_id': 'current', 'timestamp': 20}
        if case == 'failed':
            current.update(status_code=502, outcome_category='final_error', final_error_class='5xx')
        elif case == 'fallback':
            current.update(session_source='fallback', turn_source='fallback')
        elif case == 'reactive':
            current.update(status_code=400, final_error_class='turn_limit', outcome_category='gate_blocked_all')
        elif case == 'prior':
            current['prior_session_turns'] = 7
        pk = record_request_log(conn, current)
    data = build_live_logged_event(db, pk)['data']
    with read_transaction(db) as conn:
        rows = [get_request_detail(conn, 'current'), query_turn_logs(conn)['items'][0], query_session_logs(conn)['items'][0]]
    for key, row in zip(('request', 'prompt', 'session'), rows):
        assert data[key]['limit_usage'] == row['limit_usage']
        assert data[key]['primary_limit'] in row['limit_usage'] if row['limit_usage'] else data[key]['primary_limit'] is None
    if case == 'fallback':
        assert data['request']['limit_usage'] == []
        return
    assert data['request']['primary_limit']['level'] == 'leg'
    assert data['request']['primary_limit']['allow'] == 3
    assert data['request']['primary_limit']['max'] == 5
    assert data['request']['primary_limit']['scope'] == scope
    assert data['session']['request_count'] == 2


def test_group_commit_out_of_order_timestamps_and_per_request_secret(tmp_path):
    from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter
    db = tmp_path / 'batch.db'
    init_database(db)
    seen = []
    def callback(ev):
        with read_transaction(db) as conn:
            assert get_request_detail(conn, ev['data']['request_id']) is not None
        seen.append(ev['data'])
    async def run():
        writer = AsyncSqliteLogWriter(db, batch_size=64)
        await writer.start()
        for i, ts in enumerate((30, 10, 20)):
            writer.enqueue_request_bundle({'request_id': f'b{i}', 'session_id': 's', 'turn_id': 't',
                                           'timestamp': ts, 'client_label': 'tinysecret', 'input_tokens': 10},
                                          known_secrets=('tinysecret',), on_request_logged=callback)
        await writer.flush_and_close()
    asyncio.run(run())
    assert len(seen) == 3
    assert 'tinysecret' not in json.dumps(seen)
    assert [d['request']['timestamp'] for d in seen] == [30, 10, 20]
    assert all(d['prompt']['revision'] == 3 and d['prompt']['request_count'] == 3 for d in seen)
    # Reverse delivery cannot replace newer aggregates using backend revisions.
    older = seen[-1]
    with transaction(db) as conn:
        pk = record_request_log(conn, {'request_id': 'new', 'session_id': 's', 'turn_id': 't', 'timestamp': 5})
    newer = build_live_logged_event(db, pk)['data']
    assert older['session']['revision'] == seen[0]['session']['revision'] == 3
    assert newer['session']['revision'] == older['session']['revision'] + 1
    assert older['session']['request_count'] == 3
    assert newer['session']['request_count'] == 4 and newer['session']['last_at'] == 30


def test_historical_metadata_secrets_never_reappear_in_later_groups(tmp_path):
    db = tmp_path / 'old-secret.db'
    init_database(db)
    secret = 'zz-old-private-key-value'
    with transaction(db) as conn:
        record_request_log(conn, {'request_id': 'old', 'session_id': 's', 'turn_id': 't',
                                 'client_label': secret, 'model_id': secret, 'leg_id': 'old-leg'}, known_secrets=(secret,))
        pk = record_request_log(conn, {'request_id': 'later', 'session_id': 's', 'turn_id': 't',
                                      'client_label': 'a-clean', 'model_id': 'clean', 'leg_id': 'clean'})
    assert secret not in json.dumps(build_live_logged_event(db, pk))


def test_failed_batch_only_notifies_committed_items(tmp_path):
    from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter
    db = tmp_path / 'retry.db'
    init_database(db)
    seen = []
    async def run():
        writer = AsyncSqliteLogWriter(db)
        await writer.start()
        writer.enqueue_request_bundle({'request_id': ''}, on_request_logged=seen.append)
        writer.enqueue_request_bundle({'request_id': 'valid'}, on_request_logged=seen.append)
        result = await writer.flush_and_close()
        assert result == {'flushed': 1, 'dropped': 1}
    asyncio.run(run())
    assert len(seen) == 1 and seen[0]['data']['request_id'] == 'valid'


@pytest.mark.parametrize('sid,tid', [('sess,a', 'turn,a'), ('sess', 'turn,a'), ('sess,a', 'turn')])
@pytest.mark.parametrize('decoy', [False, True])
def test_comma_identity_snapshot_uses_exact_group(tmp_path, monkeypatch, sid, tid, decoy):
    from test_L1_repo_logs_limit_usage import _seed_base
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'unit-live-key')
    db = tmp_path / 'comma.db'
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, p_lim=(8, 10, 'session'), l_lim=(3, 5, 'turn'), c_lim=(4, 6, 'turn'))
        base = {'provider_id': 'prov-x', 'leg_id': 'X-1', 'key_fingerprint': meta['fp'],
                'session_source': 'header', 'turn_source': 'header', 'status_code': 200}
        if decoy:
            record_request_log(conn, {**base, 'request_id': 'decoy', 'session_id': 'sess', 'turn_id': 'turn',
                                     'input_tokens': 777, 'cost_vnd': 999})
        pk = record_request_log(conn, {**base, 'request_id': 'comma', 'session_id': sid, 'turn_id': tid,
                                      'input_tokens': 5, 'cached_tokens': 3, 'cost_vnd': 7})
    data = build_live_logged_event(db, pk)['data']
    for key in ('request', 'prompt', 'session'):
        assert data[key] is not None
        assert data[key]['session_id'] == sid
        if key != 'session':
            assert data[key]['turn_id'] == tid
    assert data['prompt']['input_tokens'] == 5
    assert data['prompt']['cost_vnd'] == 7
    assert next(e for e in data['prompt']['limit_usage'] if e['level'] == 'leg')['used'] == 1
    assert data['session']['input_tokens'] == (782 if decoy and sid == 'sess' else 5)
    # Public CSV filters retain their established multi-value meaning.
    with read_transaction(db) as conn:
        public = query_turn_logs(conn, session_id=sid, turn_id=tid)['items']
    assert all(',' not in r['session_id'] and ',' not in r['turn_id'] for r in public)


def test_live_regex_like_correlation_ids_remain_distinct(tmp_path):
    db = tmp_path / 'wire-identity.db'
    init_database(db)
    pks = []
    with transaction(db) as conn:
        for i in (11111111, 22222222):
            pks.append(record_request_log(conn, {'request_id': f'sk-request-{i}', 'trace_id': f'sk-trace-{i}',
                                                'session_id': f'sk-session-{i}', 'turn_id': f'sk-turn-{i}',
                                                'client_label': 'sk-metadata-11111111'}))
    for i, pk in zip((11111111, 22222222), pks):
        data = build_live_logged_event(db, pk)['data']
        assert data['request_id'] == data['request']['request_id'] == f'sk-request-{i}'
        assert data['trace_id'] == data['request']['trace_id'] == f'sk-trace-{i}'
        for key in ('request', 'prompt', 'session'):
            assert data[key]['session_id'] == f'sk-session-{i}'
        assert 'sk-metadata-11111111' not in json.dumps(data)


def test_batch_builder_reuses_group_reads_and_keeps_individual_redaction(tmp_path, monkeypatch):
    import app.atoms.L1_persistence.repo_logs_live.atom as live
    db = tmp_path / 'cached-batch.db'
    init_database(db)
    with transaction(db) as conn:
        pks = [record_request_log(conn, {'request_id': f'cache-{i}', 'session_id': 's', 'turn_id': 't',
                                        'client_label': 'private-label', 'input_tokens': 2}) for i in range(4)]
    calls = {'session': 0, 'prompt': 0}
    def tracked(name, original):
        def call(*args, **kwargs):
            calls[name] += 1
            return original(*args, **kwargs)
        return call
    monkeypatch.setattr(live, 'query_session_logs', tracked('session', live.query_session_logs))
    monkeypatch.setattr(live, 'query_turn_logs', tracked('prompt', live.query_turn_logs))
    events = live.build_live_logged_events(db, [(pk, ('private-label',) if i == 0 else ()) for i, pk in enumerate(pks)])
    assert calls == {'session': 1, 'prompt': 1}
    assert [e['data']['id'] for e in events] == pks
    assert all(e['data']['session']['revision'] == 4 and e['data']['session']['request_count'] == 4 for e in events)
    assert 'private-label' not in json.dumps(events[0])
    assert events[1]['data']['request']['client_label'] == 'private-label'


def test_valid_catalog_identity_preserves_hydration_and_live_targets(tmp_path, monkeypatch):
    from test_L1_repo_logs_limit_usage import _seed_base
    from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageStore
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'unit-live-key')
    db = tmp_path / 'catalog-identity.db'
    init_database(db)
    pid, lid, cid = 'sk-provider-11111111', 'sk-leg-11111111', 'sk-client-11111111'
    secret = 'sk-display-secret-11111111'
    with transaction(db) as conn:
        meta = _seed_base(conn, prov_id=pid, leg_id=lid, prov_name=secret,
                          p_lim=(8, 10, 'session'), l_lim=(3, 5, 'turn'))
        pk = record_request_log(conn, {'request_id': 'catalog-identity', 'session_id': 's', 'turn_id': 't',
                                      'session_source': 'header', 'turn_source': 'header', 'provider_id': pid,
                                      'leg_id': lid, 'client_id': cid, 'client_label': secret, 'model_id': secret,
                                      'key_fingerprint': meta['fp'], 'final_error_message': secret,
                                      'template_id': 'sk-template-11111111'},
                                attempts=[{'leg_id': lid, 'provider_id': pid}])
        assert conn.execute('SELECT template_id FROM request_logs WHERE id=?', (pk,)).fetchone()[0] == 'sk-template-11111111'
        assert tuple(conn.execute('SELECT leg_id,provider_id FROM request_attempts WHERE request_log_id=?', (pk,)).fetchone()) == (lid, pid)
    usage = TurnUsageStore().get_turn_usage(db, 's', 't', 'header', 'header')
    assert usage.leg_used(lid) == 1
    assert usage.provider_used(pid) == 1
    assert usage.leg_used(lid, scope='session') == 1
    data = build_live_logged_event(db, pk)['data']
    for key in ('provider_id', 'leg_id', 'client_id'):
        assert data[key] == data['request'][key] == {'provider_id': pid, 'leg_id': lid, 'client_id': cid}[key]
    for key in ('request', 'prompt', 'session'):
        assert data[key]['client_id'] == cid
        limits = data[key]['limit_usage']
        assert {(e['level'], e['target_id']) for e in limits} == {('leg', lid), ('provider', pid)}
        assert all(e['used'] == 1 for e in limits)
        if key != 'request':
            assert data[key]['providers'] == [pid]
            assert data[key]['legs'] == [lid]
    assert data['request']['primary_limit']['target_id'] == lid
    assert secret not in json.dumps(data)
