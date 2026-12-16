import pytest

from app.atoms.L2_domain.continuity_policy import resolve_policy
from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy

ROUTES = [('x', 'l', 240), ('z', None, None)]


def test_provider_notice_is_response_only():
    from app.atoms.L2_domain.stream_migration import provider_stream_notice
    assert provider_stream_notice({'extra': {}}) == {'extra': {}}
    for extra in ({'buffered_stream_recovery': False}, {'buffered_stream_max_duration_s': 45}):
        provider = {'extra': extra}
        assert 'nhctl client continuity' in provider_stream_notice(provider)['legacy_stream_warning']
        assert provider == {'extra': extra}


def test_effective_routes_match_preview_including_legacy_and_admin():
    from app.atoms.L2_domain.stream_migration import compare_streams, effective_streams
    rules = (StreamRecoveryPolicy('op', provider_ids=('z',), max_retries=0),)
    old = resolve_policy('{}', 'c')[0]
    new = resolve_policy('{}', 'c', {'enabled': True, 'stream': {}})[0]
    preview = compare_streams('c', ROUTES, rules, old, new)
    for key, policy in [('before', old), ('after', new)]:
        assert effective_streams('c', ROUTES, rules, policy) == [
            dict(provider_id=r['provider_id'], leg_id=r['leg_id'], **r[key]) for r in preview]


@pytest.mark.parametrize('override', [None, {'enabled': False}, {'enabled': True, 'stream': {'mode': 'direct'}}])
def test_migration_preserves_nonlegacy_or_inactive(override):
    from app.atoms.L2_domain.stream_migration import plan_migration
    assert plan_migration(override, ROUTES, ())[0] == override


def test_migration_deduplicates_and_never_expands_to_all():
    from app.atoms.L2_domain.stream_migration import plan_migration
    old = {'enabled': True, 'max_dispatches': 4}
    new, decision = plan_migration(old, [*ROUTES, ('x', 'other', 240)], ())
    assert decision == 'convert' and new == {**old, 'stream': {'mode': 'buffered', 'provider_ids': ['x']}}
    assert 'stream' not in old
    assert plan_migration(old, ROUTES[1:], ()) == (old, 'keep_legacy')
    assert plan_migration(new, ROUTES, ()) == (new, 'already_migrated')


def test_admin_limits_precede_profile_and_toggle():
    from app.atoms.L2_domain.stream_migration import compare_streams, plan_migration
    rules = (StreamRecoveryPolicy('operator', leg_ids=('l',), max_duration_s=45, max_retries=0, max_bytes=4096),)
    old = {'enabled': True}
    assert plan_migration(old, ROUTES, rules) == (old, 'keep_admin')
    policy, _ = resolve_policy('{"providers":{"x":90},"legs":{"l":60}}', 'c', old)
    view = compare_streams('c', ROUTES, rules, policy, policy)[0]
    assert view['before'] == view['after']
    limits = view['after']
    assert (limits['source'], limits['first_s'], limits['max_dispatches']) == ('env:operator', 45, 1)
    assert limits['max_bytes'] == 4096 and limits['attempt_cap_s'] == 60


def test_profile_and_legacy_preview_share_larger_byte_default():
    from app.atoms.L2_domain.stream_migration import effective_streams
    for override in ({'enabled': True}, {'enabled': True, 'stream': {'mode': 'buffered'}}):
        policy = resolve_policy('{}', 'c', override)[0]
        view = effective_streams('c', ROUTES, (), policy)
        assert view[0]['max_bytes'] == 256 * 1024 * 1024
        assert view[1]['max_bytes'] == (256 * 1024 * 1024 if policy.stream else None)
