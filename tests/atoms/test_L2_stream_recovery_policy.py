import json

import pytest

from app.atoms.L2_domain.stream_recovery_policy import (
    StreamRecoveryPolicy, parse_stream_recovery_policies, select_stream_recovery_policy,
)


def test_default_live_and_selective_and_match():
    assert parse_stream_recovery_policies('[]') == ()
    p = StreamRecoveryPolicy('test', client_ids=('c1',), leg_ids=('l1',))
    assert select_stream_recovery_policy((p,), client_id='c1', leg_id='l1') == p
    assert select_stream_recovery_policy((p,), client_id='c2', leg_id='l1') is None
    assert select_stream_recovery_policy((p,), client_id='c1', leg_id='l2') is None
    assert parse_stream_recovery_policies('[{"name":"test","client_ids":["c1"]}]')[0].name == 'test'


def test_wire_byte_default_allows_long_streams_and_preserves_explicit_caps():
    default, explicit = parse_stream_recovery_policies(json.dumps([
        {'name': 'default', 'client_ids': ['c1']},
        {'name': 'explicit', 'client_ids': ['c2'], 'max_bytes': 4096},
    ]))
    assert default.max_bytes == 256 * 1024 * 1024
    assert explicit.max_bytes == 4096


@pytest.mark.parametrize('patch', [
    {'name': ''}, {'client_ids': []}, {'client_ids': ['*']}, {'client_ids': 'c1'},
    {'max_bytes': True}, {'max_bytes': 0}, {'max_bytes': 1.2}, {'max_bytes': 268435457},
    {'max_duration_s': float('nan')}, {'max_duration_s': 0}, {'max_duration_s': 3601},
    {'max_retries': True}, {'max_retries': -1}, {'max_retries': 5}, {'extra': 1},
])
def test_invalid_policy_rejected(patch):
    data = {'name': 'test', 'client_ids': ['c1']} | patch
    with pytest.raises(ValueError):
        parse_stream_recovery_policies(json.dumps([data]))


def test_duplicate_and_non_list_rejected():
    with pytest.raises(ValueError):
        parse_stream_recovery_policies('[{"name":"x","leg_ids":["l"]},{"name":"x","leg_ids":["l"]}]')
    with pytest.raises(ValueError):
        parse_stream_recovery_policies('{}')


def test_global_default_scoped_provider_and_exact_conjunction():
    policies = parse_stream_recovery_policies(json.dumps([
        {'name': 'fallback', 'global': True},
        {'name': 'scope', 'client_ids': ['c'], 'provider_ids': ['p'], 'leg_ids': ['l']},
        {'name': 'provider', 'provider_ids': ['p']},
    ]))
    for client, provider, leg, name in [('c', 'p', 'l', 'scope'), ('x', 'p', 'l', 'provider'),
                                         ('c', 'p', 'x', 'provider'), ('c', 'p1', 'l', 'fallback')]:
        assert select_stream_recovery_policy(policies, client_id=client, provider_id=provider, leg_id=leg).name == name


def test_scope_matching_is_pure_and_scoped_policy_precedes_global():
    raw = json.dumps([
        {'name': 'global', 'global': True},
        {'name': 'provider', 'provider_ids': ['provider-a']},
        {'name': 'client-leg', 'client_ids': ['client-a'], 'leg_ids': ['leg-a']},
    ])
    policies = parse_stream_recovery_policies(raw)

    assert select_stream_recovery_policy(
        policies, client_id='client-a', provider_id='provider-a', leg_id='leg-a'
    ).name == 'provider'
    assert select_stream_recovery_policy(
        policies, client_id='client-a', provider_id='provider-b', leg_id='leg-a'
    ).name == 'client-leg'
    assert select_stream_recovery_policy(
        policies, client_id='client-b', provider_id='provider-b', leg_id='leg-b'
    ).name == 'global'
    assert [policy.name for policy in policies] == ['global', 'provider', 'client-leg']
    assert json.loads(raw)[0]['name'] == 'global'


@pytest.mark.parametrize('value', [
    [{'global': 1}], [{'global': False}], [{'global': True, 'client_ids': ['c']}],
    [{'global': True}, {'global': True}], [{'provider_ids': ['*']}], [{'provider_ids': ['a', 'a']}],
])
def test_reject_ambiguous_or_unscoped_policies(value):
    with pytest.raises(ValueError):
        parse_stream_recovery_policies(json.dumps([dict(p, name=f'p{i}') for i, p in enumerate(value)]))
