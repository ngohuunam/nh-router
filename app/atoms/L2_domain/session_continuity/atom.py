"""[ATOM] L2_domain/session_continuity — Request lifetime, dispatch accounting and progress
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: ContinuityPolicy, monotonic timestamps -> Outputs: deadlines, recovery diagnostics
"""
from __future__ import annotations

from collections import Counter
from math import inf, isfinite
from time import monotonic
from typing import Callable

from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L1_persistence.snapshot_records import RoutingSnapshot
from app.atoms.L2_domain.continuity_policy import ContinuityPolicy, resolve_policy
from app.atoms.L2_domain.error_script_rules import ErrorScriptDecision
from app.config import get_settings


class BudgetLimit(RuntimeError):
    def __init__(self, code: str = 'router_deadline'):
        self.code = code
        super().__init__(code)


def _ms(seconds):
    return round(seconds * 1000) if seconds is not None and isfinite(seconds) else None


class RequestBudget:
    def __init__(self, policy: ContinuityPolicy, started: float, clock: Callable[[], float] | None = None):
        self.policy = policy
        self.clock = clock or monotonic
        self.started = started
        self.first_end = started + policy.first_content_deadline_s
        self.hard_end = started + policy.hard_deadline_s
        self.header_end = started + policy.header_deadline_s
        self.attempt_end = inf
        self.attempt_start = started
        self.attempt_budget = None
        self.first_header = self.first_byte = self.first_semantic = self.last_semantic = None
        self.upstream_headers_at = self.commit_at = self.observed_semantic = None
        self.disconnect_time = None
        self.reason = self.cancel_source = self.provider = self.leg = ''
        self.dispatches = self.beats = 0
        self.dispatch_cap = policy.max_dispatches
        self.dispatch_limit_code = 'dispatch_limit'
        self.sent_pair: tuple[str, str] | None = None
        self.pair_retries: Counter[tuple[str, str]] = Counter()
        self.route_changes = 0
        self.counts = Counter()
        self.latencies = Counter()
        self.loops = set()
        self.pressured = set()
        self.domain = ''
        self.sent_provider = ''
        self.tool = self.completed = False
        self.finished = False
        self.reserve = 0.0
        self.replay_route = None
        self.header_callback = None
        self.outcome = ''

    @classmethod
    def for_client(cls, client_id: str, started: float | None = None, *, snapshot: RoutingSnapshot | None = None) -> RequestBudget:
        start = monotonic() if started is None else started
        client = getattr(snapshot, 'clients_by_id', {}).get(client_id)
        override = getattr(client, 'continuity_override', None)
        policy, _ = resolve_policy(get_settings().session_continuity_json, client_id, override)
        return cls(policy, start)

    def remaining(self) -> float:
        if not self.policy.enabled:
            return inf
        end = self.first_end if self.last_semantic is None else self.last_semantic + self.policy.idle_s
        if self.first_header is None:
            end = min(end, self.header_end)
        return max(0.0, min(end, self.hard_end) - self.clock())

    def attempt_remaining(self) -> float:
        return max(0.0, min(self.remaining(), self.attempt_end - self.clock()))

    def primary_end(self, provider: str, leg: str, backup: bool) -> float:
        reserve = self.policy.independent_provider_reserve_s if backup else 0
        cap_end = self.started + self.policy.cap(provider, leg)
        if self.replay_route is not None and self.replay_route.enabled:
            return min(self.first_end - reserve, cap_end)
        return min(self.first_end, cap_end) - reserve

    def skip(self, provider: str, backup: bool, leg: str = '') -> bool:
        if provider in self.loops:
            return True
        if not self.domain:
            self.domain = provider
        if not backup or not self.policy.independent_provider_reserve_s or provider != self.domain:
            return False
        window = self.primary_end(provider, leg, True) - self.clock()
        return window <= 0 or provider in self.pressured or (self.counts[provider] >= 2 and self.latencies[provider] >= window)

    def begin(self, provider: str, leg: str, backup: bool) -> None:
        if not self.domain:
            self.domain = provider
        self.provider, self.leg = provider, leg
        self.attempt_start = self.clock()
        self.attempt_end = self.attempt_start + self.policy.cap(provider, leg)
        self.reserve = self.policy.independent_provider_reserve_s if backup and provider == self.domain else 0
        if self.reserve:
            self.attempt_end = min(self.attempt_end, self.primary_end(provider, leg, True))
        self.attempt_budget = self.attempt_remaining()
        if self.reserve:
            self.event('NH_PROVIDER_BUDGET_RESERVED')
        self.check()

    def check(self) -> None:
        if self.disconnect_time is not None:
            raise BudgetLimit('client_disconnected')
        if self.attempt_remaining() <= 0:
            raise BudgetLimit()

    @property
    def dispatches_left(self) -> int:
        return self.dispatch_cap - self.dispatches

    def cap_dispatches(self, cap: int, code: str) -> None:
        if cap < self.dispatch_cap:
            self.dispatch_cap, self.dispatch_limit_code = cap, code

    def check_dispatch(self) -> None:
        self.check()
        if self.dispatches_left <= 0:
            raise BudgetLimit(self.dispatch_limit_code)

    def dispatch(self, cred_id: str = '') -> None:
        self.check_dispatch()
        pair = (self.leg, cred_id)
        if self.sent_pair == pair:
            self.pair_retries[pair] += 1
        elif self.sent_pair is not None:
            self.route_changes += 1
        self.sent_pair = pair
        self.dispatches += 1
        self.counts[self.provider] += 1
        if self.sent_provider and self.sent_provider != self.provider:
            self.event('NH_PROVIDER_FAILOVER_SELECTED', next_provider_id=self.provider, previous_provider_id=self.sent_provider)
        self.sent_provider = self.provider

    def failed(self, kind: str, decision: ErrorScriptDecision | None = None) -> None:
        self.reason = kind
        if decision is not None and decision.directive == 'stop':
            # An explicit stop can coincide with the last permitted send.
            if decision.script_action == 'stop':
                self.outcome = 'script_stop'
            elif decision.cap_reached == 'max_total_attempts':
                self.outcome = 'dispatch_limit'
        if kind == 'upstream_route_loop':
            self.loops.add(self.provider)
            self.event('NH_UPSTREAM_ROUTE_LOOP', failure_scope='provider', upstream_code='request_loop_detected')
        self.latencies[self.provider] = max(self.latencies[self.provider], self.clock() - self.attempt_start)

    def heartbeat(self) -> None:
        self.beats += 1
        self.headers()

    def headers(self) -> None:
        if self.first_header is None:
            self.first_header = self.clock() - self.started
            if self.header_callback is not None and self.first_header < self.policy.header_deadline_s:
                self.header_callback()

    def upstream_byte(self) -> None:
        if self.first_byte is None:
            self.first_byte = self.clock() - self.started

    def semantic(self, kind: str) -> None:
        self.headers()
        self.last_semantic = self.clock()
        if self.commit_at is None:
            self.commit_at = self.last_semantic - self.started
        if self.first_semantic is None:
            self.first_semantic = self.last_semantic - self.started
        self.tool |= kind == 'tool'
        self.completed |= kind == 'completion'

    def disconnect(self) -> None:
        if self.disconnect_time is None:
            self.disconnect_time = self.clock() - self.started
            self.cancel_source = 'downstream_disconnect'

    def deadline_hit(self) -> None:
        self.cancel_source = self.reason = 'router_deadline'

    def event(self, code: str, *, severity: str = 'INFO', **fields) -> None:
        data = dict(request_elapsed_ms=_ms(self.clock() - self.started), deadline_remaining_ms=_ms(self.remaining()),
                    provider_reserve_ms=_ms(self.reserve), attempt_budget_ms=_ms(self.attempt_budget),
                    dispatch_count=self.dispatches, same_pair_retry_count=self.pair_retries.total(), route_change_count=self.route_changes,
                    retry_count=max(0, self.dispatches - 1), provider_attempt_count=self.counts[self.provider], **fields)
        record_context_event({'category': 'recovery', 'source': 'session_continuity', 'event_code': code,
                              'severity': severity, 'provider_id': self.provider, 'leg_id': self.leg,
                              'message_redacted': code, 'context': data})

    def finish(self, status: int, mode: str) -> None:
        if self.finished:
            return
        self.finished = True
        self.replay_route = None
        if self.sent_provider:
            self.provider = self.sent_provider
        if status == 499 and not self.cancel_source:
            self.cancel_source = 'cancelled_unknown'
        if self.cancel_source == 'router_deadline':
            code = 'NH_REQUEST_DEADLINE_EXHAUSTED'
        elif self.disconnect_time is not None and self.first_header is None:
            code = 'NH_CLIENT_DISCONNECTED_PREHEADER'
        elif status >= 400:
            code = 'NH_REQUEST_RECOVERY_EXHAUSTED'
        else:
            code = 'NH_REQUEST_RECOVERY_SUCCEEDED' if self.dispatches > 1 else 'NH_REQUEST_COMPLETED'
        outcome = self.cancel_source or self.outcome
        if not outcome:
            if status < 400:
                outcome = 'recovered' if self.dispatches > 1 else 'success'
            elif self.commit_at is not None:
                outcome = 'post_commit_failure'
            elif self.reason == 'upstream_route_loop':
                outcome = 'route_loop'
            else:
                outcome = self.reason or 'no_candidate'
        self.event(code, recovery_mode=mode, recovery_outcome=outcome, status_code=status, first_header_ms=_ms(self.first_header),
                   first_upstream_headers_ms=_ms(self.upstream_headers_at), downstream_commit_ms=_ms(self.commit_at),
                   first_observed_semantic_ms=_ms(self.observed_semantic),
                   first_upstream_byte_ms=_ms(self.first_byte), first_semantic_content_ms=_ms(self.first_semantic),
                    downstream_idle_ms=_ms(self.clock() - (self.last_semantic if self.last_semantic is not None else self.started)),
                   heartbeat_count=self.beats, semantic_committed=self.first_semantic is not None,
                   tool_committed=self.tool, completed=self.completed, disconnect_detected_at_ms=_ms(self.disconnect_time),
                   cancellation_source=self.cancel_source, last_failure=self.reason)
