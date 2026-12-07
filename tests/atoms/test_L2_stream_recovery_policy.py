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
