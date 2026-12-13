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
