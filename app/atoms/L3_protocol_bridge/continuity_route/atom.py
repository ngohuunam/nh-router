"""[ATOM] L3_protocol_bridge/continuity_route — Gate-preserving request-local failover
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: selection and budget -> Outputs: eligible candidates, bounded attempt scope
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import is_dataclass, replace
from types import SimpleNamespace

from app.atoms.L0_foundation.log_correlation import get_log_context, record_context_event
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L2_domain.capability_and_gate import is_paused_gate_reason
from app.atoms.L2_domain.session_continuity import BudgetLimit, RequestBudget
from app.atoms.L2_domain.turn_limit_policy import (
    build_turn_limit_400_payload, classify_turn_limit_gate_reason, is_leg_stop_on_turn_limit, resolve_reactive_exhaust_target,
)
from app.atoms.L3_protocol_bridge.bridge_error_response import infrastructure_error
from app.atoms.L2_domain.cache_pause import CACHE_PAUSE_CODE
from app.atoms.L3_protocol_bridge.replay_route import ReplayRoute
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget
from app.atoms.L3_protocol_bridge.upstream_attempt_io import check_cand_turn_gate, filter_cand_turn_creds
from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace, _cid, _f

def _gate(cand, opts, ts, excluded):
    if not cand.gate.allowed:
        return (), cand.gate.reason, bool(classify_turn_limit_gate_reason(cand.gate.reason))
    if (guard := _f(cand, 'cache_guard')) and (reason := guard.reason()):
        return (), reason, False
    ok, reason = check_cand_turn_gate(cand, opts, ts)
    if not ok:
        return (), reason, True
    creds = tuple(c for c in filter_cand_turn_creds(cand, opts, ts) if _cid(c) not in excluded)
    return creds if cand.provider is not None else (), 'No usable credentials', False


def has_backup(candidates, provider, opts, ts, excluded, loops, replay=None):
    # Mirror eligible_candidate's provider pauses without consuming them for the real traversal.
    paused, quota = (replay.paused.copy(), replay.quota_paused) if replay is not None else (set(), ())
    for cand in candidates:
        if not cand.gate.allowed and is_paused_gate_reason(cand.gate.reason):
            continue
        creds, _, turn_limit = _gate(cand, opts, ts, excluded)
        if turn_limit and is_leg_stop_on_turn_limit(cand.leg):
            return False
        other = str(_f(cand.provider, 'id', ''))
        if not creds or not other or other == provider or other in loops or other in paused or other in quota:
            continue
        if replay is None:
            return True
        available = replay.available_credentials(cand, creds)
        if not available:
            paused.add(other)
        elif replay.can_backup(cand, available[0]):
            return True
    return False


def eligible_candidate(cand, opts, ts, excluded, attempts, template):
    replay = getattr(_f(opts, 'continuity'), 'replay_route', None)
    if replay is not None and _f(cand.provider, 'id', '') in replay.quota_paused:
        return None, None
    creds, reason, turn_limit = _gate(cand, opts, ts, excluded)
    if creds and replay is not None:
        if not (creds := replay.available_credentials(cand, creds, record=True)):
            replay.paused.add(_f(cand.provider, 'id'))
            return None, None
    if not creds:
        if not cand.gate.allowed and is_paused_gate_reason(reason):
            return None, None
        ctx, ano = get_log_context(), len(attempts) + 1
        uid = f'{ctx.request_id}:a{ano}' if ctx is not None and ctx.request_id else ''
        lid = str(_f(cand.leg, 'id', ''))
        attempts.append(AttemptTrace(ano, lid, str(_f(cand.provider, 'id', '')), str(_f(cand.leg, 'model_id', '')),
            attempt_kind='gate_blocked', gate_reason=reason, timestamp=ts, attempt_uid=uid,
            matched_window_id=str(cand.gate.matched_window_id or '')))
        if turn_limit and is_leg_stop_on_turn_limit(cand.leg):
            return None, build_turn_limit_400_payload(reason, leg_id=lid, template_name=template)
        return None, None
    if creds != tuple(cand.credentials):
        cand = replace(cand, credentials=creds, initial_cred=creds[0]) if is_dataclass(cand) else SimpleNamespace(
            leg=cand.leg, provider=cand.provider, gate=cand.gate, credentials=creds, initial_cred=creds[0],
            chain_enabled=_f(cand, 'chain_enabled', True), hook_time_locks=_f(cand, 'hook_time_locks', ()),
            cache_guard=_f(cand, 'cache_guard'),
            hook_ua_mode=_f(cand, 'hook_ua_mode'), hook_user_agent=_f(cand, 'hook_user_agent'),
            hook_headers=_f(cand, 'hook_headers', {}), hook_ids=_f(cand, 'hook_ids', ()))
    return cand, None


def record_gate_block(attempts, cand, reason, ts, cred_id=''):
    ctx, ano = get_log_context(), len(attempts) + 1
    uid = f'{ctx.request_id}:a{ano}' if ctx is not None and ctx.request_id else ''
    attempts.append(AttemptTrace(ano, str(_f(cand.leg, 'id', '')), str(_f(cand.provider, 'id', '')),
        str(_f(cand.leg, 'model_id', '')), cred_id, attempt_kind='gate_blocked', gate_reason=reason,
        timestamp=ts, attempt_uid=uid, matched_window_id=str(cand.gate.matched_window_id or '')))


class RouteGuard:
    def __init__(self, opts, inbound):
        self.budget = opts.continuity or RequestBudget.for_client(_f(inbound, 'client_id', ''))
        recovery = _f(opts, 'stream_recovery_budget')
        if isinstance(recovery, StreamRecoveryBudget):
            recovery.bind(self.budget)
        self.stream = bool(_f(inbound, 'route_stream_flag', False))
        self.proto = _f(inbound, 'src_proto', 'openai')
        self.replay = ReplayRoute(inbound, opts, self.budget)
        self.budget.replay_route = self.replay
        self.backup = False

    def skip(self, pid, lid, tail, opts, ts, excluded):
        b = self.budget
        reserve_dispatch = (self.stream or self.replay.enabled) and b.policy.enabled and b.dispatches_left == 1
        self.backup = bool((b.policy.independent_provider_reserve_s or reserve_dispatch)
                           and has_backup(tail, pid, opts, ts, excluded, b.loops, self.replay))
        if pid in self.replay.paused:
            reason = 'paused_provider_in_request'
        elif b.skip(pid, self.backup, lid):
            reason = 'route_loop' if pid in b.loops else 'provider_reserve'
        elif reserve_dispatch and self.backup and pid == b.sent_provider:
            reason = 'dispatch_reserve'
        else:
            return False
        b.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason=reason, skipped_leg_id=lid)
        return True

    def reserve_last(self, directive, lid, cid, tail, opts, ts, excluded):
        b = self.budget
        if not ((self.stream or self.replay.enabled) and b.policy.enabled and b.dispatches_left == 1):
            return False
        if not has_backup(tail, b.provider, opts, ts, excluded, b.loops, self.replay):
            return False
        if directive == 'retry' and not b.pair_retries[lid, cid] and not self.replay.enabled:
            b.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason='insufficient_backup_dispatch')
            return False
        b.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason='dispatch_reserve', skipped_leg_id=lid)
        return True

    def resend_gate(self, cand, opts, ts, cur, excluded, attempts, template):
        """BUG-01: gate the pair about to be resent on live usage. A blocked gate charges no dispatch."""
        self.budget.check_dispatch()
        creds = tuple(c for c in filter_cand_turn_creds(cand, opts, ts) if _cid(c) not in excluded)
        ok, reason = check_cand_turn_gate(cand, opts, ts)
        if ok and any(_cid(c) == cur.current_cred_id for c in creds):
            return True, None
        lid = str(_f(cand.leg, 'id', ''))
        why = reason or 'Key hết lượt prompt (upstream chặn)'
        record_gate_block(attempts, cand, why, ts, cur.current_cred_id)
        stop = build_turn_limit_400_payload(why, leg_id=lid, template_name=template) if is_leg_stop_on_turn_limit(cand.leg) else None
        return False, stop

    def failure_cursor(self, cur):
        # The script step adds one. Account for nested RC11 sends and ignore pre-dispatch failures in the total.
        b, retries = self.budget, cur.key_retry_count
        retries = max(retries, b.pair_retries[cur.leg_id, cur.current_cred_id]) if self.stream else retries
        return replace(cur, key_retry_count=retries, total_attempts=max(0, b.dispatches - 1))

    @asynccontextmanager
    async def attempt(self, pid, lid):
        b = self.budget
        b.begin(pid, lid, self.backup)
        b.check_dispatch()
        timer = asyncio.timeout(b.attempt_remaining())

        def release_header_limit():
            if not timer.expired():
                timer.reschedule(asyncio.get_running_loop().time() + b.attempt_remaining())

        try:
            async with timer:
                if b.policy.enabled and b.header_end < min(b.attempt_end, b.first_end):
                    b.header_callback = release_header_limit
                yield
        except TimeoutError as exc:
            if timer.expired():
                raise BudgetLimit() from exc
            raise
        finally:
            b.header_callback = None

    def limited(self, exc, fail):
        b = self.budget
        b.failed(exc.code)
        if exc.code == 'client_disconnected':
            raise asyncio.CancelledError
        if exc.code == 'router_deadline':
            if b.remaining() <= 0:
                b.deadline_hit()
            else:
                b.pressured.add(b.provider)
                b.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason='attempt_timeout')
                return None
        status = 504 if exc.code == 'router_deadline' else 502
        return fail(status, 'final_error', 'timeout' if status == 504 else '5xx', exc.code,
                    infrastructure_error(self.proto, status, exc.code))

    def relay_body(self, cls, status, body):
        if status == 502 and cls.failure_kind in ('upstream_route_loop', 'upstream_relay_error'):
            code = 'request_loop_detected' if cls.failure_kind == 'upstream_route_loop' else 'upstream_error'
            return infrastructure_error(self.proto, status, code)
        return body

    def exclude(self, excluded, dec, cls, cand, cred):
        if cls.failure_kind == CACHE_PAUSE_CODE:
            self.replay.paused.add(self.budget.provider)
            excluded.add(_cid(cred))
        elif cls.failure_kind == 'provider_quota_exhausted':
            pid = str(_f(cand.provider, 'id', '') or self.budget.provider)
            if pid:
                self.replay.quota_paused.add(pid)
        for mut in dec.mutations:
            if mut.applied and mut.target_status in ('dead', 'cooldown', 'reauth_required', 'disabled'):
                excluded.add(mut.cred_id)
        if cls.failure_kind == 'turn_limit_reached':
            if resolve_reactive_exhaust_target(cand.provider, cand.leg, cred)[0] == 'credential':
                excluded.add(_cid(cred))

    def exhausted(self, fail, selection, last_cap_err, last_resp_err_body, last_err, secrets):
        if self.replay.delay and not self.budget.dispatches:
            return fail(429, 'final_error', '429', CACHE_PAUSE_CODE, rh={'retry-after': str(self.replay.delay)})
        if self.replay.blocked and not self.budget.dispatches:
            code = 'replay_blocked'
            return fail(400, 'client_4xx', '4xx', code, {'error': {'code': code, 'message': self.replay.blocked}})
        if not self.budget.dispatches and last_cap_err is not None:
            em = sanitize_error_message(last_cap_err, known_secrets=secrets)
            return fail(last_cap_err.http_status, 'client_4xx', '4xx', em, last_cap_err.to_error_dict())
        if last_resp_err_body is not None:
            return fail(502, 'final_error', '5xx', last_err or 'Upstream protocol payload invalid', last_resp_err_body)
        msg = selection.reason or 'All candidate legs blocked'
        return fail(503, 'gate_blocked_all', '503', msg, {'error': {'message': msg, 'code': 'gate_blocked_all'}})

    def capability_failure(self, attempts, cand, exc, secrets, ts):
        ctx, ano = get_log_context(), len(attempts) + 1
        uid = f'{ctx.request_id}:a{ano}' if ctx is not None and ctx.request_id else ''
        attempts.append(AttemptTrace(ano, _f(cand.leg, 'id'), _f(cand.provider, 'id'), _f(cand.leg, 'model_id'),
            dst_proto=str(_f(cand.provider, 'protocol', '')), attempt_kind='gate_blocked', gate_reason='capability_violation',
            error_class='4xx', error_message=sanitize_error_message(exc, known_secrets=secrets), script_action='next_leg',
            timestamp=ts, attempt_uid=uid, matched_window_id=str(cand.gate.matched_window_id or '')))

    def rc11_callback(self, trace, secrets, url, tr, stream, dst):
        def record(status, error, headers, payload, ms):
            message = sanitize_error_message(error, known_secrets=secrets)
            trace(status, '4xx', message, 'rc11_retry', False, url, tr.tx.action_suffix if tr else '',
                  headers, payload, stream, '', ms, dst)
            record_context_event({'severity': 'INFO', 'category': 'recovery', 'event_code': 'NH_RC11_RECOVERY_APPLIED',
                                  'source': 'upstream_http_executor', 'leg_id': self.budget.leg, 'provider_id': self.budget.provider,
                                  'message_redacted': 'RC11 400 recovery retry triggered'})
        return record
