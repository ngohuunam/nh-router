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
