import pytest


@pytest.mark.parametrize('proto', ['anthropic', 'openai', 'openai_responses', 'gemini_v1beta'])
def test_route_error_redaction(proto):
    from app.atoms.L3_protocol_bridge.bridge_error_response import infrastructure_error
    result = infrastructure_error(proto, 502, 'request_loop_detected')
    assert result['error']['upstream_code'] == 'request_loop_detected'
    if proto == 'anthropic':
        assert result['type'] == 'error'
    if proto == 'gemini_v1beta':
        assert result['error']['code'] == 502
