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


def test_http_client_policy_keeps_configured_script_and_existing_limits():
    from dataclasses import replace
    from types import SimpleNamespace
    from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure

    budget = StreamRecoveryBudget(StreamRecoveryPolicy('test', global_default=True))
    cls = classify_upstream_failure(status_code=403, body_text='client_not_allowed')
    script = {'4xx': [{'action': 'retry', 'times': 2}, {'action': 'next_key'}, {'action': 'stop'}]}
    kwargs = dict(lid='l', cid='k', st=403, message='client_not_allowed', exc=None)
    guarded, actual = budget.failure_policy(cls, script, **kwargs)
    assert guarded == cls and not guarded.force_stop and not guarded.force_next_leg
    assert actual is script and not budget.retried
    stopped, actual = budget.failure_policy(replace(cls, force_stop=True), script, **kwargs)
    assert stopped.force_stop and actual is script
    kwargs['exc'] = SimpleNamespace(sse_terminal=True, terminal_error={'code': 'client_not_allowed', 'status_code': 403})
    assert budget.failure_policy(cls, script, **kwargs)[0].force_stop
    budget.limit = StreamRecoveryLimit('byte')
    kwargs['exc'] = None
    assert budget.failure_policy(cls, script, **kwargs)[0].force_stop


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


async def test_bounded_send_does_not_charge_before_transport():
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import bounded_send
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', global_default=True, max_retries=0))

    async def cancelled(*args, **kwargs):
        raise RuntimeError('slot unavailable')

    with pytest.raises(RuntimeError, match='slot unavailable'):
        await bounded_send(cancelled, budget, 'client', 'url', {}, {})
    assert budget.attempts == 0 and budget.limit is None


def test_bound_recovery_uses_sent_retries_instead_of_planned_retries():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.error_script_rules import FailureClassification
    from app.atoms.L2_domain.session_continuity import RequestBudget
    request = RequestBudget(ContinuityPolicy(), 0, lambda: 0)
    request.begin('provider', 'leg', False)
    budget = StreamRecoveryBudget(StreamRecoveryPolicy('x', global_default=True, max_retries=2))
    budget.bind(request)
    failure = FailureClassification('5xx', '5xx', 502)
    request.dispatch('k')
    for expected in ('retry', 'next_leg'):
        _, script = budget.failure_policy(failure, {}, lid='leg', cid='k', st=502, message='', exc=None)
        assert script['5xx'][0]['action'] == expected
        assert budget.retried == set(request.pair_retries)
        if expected == 'retry':
            request.dispatch('k')
    assert budget.attempts == 2 and request.dispatches_left == 1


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
        assert (budget.policy.max_bytes, budget.policy.max_duration_s, budget.policy.max_retries) == (268435456, 240, 1)
    assert resolve_stream_recovery(ExecutionOptions(), 'any-client', selection, False) is None


@pytest.mark.parametrize('seconds, expected', [(1, 1), (3600, 3600), ('250', 240), (True, 240), (0, 240), (3601, 240)])
def test_provider_duration_uses_selected_snapshot_and_shared_clock(monkeypatch, seconds, expected):
    from types import SimpleNamespace as NS
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions

    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    extra = {'buffered_stream_recovery': True, 'buffered_stream_max_duration_s': seconds}
    first = NS(leg={'id': 'X'}, provider=NS(extra=extra), credentials=('c',), gate=NS(allowed=True))
    opts = ExecutionOptions(continuity=NS(clock=lambda: 42.0))
    selection = NS(candidates=[first])
    budget = resolve_stream_recovery(opts, 'any', selection, True)
    assert budget.deadline == 42.0 + expected
    extra['buffered_stream_recovery'] = False
    assert resolve_stream_recovery(opts, 'any', selection, True) is None
    assert budget.remaining() == expected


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
    provider['extra']['buffered_stream_max_duration_s'] = 300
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


def test_profile_scope_after_cache_gate_and_admin_precedence(monkeypatch):
    from types import SimpleNamespace as NS
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer, resolve_stream_recovery
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"stream":{"mode":"buffered","provider_ids":["b"]}}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    opts = ExecutionOptions(continuity=RequestBudget.for_client('c'))
    a, b = [NS(leg={'id': pid}, provider={'id': pid, 'extra': {'buffered_stream_recovery': True}},
               credentials=('k',), gate=NS(allowed=True)) for pid in ('a', 'b')]
    route = NS(candidates=(a, b))
    assert resolve_stream_recovery(opts, 'c', route, True) is None
    a.cache_guard = NS(reason=lambda: 'blocked')
    assert type(resolve_stream_recovery(opts, 'c', route, True)) is StreamBuffer
    assert resolve_stream_recovery(opts, 'c', route, False) is None
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"admin","global":true,"max_retries":0}]')
    admin = resolve_stream_recovery(opts, 'c', route, True)
    assert isinstance(admin, StreamRecoveryBudget) and admin.policy.max_retries == 0


async def test_profile_buffer_counts_http_errors_and_disables_rc11():
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer, bounded_send
    buffer = StreamBuffer()

    async def send(*args, **kwargs):
        assert kwargs['recovery_fn'] is None
        kwargs['on_upstream_chunk'](101)

    await bounded_send(send, buffer, None, 'url', {}, {}, recovery_fn=object())
    assert buffer.upstream_bytes == 101
    buffer.add_output(buffer.max_bytes - 101)
    result = await bounded_send(send, buffer, None, 'url', {}, {})
    assert result[1] == 502 and result[4].code == 'buffer_byte_limit'


@pytest.mark.parametrize('legacy', [False, True])
def test_default_wire_byte_boundary_without_allocating_large_payloads(legacy):
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer
    buffer = StreamRecoveryBudget(StreamRecoveryPolicy('default', global_default=True)) if legacy else StreamBuffer()
    assert buffer.max_bytes == 256 * 1024 * 1024
    buffer.add_upstream(8 * 1024 * 1024)
    buffer.add_output(1)
    assert buffer.limit is None
    buffer.add_output(buffer.max_bytes - buffer.upstream_bytes - buffer.output_bytes)
    assert buffer.upstream_bytes + buffer.output_bytes == buffer.max_bytes and buffer.limit is None
    with pytest.raises(StreamRecoveryLimit) as caught:
        buffer.add_upstream(1)
    assert caught.value.code == 'buffer_byte_limit'
