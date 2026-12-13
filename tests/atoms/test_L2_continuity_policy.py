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


def test_no_profile_means_off_but_explicit_profiles_keep_legacy_defaults():
    from app.atoms.L2_domain.continuity_policy import parse_policy
    assert not parse_policy('{}', 'a').enabled
    assert not parse_policy('{"clients":{"b":{}}}', 'a').enabled
    assert parse_policy('{"clients":{"b":{}}}', 'b').enabled
    assert parse_policy('{"default":{"idle_s":32}}', 'a').enabled
    assert parse_policy('{"default":{"client_idle_timeout_s":null}}').client_idle_timeout_s is None


@pytest.mark.parametrize('raw', [b'[]', b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":1e999}', b'\xff'])
def test_transport_json_rejects_invalid_objects(raw):
    from app.atoms.L2_domain.continuity_policy import load_continuity_object
    with pytest.raises(ValueError):
        load_continuity_object(raw)
