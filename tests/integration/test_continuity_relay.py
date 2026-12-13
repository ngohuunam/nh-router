"""Relay evidence and recovery precedence using synthetic requests and isolated SQLite."""
import asyncio
import json

import httpx
import pytest

from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram, policy  # noqa: F401
from tests.sdk.stream_recovery_fixture import response_frames


@pytest.mark.parametrize('buffered', [False, True])
@pytest.mark.parametrize('error', [
    {'type': 'invalid_request_error', 'message': 'Upstream request failed'},
    {'type': 'upstream_error', 'code': 'insufficient_quota'},
    {'type': 'upstream_error', 'code': 'content_policy_violation'},
    {'type': 'upstream_error', 'code': 'invalid_api_key'},
    {'type': 'error', 'message': '{"code":"request_loop_detected"}'},
    {'type': 'error', 'message': 'upstream_error'},
    {'code': 'prefix_request_loop_detected'},
])
def test_denied_400_does_not_consume_second_dispatch(tmp_path, buffered, error):
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(400, json={'error': error})],
                                policies=(policy(),) if buffered else ())
    response, wire = asyncio.run(exchange.run())
    assert len(exchange.requests) == 1 and response.status_code == 400
    assert not response.ok and not wire and not exchange.sidecar.writes
    assert peek_cred_failures('sticky-c0', 'sticky') == 0


@pytest.mark.parametrize('scope', [{'global': True}, {'provider_ids': ['relay-provider']}])
def test_admin_scope_activates_recovery_for_eligible_provider(tmp_path, monkeypatch, scope):
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', json.dumps([{'name': 'acceptance', **scope}]))
    legs = [{'leg_id': 'sticky', 'provider_id': 'relay-provider', 'protocol': 'openai_responses',
             'model_id': 'gpt-5', 'base_url': 'https://93.184.216.34',
             'provider_pcaps': {'origin_protocol': 'openai_responses'}}]
    exchange = OfflineExchange(tmp_path, legs=legs, scripts=[
        response_frames(marker='FAIL', tools=True), response_frames(success=True, marker='GOOD', tools=True)])
    response, wire = asyncio.run(exchange.run())
    assert response.ok and len(exchange.requests) == 2 and exchange.requests[0] == exchange.requests[1]
    assert b'FAIL' not in wire and b'GOOD' in wire
    assert all(b'FAIL' not in data for _, data in exchange.sidecar.writes)
    exchange.assert_closed()


@pytest.mark.parametrize('buffered', [True, False])
def test_single_domain_exhaustion_preserves_route_loop_cause(tmp_path, buffered):
    error = {'code': 'request_loop_detected', 'type': 'invalid_request_error', 'message': 'Loop via auth.example.invalid'}
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(400, json={'error': error})],
                                policies=(policy(),) if buffered else ())
    response, wire = asyncio.run(exchange.run())
    assert len(exchange.requests) == 1 and response.status_code == 502
    assert 'request_loop_detected' in json.dumps(response.body) and not wire
    assert response.attempts[0].status_code == 400 and response.attempts[0].error_code == 'request_loop_detected'
    assert peek_cred_failures('sticky-c0', 'sticky') == 0 and not exchange.sidecar.writes
