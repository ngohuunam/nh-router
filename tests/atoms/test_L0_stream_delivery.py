import pytest


def test_delivery_json_is_independent_and_preserves_scope():
    from app.atoms.L0_foundation.stream_delivery import StreamDelivery
    assert StreamDelivery.parse({}).as_dict() == {'mode': 'direct'}
    assert StreamDelivery.parse({'mode': 'buffered'}).as_dict() == {'mode': 'buffered'}
    raw = {'mode': 'buffered', 'provider_ids': ['x']}
    profile = StreamDelivery.parse(raw)
    raw['provider_ids'].append('y')
    profile.as_dict()['provider_ids'].clear()
    assert profile.buffers('x') and not profile.buffers('y') and not profile.buffers('xx')


@pytest.mark.parametrize('bad', [None, [], ['x', 'x'], ['*'], [' x'], [1], ['x' * 257]])
def test_delivery_invalid_scope(bad):
    from app.atoms.L0_foundation.stream_delivery import StreamDelivery
    with pytest.raises(ValueError):
        StreamDelivery.parse({'mode': 'buffered', 'provider_ids': bad})
