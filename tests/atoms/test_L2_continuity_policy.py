import json

import pytest


@pytest.mark.parametrize('raw', ['[]', '{"default":{"max_dispatches":true}}', '{"default":{"idle_s":NaN}}',
    '{"default":{"first_content_deadline_s":0}}', '{"clients":{"*":{}}}', '{"providers":{"a":-1}}',
    '{"default":{"heartbeat_s":1}}', '{"clients":{"a":{"heartbeat_s":true}}}', '{"default":{},"default":{}}',
    '{"default":{"client_idle_timeout_s":12,"transport_margin_s":15}}', '{"unknown":false}'])
def test_invalid(raw):
    from app.atoms.L2_domain.continuity_policy import parse_policy
    with pytest.raises(ValueError):
        parse_policy(raw, 'a')


def test_policy():
    from app.atoms.L2_domain.continuity_policy import parse_policy
    cfg = json.dumps({'default': {'first_content_deadline_s': 400}, 'clients': {'a': {'client_idle_timeout_s': 300,
        'heartbeat_s': 3, 'transport_margin_s': 15}}, 'providers': {'p': 80}, 'legs': {'l': 30}})
    p = parse_policy(cfg, 'a')
    assert p.first_content_deadline_s == p.idle_s == 285
    assert p.heartbeat_s == 3 and parse_policy(cfg, 'b').heartbeat_s == 0
    assert p.cap('p', 'l') == 30 and p.cap('p', 'b') == 80


def test_dispatch_limit_is_unset_by_default_and_operator_value_has_no_24_cap():
    from app.atoms.L2_domain.continuity_policy import parse_policy
    assert parse_policy('{"default":{"enabled":true}}').max_dispatches is None
    assert parse_policy('{"default":{"enabled":true,"max_dispatches":100}}').max_dispatches == 100


def test_no_profile_means_off_but_explicit_profiles_keep_legacy_defaults():
    from app.atoms.L2_domain.continuity_policy import parse_policy
    assert not parse_policy('{}', 'a').enabled
    assert not parse_policy('{"clients":{"b":{}}}', 'a').enabled
    assert parse_policy('{"clients":{"b":{}}}', 'b').enabled
    assert parse_policy('{"default":{"idle_s":32}}', 'a').enabled
    assert parse_policy('{"default":{"client_idle_timeout_s":null}}').client_idle_timeout_s is None


def test_profile_precedence_keeps_operator_caps_and_reports_source():
    from app.atoms.L2_domain.continuity_policy import resolve_policy

    raw = json.dumps({
        'default': {'enabled': True, 'idle_s': 300},
        'clients': {'client-a': {'idle_s': 240}},
        'providers': {'provider-a': 90},
        'legs': {'leg-a': 60},
    })
    default, default_source = resolve_policy(raw, 'unmatched')
    env_client, client_source = resolve_policy(raw, 'client-a')
    stored, stored_source = resolve_policy(raw, 'client-a', {'enabled': True, 'idle_s': 180})

    assert (default.idle_s, default_source) == (300, 'env_default')
    assert (env_client.idle_s, client_source) == (240, 'env_client')
    assert (stored.idle_s, stored_source) == (180, 'client')
    for profile in (default, env_client, stored):
        assert profile.cap('provider-a', 'leg-a') == 60
        assert profile.cap('provider-a', 'other-leg') == 90
        assert profile.cap('other-provider', 'leg-a') == 60


def test_disabled_and_inherit_resolution_keep_runtime_default_off():
    from app.atoms.L2_domain.continuity_policy import resolve_policy

    raw = '{"default":{"enabled":true,"idle_s":300}}'
    inherited, inherited_source = resolve_policy(raw, 'client-a')
    disabled, disabled_source = resolve_policy(raw, 'client-a', {'enabled': False})
    enabled, enabled_source = resolve_policy(raw, 'client-a', {'enabled': True, 'idle_s': 240})

    assert (inherited.enabled, inherited_source) == (True, 'env_default')
    assert (disabled.enabled, disabled_source) == (False, 'client')
    assert (enabled.enabled, enabled_source, enabled.idle_s) == (True, 'client', 240)
    assert resolve_policy('{}', 'client-a')[0].enabled is False


@pytest.mark.parametrize('raw', [b'[]', b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e999}', b'\xff'])
def test_transport_json_rejects_invalid_objects(raw):
    from app.atoms.L2_domain.continuity_policy import load_continuity_object
    with pytest.raises(ValueError):
        load_continuity_object(raw)


def test_stream_profile_is_explicit_scoped_and_immutable():
    from app.atoms.L2_domain.continuity_policy import parse_policy, resolve_policy
    assert parse_policy('{}').stream is None
    raw = json.dumps({'default': {'stream': {'mode': 'buffered', 'provider_ids': ['p']}},
                      'clients': {'direct': {'stream': {}}, 'off': {'enabled': False}}})
    scoped = parse_policy(raw, 'any').stream
    assert scoped.provider_ids == ('p',) and scoped.buffers('p') and not scoped.buffers('p1')
    assert scoped.as_dict() == {'mode': 'buffered', 'provider_ids': ['p']}
    assert parse_policy(raw, 'direct').stream.mode == 'direct'
    assert not parse_policy(raw, 'off').enabled
    assert resolve_policy(raw, 'direct', {'enabled': True})[0].stream is None


@pytest.mark.parametrize('stream', [None, True, {'mode': 'unknown'}, {'max_retries': 1}, {'provider_ids': ['p']},
                                    *[{'mode': 'buffered', 'provider_ids': ids} for ids in ('p', [], ['*'], [' p'], ['p', 'p'], [1])]])
def test_invalid_stream_scope_never_widens(stream):
    from app.atoms.L2_domain.continuity_policy import parse_policy
    with pytest.raises(ValueError):
        parse_policy(json.dumps({'default': {'stream': stream}}))
