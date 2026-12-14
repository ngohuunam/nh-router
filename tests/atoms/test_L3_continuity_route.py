from types import SimpleNamespace as NS

import pytest


@pytest.mark.parametrize('allowed,creds,expected', [(True, ('k',), True), (False, ('k',), False), (True, (), False)])
def test_valid_backup(allowed, creds, expected):
    from app.atoms.L3_protocol_bridge.continuity_route import has_backup
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    cand = NS(provider={'id': 'b'}, leg={}, gate=NS(allowed=allowed, reason='blocked'), credentials=creds)
    assert has_backup((cand,), 'a', ExecutionOptions(), 1, set(), set()) is expected
    assert not has_backup((cand,), 'a', ExecutionOptions(), 1, set(), {'b'})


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
