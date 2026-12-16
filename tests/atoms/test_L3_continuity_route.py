from types import SimpleNamespace as NS

import pytest


@pytest.mark.parametrize('allowed,creds,expected', [(True, ('k',), True), (False, ('k',), False), (True, (), False)])
def test_valid_backup(allowed, creds, expected):
    from app.atoms.L3_protocol_bridge.continuity_route import has_backup
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    cand = NS(provider={'id': 'b'}, leg={}, gate=NS(allowed=allowed, reason='blocked'), credentials=creds)
    assert has_backup((cand,), 'a', ExecutionOptions(), 1, set(), set()) is expected
    assert not has_backup((cand,), 'a', ExecutionOptions(), 1, set(), {'b'})


@pytest.mark.parametrize('case', ['known', 'excluded', 'partial', 'conflict', 'plain'])
def test_issuer_selection_for_dispatch_and_backup(monkeypatch, case):
    from hashlib import sha256
    from cryptography.fernet import Fernet
    from protocol_bridge import InMemoryLRUSidecar
    from app.atoms.L2_domain.request_classifier import profile_for_request_type
    from app.atoms.L2_domain.routing_selector import select_candidate_legs
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard, eligible_candidate, has_backup
    from app.atoms.L3_protocol_bridge.replay_route import AttemptStore
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route

    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    snap, client = _make_snapshot_route(aead_key=Fernet.generate_key(), legs_spec=[{
        'leg_id': 'B', 'provider_id': 'Q', 'protocol': 'openai_responses', 'secrets': ['first', 'second', 'third'],
    }])
    sel = select_candidate_legs(snap, profile_for_request_type('TEXT_TOOL'), client_id=client.id)
    cand, = sel.candidates
    items = [] if case == 'plain' else [{'encrypted_content': 'known'}]
    if case in ('partial', 'conflict'):
        items.append({'encrypted_content': case})
    inbound = NS(src_proto='openai_responses', client_id=client.id, original_payload={'input': items})
    opts = ExecutionOptions(continuity=RequestBudget.for_client(client.id))
    replay = RouteGuard(opts, inbound).replay
    store = AttemptStore(InMemoryLRUSidecar(), client.id, 'test')
    owners = {'known': sha256(b'B:B-c2').hexdigest().encode(), 'conflict': sha256(b'B:B-c0').hexdigest().encode()}
    monkeypatch.setattr(store, 'owner', owners.get)
    replay.bind(sel.candidates, store)
    excluded = {'B-c2'} if case == 'excluded' else set()
    assert has_backup(sel.candidates, 'P', opts, 1, excluded, set(), replay) is (case in ('plain', 'known'))
    assert not replay.paused and replay.delay == opts.continuity.dispatches == 0
    chosen, stop = eligible_candidate(cand, opts, 1, excluded, [], 'Main')
    assert stop is None and chosen.initial_cred is chosen.credentials[0]
    original = ('B-c0', 'B-c1', 'B-c2')
    expected = ('B-c2', 'B-c0', 'B-c1') if case == 'known' else original
    assert tuple(c.cred_id for c in chosen.credentials) == tuple(cid for cid in expected if cid not in excluded)
    assert tuple(c.cred_id for c in cand.credentials) == original


def test_backup_pause_is_local_to_ordered_scan():
    from app.atoms.L2_domain.cache_pause import acquire_probe, clear_pause_state, record_pause
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard, has_backup
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions

    def candidate(pid, cid):
        return NS(provider={'id': pid}, leg={'id': cid}, gate=NS(allowed=True), credentials=(NS(cred_id=cid),))

    budget = RequestBudget(ContinuityPolicy(max_dispatches=3), 0, lambda: 0)
    opts = ExecutionOptions(continuity=budget, now_ts=100)
    guard = RouteGuard(opts, NS(route_stream_flag=True))
    first, sibling, third = candidate('q', 'paused'), candidate('q', 'ready'), candidate('r', 'other')
    stop = candidate('q', 'stop')
    stop.gate = NS(allowed=False, reason='Hết lượt prompt')
    stop.leg['error_script'] = {'turn_limit': ['stop']}
    tail = (first, sibling)
    clear_pause_state()
    try:
        record_pause('q', 'paused', 1, {'retry-after': '120'}, now=100)
        record_pause('q', 'ready', 1, {'retry-after': '30'}, now=50)
        budget.begin('p', 'main', False)
        budget.dispatch('key')
        budget.dispatch('key')
        assert not guard.reserve_last('retry', 'main', 'key', tail, opts, 100, set())
        assert not guard.skip('p', 'next', tail, opts, 100, set())
        assert not has_backup((first, stop, third), 'p', opts, 100, set(), set(), guard.replay)
        assert not has_backup((*tail, third), 'p', opts, 100, set(), {'r'}, guard.replay)
        assert has_backup(tail, 'p', opts, 100, {'paused'}, set(), guard.replay)
        assert guard.reserve_last('retry', 'main', 'key', (sibling, first), opts, 100, set())
        assert not guard.replay.paused and guard.replay.delay == 0 and budget.dispatches_left == 1
        assert acquire_probe('q', 'ready', 1, now=100)
    finally:
        clear_pause_state()


@pytest.mark.parametrize('kind,offset,blocked', [
    ('provider_quota_exhausted', 60.0, True),
    # The pause is request-scoped: the persisted `quota_exhausted_until` gates the next request,
    # so an already-elapsed stamp must not re-admit the provider inside this request.
    ('provider_quota_exhausted', -60.0, True),
    ('key_exhausted', 60.0, False),
    ('credential_failure', None, False),
])
def test_provider_quota_in_request_skips_only_provider_legs(kind, offset, blocked):
    import time

    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.error_script_rules import FailureClassification
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard, eligible_candidate, has_backup
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions

    def candidate(pid, cid):
        return NS(provider={'id': pid}, leg={'id': cid}, gate=NS(allowed=True), credentials=(NS(cred_id=cid),))

    budget = RequestBudget(ContinuityPolicy(max_dispatches=3), 0, lambda: 0)
    opts = ExecutionOptions(continuity=budget, now_ts=100)
    guard = RouteGuard(opts, NS(route_stream_flag=True))
    a1, a2, b = candidate('P', 'A1'), candidate('P', 'A2'), candidate('Q', 'B')
    until = None if offset is None else time.time() + offset
    cls = FailureClassification('key_exhausted', kind, 402, quota_exhausted_until=until, force_next_leg=True)
    guard.exclude(set(), NS(provider_quota_until=until, mutations=()), cls, a1, NS(cred_id='A1'))
    assert ('P' in guard.replay.quota_paused) is blocked
    assert not guard.replay.paused and guard.replay.delay == 0
    sibling, _ = eligible_candidate(a2, opts, 100, set(), [], 'Main')
    assert (sibling is None) is blocked
    if blocked:
        # A quota-blocked P is unreachable, so Q must not be reserved for it.
        assert has_backup((a2, b), 'P', opts, 100, set(), set(), guard.replay)
        assert eligible_candidate(b, opts, 100, set(), [], 'Main')[0] is b
        assert not has_backup((a2,), 'P', opts, 100, set(), set(), guard.replay)


async def test_headers_release_only_header_timer():
    import asyncio
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget, BudgetLimit
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard
    b = RequestBudget.for_client('a')
    b = RequestBudget(ContinuityPolicy(header_deadline_s=.4, first_content_deadline_s=3,
                                      independent_provider_reserve_s=1), b.started)
    guard = RouteGuard(NS(continuity=b), None)
    guard.backup = True
    async with guard.attempt('a', 'l'):
        b.heartbeat()
        assert 1 < b.attempt_remaining() <= 2
        await asyncio.sleep(.5)
        b.check()
    with pytest.raises(BudgetLimit):
        async with guard.attempt('a', 'l'):
            b.attempt_end = b.started
            b.check()


def test_buffer_budget_uses_request_clock(monkeypatch):
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import resolve_stream_recovery
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    now = [100.0]
    budget = RequestBudget(ContinuityPolicy(first_content_deadline_s=285), 100, lambda: now[0])
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[{"name":"buffer","global":true,"max_duration_s":600}]')
    selection = NS(candidates=[NS(leg={'id': 'l'}, provider={'id': 'p'}, credentials=('c',),
                                  gate=NS(allowed=True))])
    recovery = resolve_stream_recovery(ExecutionOptions(continuity=budget), 'client', selection, True)
    assert recovery.clock is budget.clock and recovery.remaining() == 600
    now[0] += 100
    assert recovery.remaining() == 500


@pytest.mark.parametrize('allowed', [True, False])
def test_last_dispatch_reserved_only_for_eligible_backup(allowed):
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    b = RequestBudget(ContinuityPolicy(max_dispatches=3), 0, lambda: 0)
    opts = ExecutionOptions(continuity=b)
    guard = RouteGuard(opts, NS(route_stream_flag=True))
    backup = NS(provider={'id': 'q'}, leg={}, gate=NS(allowed=allowed, reason='blocked'), credentials=('k',))
    b.begin('p', 'l', True)
    b.dispatch()
    b.dispatch()
    assert guard.skip('p', 'sibling', (backup,), opts, 0, set()) is allowed
    assert not guard.skip('q', 'backup', (), opts, 0, set())


def test_profile_buffer_does_not_cap_dispatches():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamBuffer, charge_dispatch
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    budget = RequestBudget(ContinuityPolicy(max_dispatches=3), 0, lambda: 0)
    opts = ExecutionOptions(continuity=budget, stream_recovery_budget=StreamBuffer())
    guard = RouteGuard(opts, NS(route_stream_flag=True))
    budget.begin('p', 'l', False)
    for _ in range(3):
        charge_dispatch(opts, 'k')
    assert guard.budget is budget and budget.dispatches_left == 0 and budget.pair_retries['l', 'k'] == 2


@pytest.mark.parametrize('state', ['ready', 'paused', 'quota'])
def test_degraded_backup_probe_emits_no_degraded_event(monkeypatch, state):
    from cryptography.fernet import Fernet
    from protocol_bridge import InMemoryLRUSidecar

    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context
    from app.atoms.L2_domain.cache_pause import clear_pause_state, record_pause
    from app.atoms.L2_domain.request_classifier import profile_for_request_type
    from app.atoms.L2_domain.routing_selector import select_candidate_legs
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L3_protocol_bridge.continuity_route import RouteGuard, has_backup
    from app.atoms.L3_protocol_bridge.inbound_adapter import InboundContext
    from app.atoms.L3_protocol_bridge.replay_route import AttemptStore
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route

    snap, client = _make_snapshot_route(aead_key=Fernet.generate_key(), legs_spec=[
        {'leg_id': 'A', 'provider_id': 'P', 'protocol': 'openai_responses', 'base_url': 'https://93.184.216.34'},
        {'leg_id': 'B', 'provider_id': 'Q', 'protocol': 'openai_responses', 'base_url': 'https://93.184.216.35'},
        {'leg_id': 'C', 'provider_id': 'Q', 'protocol': 'openai_responses', 'base_url': 'https://93.184.216.35'},
    ])
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', client.id)
    monkeypatch.setenv('NH_RESPONSES_REPLAY_FALLBACK_CLIENTS', client.id)
    clear_pause_state()
    try:
        now = 100.0
        if state == 'paused':
            record_pause('Q', 'B-c0', 1, {'retry-after': '120'}, now=now)
        items = [
            {'role': 'user', 'content': 'hi'},
            {'type': 'reasoning', 'id': 'rs_a', 'encrypted_content': 'ENC_A', 'summary': []},
            {'type': 'reasoning', 'id': 'rs_m', 'summary': [{'type': 'summary_text', 'text': 's'}]},
            {'role': 'assistant', 'content': 'prior'},
            {'role': 'user', 'content': 'next'},
        ]
        profile = profile_for_request_type('TEXT_TOOL')
        inbound = InboundContext(
            request_id='req-probe', client_id=client.id, endpoint_path='/v1/responses',
            src_proto='openai_responses', route_kind='proxy', model='gpt-5',
            client_stream=True, route_stream_flag=True,
            original_payload={'model': 'gpt-5', 'input': items},
            session_id='test', session_source='probe', prefix_hash='', turn_id='', turn_source='probe',
            user_prompt='next', profile=profile)
        opts = ExecutionOptions(continuity=RequestBudget.for_client(client.id), now_ts=now)
        collector = RequestEventCollector()
        with bind_log_context(collector=collector):
            guard = RouteGuard(opts, inbound)
            replay = guard.replay
            sel = select_candidate_legs(snap, profile, client_id=client.id)
            replay.bind(sel.candidates, AttemptStore(InMemoryLRUSidecar(), client.id, 'test'))
            _, first, sibling = sel.candidates
            if state == 'quota':
                guard.exclude(set(), NS(mutations=()), NS(failure_kind='provider_quota_exhausted'), first, first.credentials[0])
                assert replay.quota_paused == {'Q'}
            assert has_backup((first, sibling), 'P', opts, now, set(), set(), replay) is (state == 'ready')
            assert replay.reason == ('cold_resume' if state == 'ready' else '')
            assert not replay.paused and guard.budget.dispatches == 0
            codes = [e['event_code'] for e in collector.snapshot()]
            assert 'NH_REPLAY_DEGRADED' not in codes
    finally:
        clear_pause_state()
