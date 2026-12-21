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


def test_script_stop_is_recorded_once(monkeypatch):
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context
    from app.atoms.L2_domain.error_script_engine import ErrorScriptCursor, ErrorScriptDecision
    _, b = budget(monkeypatch)
    collector = RequestEventCollector()
    decision = ErrorScriptDecision('stop', ErrorScriptCursor('l', 'private-key-id', 1, ('private-key-id',)),
                                   script_action='stop', matched_rule_name='private-rule')
    with bind_log_context(collector=collector):
        b.begin('p', 'l', False)
        b.dispatch('private-key-id')
        b.failed('5xx', decision)
        b.finish(502, 'buffered')
        b.finish(499, 'buffered')
    event, = collector.snapshot()
    assert event['event_code'] == 'NH_REQUEST_RECOVERY_EXHAUSTED'
    assert event['context']['recovery_outcome'] == 'script_stop'
    assert event['context']['last_failure'] == '5xx'
    assert 'private-' not in str(event)


def test_dispatch_distinguishes_sticky_retry_key_change_and_leg_change():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import BudgetLimit, RequestBudget
    b = RequestBudget(ContinuityPolicy(max_dispatches=4), 0, lambda: 0)
    for provider, leg, cred in [('p', 'a', 'k'), ('p', 'a', 'k'), ('p', 'a', 'j'), ('q', 'b', 'j')]:
        b.begin(provider, leg, False)
        b.dispatch(cred)
    with pytest.raises(BudgetLimit, match='dispatch_limit'):
        b.dispatch('j')
    assert b.dispatches == 4 and b.counts == {'p': 3, 'q': 1}
    assert b.pair_retries == {('a', 'k'): 1} and b.route_changes == 2


def test_default_dispatch_budget_does_not_stop_after_24_attempts():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    b = RequestBudget(ContinuityPolicy(), 0, lambda: 0)
    for _ in range(30):
        b.begin('p', 'l', False)
        b.dispatch('k')
    assert b.dispatches == 30 and b.dispatches_left == float('inf')


def test_ingress_can_consume_primary_window(monkeypatch):
    now, b = budget(monkeypatch)
    now[0] += 212
    assert b.skip('primary', True)
    assert not b.skip('backup', False)


def test_primary_deadline_reserves_backup_after_transport_margin_and_cap(monkeypatch):
    now, b = budget(monkeypatch)
    from app.atoms.L2_domain.session_continuity import RequestBudget
    assert b.primary_end('p', 'l', True) - b.started == 210
    assert b.primary_end('p', 'l', False) - b.started == 285
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    capped = RequestBudget(ContinuityPolicy(first_content_deadline_s=285, independent_provider_reserve_s=75,
        providers={'p': 120}), b.started, lambda: now[0])
    assert capped.primary_end('p', 'l', True) - capped.started == 45
    assert capped.primary_end('p', 'l', False) - capped.started == 120
    from app.atoms.L2_domain.session_continuity import BudgetLimit
    too_short = RequestBudget(ContinuityPolicy(first_content_deadline_s=285,
        independent_provider_reserve_s=75, providers={'p': 60}), b.started, lambda: now[0])
    with pytest.raises(BudgetLimit):
        too_short.begin('p', 'l', True)


def test_budget_event_severity_defaults_info_and_can_override(monkeypatch):
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context
    _, b = budget(monkeypatch)
    collector = RequestEventCollector()
    with bind_log_context(collector=collector):
        b.begin('p', 'l', False)
        b.event('NH_REPLAY_DEGRADED', severity='WARNING',
                replay_blocked_reason='invalid_history', degraded_to='cold_resume')
        b.event('NH_ISSUER_REPLAY', replay_mode='cold_resume')
    degraded, issuer = collector.snapshot()
    assert degraded['severity'] == 'WARNING'
    assert degraded['context']['replay_blocked_reason'] == 'invalid_history'
    assert degraded['context']['degraded_to'] == 'cold_resume'
    assert issuer['severity'] == 'INFO' and issuer['context']['replay_mode'] == 'cold_resume'
