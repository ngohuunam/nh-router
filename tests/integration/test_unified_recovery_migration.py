"""P03: compare 0.8.1 reads with an unpersisted client stream scope, one eligible route at a time."""
import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from math import isfinite
from types import SimpleNamespace

import pytest

from app.atoms.L2_domain.client_continuity import continuity_summaries, get_continuity, preview_continuity
from app.atoms.L2_domain.continuity_policy import parse_policy
from app.atoms.L2_domain.error_script_engine import (
    ErrorScriptCursor, PRESET_SCRIPTS, classify_upstream_failure, step_error_script,
)
from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy, parse_stream_recovery_policies
from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
from app.config import get_settings


@pytest.fixture
def clients(monkeypatch):
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.setenv('NH_SESSION_CONTINUITY', json.dumps({
        'default': {'enabled': False},
        'clients': {'inherited': {'enabled': True, 'first_content_deadline_s': 240, 'heartbeat_s': 5},
                    'off': {'enabled': True, 'heartbeat_s': 10}},
        'providers': {'XING': 200}, 'legs': {'XING-8': 180},
    }))
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.execute('CREATE TABLE clients(id TEXT PRIMARY KEY, continuity_override_json TEXT, '
                     'continuity_revision TEXT DEFAULT (lower(hex(randomblob(16)))) )')
        conn.executemany('INSERT INTO clients(id, continuity_override_json) VALUES (?, ?)', [
            ('custom', json.dumps({'enabled': True, 'client_idle_timeout_s': 300, 'max_dispatches': 4})),
            ('off', '{"enabled":false}'), ('inherited', None), ('default', None),
        ])
        conn.execute('PRAGMA query_only = ON')
        yield conn


@pytest.fixture
def providers():
    return {'XING': ('XING-8', {'buffered_stream_recovery': True}),
            'FAN': ('FAN-5', {'buffered_stream_recovery': False}), 'td': ('td-2', {})}


def _credential_decision(leg, legacy_budget):
    """Compare the first script decision with two usable synthetic keys. Never apply mutations."""
    body = '{"error":{"code":"USER_INACTIVE"}}'
    failure = classify_upstream_failure(status_code=401, body_text=body)
    script = PRESET_SCRIPTS['standard']
    if legacy_budget is not None:
        failure, script = legacy_budget.failure_policy(failure, script, lid=leg, cid='a', st=401, message=body, exc=None)
    cursor = ErrorScriptCursor(leg, 'a', 1, ('a',))
    return step_error_script(cursor, failure, script, available_keys=('a', 'b'), body_text=body).directive


def _describe(view, candidate, caps, admin, stream, scope=None):
    # None reads the real legacy configuration. An explicit tuple probes only the proposed scope.
    options = ExecutionOptions(stream_recovery_policies=scope)
    selection = SimpleNamespace(candidates=(candidate,))
    budget = resolve_stream_recovery(options, view['client_id'], selection, enabled=stream)
    profile = view['effective_policy']
    first = view['derived_deadlines']['first_s'] if view['effective_enabled'] else None
    dispatches = profile['max_dispatches']
    # An unmatched provider stays direct by default. An empty tuple explicitly selects direct.
    source = 'client_scope' if scope == () or (scope is not None and budget is not None) else 'default'
    legacy = budget if scope is None else None
    if legacy is not None:
        policy = legacy.policy
        source = f'env:{policy.name}' if policy in admin else 'provider_toggle'
        first = min(first, policy.max_duration_s) if first is not None else policy.max_duration_s
        dispatches = min(dispatches, 1 + policy.max_retries)
    # Project only the shared first-content and dispatch limits for the new profile.
    # Its byte ceiling stays in force. Actual timekeeping and execution belong to P04–P07.
    leg = candidate.leg['id']
    cap = caps.cap(candidate.provider['id'], leg)
    return dict(mode=view['mode'], enabled=view['effective_enabled'], profile_source=view['policy_source'], heartbeat_s=profile['heartbeat_s'],
                stream='buffered' if budget else ('direct' if stream else 'json'), stream_source=source if stream else 'json',
                first_s=first, attempt_cap_s=cap if isfinite(cap) else None, max_dispatches=dispatches,
                max_bytes=budget.policy.max_bytes if budget else None, user_inactive=_credential_decision(leg, legacy))


def _preview(conn, cid, providers, *, target='auto', stream=True):
    """Keep the stream scope in memory, outside the 0.8.1 persistence schema."""
    settings = get_settings()
    caps = parse_policy(settings.session_continuity_json, cid)
    admin = parse_stream_recovery_policies(settings.stream_recovery_policies_json)
    saved = get_continuity(conn, cid)
    body = {key: saved[key] for key in ('mode', 'configured_policy', 'revision')}
    flagged = tuple(pid for pid, (_, extra) in providers.items() if extra.get('buffered_stream_recovery') is True)
    scope = None
    decision = 'keep_legacy'
    # A client-wide replacement cannot silently discard an operator rule on another leg.
    retained = [rule.name for rule in admin if not rule.client_ids or cid in rule.client_ids]
    if retained:
        decision = 'keep_admin'
    elif target in ('direct', 'disabled'):
        if target == 'disabled':
            body.update(mode='disabled', configured_policy={})
        decision, scope = target, ()
    elif saved['mode'] == 'enabled' and flagged:
        decision = 'convert'
        scope = (StreamRecoveryPolicy('projection', client_ids=(cid,), provider_ids=flagged),)
    draft = preview_continuity(conn, cid, body)
    rows = {}
    for pid, (leg, extra) in providers.items():
        candidate = SimpleNamespace(leg={'id': leg}, provider={'id': pid, 'extra': extra},
                                    credentials=('a', 'b'), gate=SimpleNamespace(allowed=True))
        rows[pid] = dict(decision=decision, leg_id=leg, retained_rules=retained,
                         before=_describe(saved, candidate, caps, admin, stream),
                         after=_describe(draft, candidate, caps, admin, stream, scope))
    return rows


@pytest.mark.parametrize('duration', [None, 120])
def test_migration_report_preserves_legacy_off_and_inheritance(clients, providers, duration):
    if duration is not None:
        providers['XING'][1]['buffered_stream_max_duration_s'] = duration
    original = deepcopy(providers)
    saved = {cid: get_continuity(clients, cid) for cid in continuity_summaries(clients)}
    report = {cid: _preview(clients, cid, providers) for cid in saved}
    print(json.dumps(report, allow_nan=False, sort_keys=True))
    assert providers == original
    assert {cid: get_continuity(clients, cid) for cid in saved} == saved
    assert set(report) == {'custom', 'off', 'inherited', 'default'}
    for cid, rows in report.items():
        assert rows.keys() == providers.keys()
        for pid, row in rows.items():
            before, after = row['before'], row['after']
            assert before['mode'] == after['mode'] == saved[cid]['mode']
            assert before['enabled'] is after['enabled'] is (cid in ('custom', 'inherited'))
            assert before['profile_source'] == after['profile_source'] == saved[cid]['policy_source']
            assert before['heartbeat_s'] == after['heartbeat_s'] == (5 if cid == 'inherited' else 0)
            if cid != 'custom':
                assert row['decision'] == 'keep_legacy' and before == after
            if pid != 'XING':
                assert before == after and after['stream'] == 'direct' and after['max_bytes'] is None
                continue
            assert before['stream'] == after['stream'] == 'buffered'
            assert before['stream_source'] == 'provider_toggle'
            assert (before['first_s'], before['max_dispatches'], before['user_inactive']) == (duration or 240, 2, 'stop')
            assert before['attempt_cap_s'] == after['attempt_cap_s'] == 180
            assert before['max_bytes'] == after['max_bytes'] == 256 * 1024 * 1024
    converted = report['custom']['XING']['after']
    assert converted['stream_source'] == 'client_scope'
    assert (converted['first_s'], converted['max_dispatches'], converted['user_inactive']) == (285, 4, 'next_key')


@pytest.mark.parametrize('cid, target', [('custom', 'direct'), ('custom', 'disabled'), ('off', 'disabled')])
def test_explicit_new_profile_overrides_toggle(clients, providers, cid, target):
    rows = _preview(clients, cid, providers, target=target)
    assert rows['XING']['before']['stream'] == 'buffered'
    for row in rows.values():
        assert row['after']['stream'] == 'direct'
        assert row['after']['stream_source'] == 'client_scope'
        assert row['after']['enabled'] is (target != 'disabled')
    assert rows['XING']['after']['attempt_cap_s'] == 180
    assert _preview(clients, cid, providers)['XING']['before'] == rows['XING']['before']


@pytest.mark.parametrize('scope', [{'leg_ids': ['XING-8']}, {'client_ids': ['custom']},
                                   {'provider_ids': ['XING']}, {'global': True}])
def test_legacy_admin_policy_keeps_exact_limits_and_source(clients, providers, monkeypatch, scope):
    rule = dict(scope, name='operator', max_duration_s=45, max_retries=0, max_bytes=4096)
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', json.dumps([rule]))
    rows = _preview(clients, 'custom', providers)
    for pid, row in rows.items():
        assert row['decision'] == 'keep_admin' and row['before'] == row['after']
        assert row['retained_rules'] == ['operator']
        after = row['after']
        if pid == 'XING' or 'client_ids' in scope or 'global' in scope:
            assert after['stream_source'] == 'env:operator'
            assert (after['first_s'], after['max_dispatches'], after['max_bytes']) == (45, 1, 4096)
        else:
            assert after['stream'] == 'direct'


def test_no_scope_never_becomes_global_and_json_stays_unbuffered(clients, providers, monkeypatch):
    rows = _preview(clients, 'custom', providers, stream=False)
    assert all(row['before']['stream'] == row['after']['stream'] == 'json' for row in rows.values())
    providers['XING'][1]['buffered_stream_recovery'] = 1
    rows = _preview(clients, 'custom', providers)
    assert all(row['before']['stream'] == row['after']['stream'] == 'direct' for row in rows.values())
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    providers['td'][1]['buffered_stream_recovery'] = True
    system = _preview(clients, 'default', providers)['td']
    assert system['before'] == system['after'] and system['after']['profile_source'] == 'system'
    assert not system['after']['enabled'] and system['after']['stream'] == 'buffered'
    rows = _preview(clients, 'custom', providers)
    assert {pid for pid, row in rows.items() if row['after']['stream'] == 'buffered'} == {'td'}
