import pytest

from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget, StreamRecoveryLimit, StagedSidecar
from protocol_bridge import InMemoryLRUSidecar


def test_http_400_relay_and_loop_budget_parity():
    from app.atoms.L2_domain.error_script_rules import FailureClassification
    b = StreamRecoveryBudget(StreamRecoveryPolicy('test', client_ids=('cli',)))
    b.dispatch()
    loop = FailureClassification('5xx', 'upstream_route_loop', 400, force_next_leg=True)
    result, _ = b.failure_policy(loop, {}, lid='l', cid='k', st=400, message='{"error":{"code":"request_loop_detected"}}', exc=None)
    assert result.force_next_leg and not result.force_stop and not b.retried
    relay = FailureClassification('5xx', 'upstream_relay_error', 400)
    result, script = b.failure_policy(relay, {}, lid='l', cid='k', st=400, message='{"error":{"type":"upstream_error"}}', exc=None)
    assert not result.force_stop and script['5xx'][0]['action'] == 'retry'
    assert b.retried == {('l', 'k')}
    denied, _ = b.failure_policy(relay, {}, lid='l', cid='k', st=400, message='invalid API key', exc=None)
    assert denied.force_stop


def test_resolver_selects_provider_then_global_for_first_eligible(monkeypatch):
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"fallback","global":true},{"name":"hit","provider_ids":["p"]}]')
    provider = {'id': 'p', 'extra': {'buffered_stream_recovery': True}}
    selection = NS(candidates=[NS(leg={'id': 'eligible'}, provider=provider, credentials=('c',), gate=NS(allowed=True))])
    assert resolve_stream_recovery(ExecutionOptions(), 'any', selection, True).policy.name == 'hit'
    provider['id'] = 'elsewhere'
    assert resolve_stream_recovery(ExecutionOptions(), 'any', selection, True).policy.name == 'fallback'
    assert resolve_stream_recovery(ExecutionOptions(stream_recovery_policies=()), 'any', selection, True) is None


def test_cumulative_bytes_and_retry_dispatch_budget():
    b = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',), max_bytes=10, max_retries=1))
    b.dispatch()
    b.add_upstream(4)
    b.add_output(5)
    b.dispatch()
    with pytest.raises(StreamRecoveryLimit, match='retry'):
        b.dispatch()
    with pytest.raises(StreamRecoveryLimit, match='byte'):
        b.add_upstream(2)
    assert b.upstream_bytes == 6 and b.client_bytes == 0


def test_sidecar_overlay_commits_only_explicitly():
    sc = InMemoryLRUSidecar()
    sc.set_bytes('keep', b'old')
    stage = StagedSidecar(sc)
    stage.set_bytes('new', b'secret')
    stage.delete('keep')
    assert sc.get_bytes('new') is None and sc.get_bytes('keep') == b'old'
    assert stage.get_bytes('new') == b'secret' and stage.get_bytes('keep') is None
    stage.apply()
    assert sc.get_bytes('new') == b'secret' and sc.get_bytes('keep') is None


@pytest.mark.parametrize('status', [400, 401, 402, 403, 404, 429])
def test_actual_http_client_error_denied_even_generic_body(status):
    from app.atoms.L2_domain.error_script_rules import FailureClassification
    b = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',)))
    cls, _ = b.failure_policy(FailureClassification('5xx', '5xx', status), {},
        lid='l', cid='c', st=status, message='server_error downstream502', exc=TimeoutError())
    assert cls.force_stop and not b.retried


@pytest.mark.parametrize(('message', 'retryable'), [
    ('Upstream response stream was interrupted', True),
    ('Connection closed by peer', True),
    ('invalid API key, upstream 502', False),
    ('insufficient quota, upstream 502', False),
    ('content policy denied, upstream 502', False),
    ('invalid request, upstream 502', False),
])
def test_exact_read_error_eligibility_and_bounded_same_pair_retry(message, retryable):
    from types import SimpleNamespace as NS
    from app.atoms.L2_domain.error_script_rules import FailureClassification

    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',)))
    original = FailureClassification('stream_error', 'stream_error', 502)
    error = NS(code='upstream_stream_read_error', sse_terminal=True)
    classified, script = budget.failure_policy(original, {}, lid='l', cid='c', st=502, message=message, exc=error)
    assert classified.force_stop is not retryable
    if not retryable:
        assert not budget.retried and script == {}
        return
    assert budget.retried == {('l', 'c')}
    assert script['stream_error'] == [{'action': 'retry', 'times': 1, 'delay_ms': 0}, {'action': 'next_leg'}]
    _, second = budget.failure_policy(original, {}, lid='l', cid='c', st=502, message=message, exc=error, retry_count=1)
    assert second['stream_error'] == [{'action': 'next_leg'}]


def test_selects_first_effectively_eligible_leg(monkeypatch):
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge import upstream_attempt_io
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    def turn_gate(c, opts, ts):
        return c.leg['id'] != 'turn-blocked', ''
    def usable(c, opts, ts):
        return () if c.leg['id'] == 'creds-blocked' else c.credentials
    monkeypatch.setattr(upstream_attempt_io.atom, 'check_cand_turn_gate', turn_gate)
    monkeypatch.setattr(upstream_attempt_io, 'check_cand_turn_gate', turn_gate)
    monkeypatch.setattr(upstream_attempt_io, 'filter_cand_turn_creds', usable)
    legs = [NS(leg={'id': lid}, provider={}, credentials=('c',), gate=NS(allowed=allowed))
        for lid, allowed in [('static-blocked', False), ('turn-blocked', True), ('creds-blocked', True), ('eligible', True)]]
    policy = StreamRecoveryPolicy('x', leg_ids=('eligible',))
    selected = resolve_stream_recovery(ExecutionOptions(stream_recovery_policies=(policy,)), 'any', NS(candidates=legs), True)
    assert selected is not None and selected.policy is policy


@pytest.mark.parametrize('record_type', ['dict', 'snapshot'])
@pytest.mark.parametrize(('setting', 'expected'), [(True, True), (False, False), ('true', False), (1, False), (None, False)])
def test_provider_toggle_strict_boolean_and_first_eligible(monkeypatch, record_type, setting, expected):
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge import upstream_attempt_io
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions

    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    monkeypatch.setattr(upstream_attempt_io, 'check_cand_turn_gate', lambda c, o, t: (c.leg['id'] != 'blocked', ''))
    monkeypatch.setattr(upstream_attempt_io, 'filter_cand_turn_creds', lambda c, o, t: c.credentials)
    def candidate(lid, value):
        provider = {'extra': {'buffered_stream_recovery': value}}
        if record_type == 'snapshot':
            provider = NS(**provider)
        return NS(leg={'id': lid}, provider=provider, credentials=('c',), gate=NS(allowed=True))
    selection = NS(candidates=[candidate('blocked', not expected), candidate('eligible', setting), candidate('later', True)])
    budget = resolve_stream_recovery(ExecutionOptions(), 'any-client', selection, True)
    assert (budget is not None) is expected
    if budget is not None:
        assert budget.policy.leg_ids == ('eligible',)
        assert (budget.policy.max_bytes, budget.policy.max_duration_s, budget.policy.max_retries) == (8388608, 120, 1)
    assert resolve_stream_recovery(ExecutionOptions(), 'any-client', selection, False) is None


def test_provider_toggle_policy_precedence(monkeypatch):
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge import upstream_attempt_io
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions

    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"env","leg_ids":["eligible"],"max_duration_s":600}]')
    monkeypatch.setattr(upstream_attempt_io, 'check_cand_turn_gate', lambda c, o, t: (True, ''))
    monkeypatch.setattr(upstream_attempt_io, 'filter_cand_turn_creds', lambda c, o, t: c.credentials)
    provider = {'extra': {}}
    selection = NS(candidates=[NS(leg={'id': 'eligible'}, provider=provider, credentials=('c',), gate=NS(allowed=True))])
    resolve = lambda opts: resolve_stream_recovery(opts, 'any-client', selection, True)
    assert resolve(ExecutionOptions()).policy.name == 'env'  # Missing field preserves legacy policies.
    provider['extra']['buffered_stream_recovery'] = True
    assert resolve(ExecutionOptions()).policy.max_duration_s == 600
    assert resolve(ExecutionOptions(stream_recovery_policies=())) is None
    provider['extra']['buffered_stream_recovery'] = False
    assert resolve(ExecutionOptions()).policy.name == 'env'  # Environment policies remain an explicit admin override.
    override = StreamRecoveryPolicy('internal', leg_ids=('eligible',))
    assert resolve(ExecutionOptions(stream_recovery_policies=(override,))).policy is override


def test_expired_deadline_denied_before_dispatch_with_504():
    import asyncio
    import time
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import bounded_send
    calls = []
    async def send(*args, **kwargs):
        calls.append(args)
        raise AssertionError('no HTTP may be dispatched after the deadline')
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',), max_duration_s=0.2))
    budget.deadline = time.monotonic() - 1.0
    result = asyncio.run(bounded_send(send, budget, 'client', 'url', {'h': 'v'}, {}))
    assert calls == [] and result[0] is None and result[1] == 504
    assert result[4].code == 'buffer_time_limit'


def test_buffered_codex_oauth_rejected_before_prepare():
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import prepare_bounded_wire
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    from app.atoms.L3_protocol_bridge.outbound_translator import OutboundClientError
    def forbidden_prepare(**kwargs):
        pytest.fail('Must not enter synchronous refresh')
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',)))
    with pytest.raises(OutboundClientError, match='synchronous Codex OAuth') as caught:
        prepare_bounded_wire(forbidden_prepare, opts=ExecutionOptions(stream_recovery_budget=budget),
            cred={'cred_type': 'oauth', 'oauth_meta': {'provider': 'chatgpt_codex'}},
            cand=NS(provider={'base_url': 'https://chatgpt.com/backend-api/codex'}))
    assert caught.value.http_status == 400 and caught.value.code == 'buffer_unsupported_credential'


def test_buffered_nonstream_upstream_rejected_before_network():
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import prepare_bounded_wire
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    from app.atoms.L3_protocol_bridge.outbound_translator import OutboundClientError
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', client_ids=('c',)))
    def json_wire(**kwargs):
        return None, 'url', {}, {}, False, 'openai', {}, 'issuer'
    with pytest.raises(OutboundClientError) as caught:
        prepare_bounded_wire(json_wire, opts=ExecutionOptions(stream_recovery_budget=budget),
            cred={'cred_type':'api_key'}, cand=NS(provider={'base_url':'https://example.com'}))
    assert caught.value.http_status == 400 and caught.value.code == 'buffer_requires_upstream_stream'
