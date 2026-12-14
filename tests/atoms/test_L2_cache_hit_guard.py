"""Independent cache windows, scoped chain expansion and read-only simulation."""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from app.atoms.L1_persistence.sqlite_tx import open_connection
from app.atoms.L2_domain.cache_hit_guard import CacheHitGuard, record_cache_usage
from app.atoms.L2_domain.chain_expander import expand_template_chain


@pytest.fixture
def guard(tmp_path):
    return CacheHitGuard.bind(tmp_path / 'route.db', 'client', 'template', 'A', ('watch',))


def sample(key, cached, total=100, leg='A'):
    candidate = SimpleNamespace(cache_guard=key)
    selection = SimpleNamespace(candidates=(candidate, candidate))
    record_cache_usage(selection, leg, SimpleNamespace(input_tokens=total, cached_tokens=cached))


@pytest.mark.parametrize('series,limit,reset', [([29] * 5, 30, 8), ([39] * 8, 40, 10)])
def test_threshold_and_consecutive_recovery(guard, series, limit, reset):
    for value in series:
        assert not guard.reason()
        sample(guard, value)
    assert f'<{limit}%' in guard.reason()
    for _ in range(reset - 1):
        sample(guard, 51, leg='fallback')
    sample(guard, 50, leg='fallback')
    for _ in range(reset - 1):
        sample(guard, 51, leg='fallback')
    assert guard.reason()
    sample(guard, 51, leg='fallback')
    assert not guard.reason()
    sample(guard, 0)
    assert not guard.reason()


def test_both_latches_release_independently(guard):
    for value in [40] * 3 + [35] * 4 + [0]:
        sample(guard, value)
    assert '<30%' in guard.reason() and '<40%' in guard.reason()
    for _ in range(8):
        sample(guard, 99, leg='B')
    assert '<30%' not in guard.reason() and '<40%' in guard.reason()
    sample(guard, 99, leg='B')
    assert guard.reason()
    sample(guard, 99, leg='B')
    assert not guard.reason()


def test_strict_boundaries_and_sliding_window(guard):
    for value in [70, 50, 50, 30, 30, 30, 30, 30]:
        sample(guard, value)
    assert not guard.reason()
    sample(guard, 30)
    assert '<40%' in guard.reason() and '<30%' not in guard.reason()


def test_missing_invalid_and_zero_values_and_weighting(guard):
    for c, n in [(None, 1), (0, 0), (False, 1), (-1, 5), (100, 5), (0, True), (0.2, 1)] * 3:
        sample(guard, c, n)
    for _ in range(4):
        sample(guard, 1, 1)
    assert not guard.reason()
    sample(guard, 0, 1000)
    assert '<30%' in guard.reason()


def test_database_connection_matches_file_and_other_scopes_are_independent(guard, tmp_path):
    for _ in range(5):
        sample(guard, 0)
    assert guard.reason()
    conn = open_connection(tmp_path / 'route.db')
    try:
        assert CacheHitGuard.bind(conn, 'client', 'template', 'A', ('watch',)).reason() == guard.reason()
    finally:
        conn.close()
    for name in ('db', 'client', 'template', 'leg', 'hooks'):
        assert not replace(guard, **{name: ('watch2',) if name == 'hooks' else 'other'}).reason()


def test_guard_crosses_subchain_and_is_consumed_once_even_if_disabled():
    child = {'id': 'sub', 'items': [{'type': 'hook', 'hook_type': 'cache_hit_guard', 'id': 'g'}]}
    parent = {'id': 'root', 'items': [
        {'type': 'template', 'template_id': 'sub'},
        {'type': 'hook', 'hook_type': 'set_headers', 'id': 'h', 'headers': {'X': '1'}},
        {'type': 'leg', 'leg_id': 'A', 'enabled': False}, {'type': 'leg', 'leg_id': 'B'},
    ]}
    a, b = expand_template_chain(parent, {'sub': child}).steps
    assert not a.enabled and a.hook_context.cache_guard_ids == ('g',)
    assert b.hook_context.effective_hook_ids == ('h',) and b.hook_context.headers['X'] == '1'
    assert not b.hook_context.cache_guard_ids
