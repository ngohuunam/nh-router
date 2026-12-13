import pytest


def budget(monkeypatch):
    from app.atoms.L2_domain.session_continuity import RequestBudget
    now = [10.0]
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"client_idle_timeout_s":300,"transport_margin_s":15,'
        '"independent_provider_reserve_s":75,"hard_deadline_s":700,"max_dispatches":2}}')
    monkeypatch.setattr('app.atoms.L2_domain.session_continuity.atom.monotonic', lambda: now[0])
    return now, RequestBudget.for_client('a', 10)


def test_heartbeat_cannot_extend_absolute_or_meaningful_time(monkeypatch):
    now, b = budget(monkeypatch)
    assert b.remaining() == 285
    now[0] += 275
    b.heartbeat()
    assert b.remaining() == 10
    b.semantic('reasoning')
    now[0] += 200
    b.heartbeat()
    assert b.remaining() == 85
    b.semantic('tool')
    assert b.remaining() == 225
    now[0] += 226
    assert b.remaining() == 0


def test_reserve_and_dispatch_limits(monkeypatch):
    from app.atoms.L2_domain.session_continuity import BudgetLimit
    now, b = budget(monkeypatch)
    b.begin('p', 'a', True)
    b.dispatch()
    now[0] += 94
    b.failed('upstream_relay_error')
    b.begin('p', 'a', True)
    assert b.attempt_remaining() == 116
    b.dispatch()
    now[0] += 66
    b.failed('upstream_relay_error')
    assert b.skip('p', True) and not b.skip('p', False)
    assert not b.skip('q', False)
    with pytest.raises(BudgetLimit):
        b.dispatch()


def test_disconnect(monkeypatch):
    from app.atoms.L2_domain.session_continuity import BudgetLimit
    now, b = budget(monkeypatch)
    b.begin('a', 'l', False)
    b.disconnect()
    with pytest.raises(BudgetLimit):
        b.dispatch()


def test_ingress_can_consume_primary_window(monkeypatch):
    now, b = budget(monkeypatch)
    now[0] += 212
    assert b.skip('primary', True)
    assert not b.skip('backup', False)
