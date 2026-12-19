"""[ATOM] L3_protocol_bridge/stream_recovery_budget — Stream byte accounting, sidecar staging and legacy policy adapter
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: StreamRecoveryPolicy, upstream IO, SidecarStore -> Outputs: bounded attempt state
"""
from __future__ import annotations

import time
from dataclasses import replace
from typing import Any

import anyio
import httpx

from app.atoms.L2_domain.error_script_evidence import classify_evidence
from app.atoms.L2_domain.cache_pause import pause_remaining
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L2_domain.stream_recovery_policy import (
    DEFAULT_BUFFER_MAX_BYTES, StreamRecoveryPolicy, parse_stream_recovery_policies, select_stream_recovery_policy,
)
from app.config import get_settings


class StreamRecoveryLimit(RuntimeError):
    def __init__(self, kind: str) -> None:
        self.code = f'buffer_{kind}_limit'
        super().__init__(f'Buffered recovery {kind} limit exceeded')


class StreamBuffer:
    def __init__(self, max_bytes: int = DEFAULT_BUFFER_MAX_BYTES) -> None:
        self.max_bytes = max_bytes
        self.upstream_bytes = 0
        self.output_bytes = 0
        self.client_bytes = 0
        self.limit: StreamRecoveryLimit | None = None

    def fail(self, kind: str) -> None:
        self.limit = StreamRecoveryLimit(kind)
        raise self.limit

    def check(self) -> None:
        if self.upstream_bytes + self.output_bytes > self.max_bytes:
            self.fail('byte')

    def add_upstream(self, count: int) -> None:
        self.upstream_bytes += count
        self.check()

    def add_output(self, count: int) -> None:
        self.output_bytes += count
        self.check()


class StreamRecoveryBudget(StreamBuffer):
    """Compatibility limits and failure policy for pre-profile callers."""
    def __init__(self, policy: StreamRecoveryPolicy, clock: Any = None) -> None:
        super().__init__(policy.max_bytes)
        self.policy = policy
        self.clock = clock or time.monotonic
        self.deadline = self.clock() + policy.max_duration_s
        self._request: RequestBudget | None = None
        self._standalone_attempts = 0
        self._standalone_retried: set[tuple[str, str]] = set()

    def remaining(self) -> float:
        value = self.deadline - self.clock()
        if value <= 0:
            self.fail('time')
        return value

    def bind(self, request: RequestBudget) -> None:
        self._request = request
        request.cap_dispatches(1 + self.policy.max_retries, 'buffer_retry_limit')

    @property
    def attempts(self) -> int:
        return self._request.dispatches if self._request is not None else self._standalone_attempts

    @property
    def retried(self) -> set[tuple[str, str]]:
        return set(self._request.pair_retries) if self._request is not None else self._standalone_retried

    def dispatch(self, cred_id: str = '') -> None:
        self.remaining()
        if self._request is not None:
            self._request.dispatch(cred_id)
            return
        if self.attempts >= 1 + self.policy.max_retries:
            self.fail('retry')
        self._standalone_attempts += 1

    def check(self) -> None:
        self.remaining()
        super().check()

    def failure_policy(
        self, cls: Any, script: Any, *, lid: str, cid: str, st: int, message: str, exc: Any, retry_count: int = 0,
    ) -> tuple[Any, Any]:
        terminal = bool(getattr(exc, 'sse_terminal', False))
        if cls.force_stop or self.limit is not None or cls.error_class in ('ssrf_blocked', 'turn_limit'):
            return replace(cls, force_stop=True), script
        if not terminal and cls.error_class == '4xx' and (
            st in (404, 405) or st == 403 and cls.failure_kind == 'client_not_allowed'):
            return cls, script
        if cls.failure_kind == 'upstream_route_loop':
            return replace(cls, force_next_leg=True), script
        if terminal:
            cause = getattr(exc, 'terminal_error', None) or {'code': str(getattr(exc, 'code', '')), 'message': message}
            evidence = classify_evidence(cause)
        else:
            evidence = classify_evidence(message, http_status=st)
        relay = st == 400 and not terminal and evidence.relay and cls.failure_kind == 'upstream_relay_error'
        denied = (400 <= st < 500 and not relay) or 400 <= evidence.status < 500
        transient = not denied and (
            relay or (terminal and evidence.status >= 500 and evidence.wire_code == 'server_error')
            or (not terminal and (st >= 500 or isinstance(exc, (TimeoutError, httpx.TransportError))))
        )
        if not transient:
            return replace(cls, force_stop=True), script
        pair = (lid, cid)
        steps = [{'action': 'next_leg'}]
        if not retry_count and pair not in self.retried:
            if self._request is None:
                self._standalone_retried.add(pair)
            steps.insert(0, {'action': 'retry', 'times': retry_count + 1, 'delay_ms': 0})
        return replace(cls, force_stop=False, force_next_leg=False), {
            cls.error_class: steps, 'auto_lock_keys': False,
        }


class StagedSidecar:
    def __init__(self, store: Any) -> None:
        self.store = store
        self.pending: dict[str, tuple[bytes, float] | None] = {}

    def get_bytes(self, key: str) -> bytes | None:
        if key in self.pending:
            item = self.pending[key]
            return item[0] if item is not None else None
        return self.store.get_bytes(key) if self.store is not None else None

    def set_bytes(self, key: str, data: bytes, ttl_s: float = 3600.0) -> None:
        self.pending[key] = (data, ttl_s)

    def delete(self, key: str) -> None:
        self.pending[key] = None

    def apply(self) -> None:
        if self.store is not None:
            for key, value in self.pending.items():
                if value is None:
                    self.store.delete(key)
                else:
                    self.store.set_bytes(key, value[0], ttl_s=value[1])
        self.pending.clear()
        if callable(commit := getattr(self.store, 'commit_response', None)):
            commit()


def resolve_stream_recovery(options: Any, client_id: str, selection: Any, enabled: bool) -> StreamBuffer | None:
    if not enabled:
        return None
    policies = options.stream_recovery_policies
    if policies is None:
        policies = parse_stream_recovery_policies(get_settings().stream_recovery_policies_json)
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import check_cand_turn_gate, filter_cand_turn_creds
    from app.atoms.L3_protocol_bridge.upstream_exec_types import _cid, _f
    ts = time.time() if options.now_ts is None else options.now_ts
    paused = set()
    for first in selection.candidates:
        pid = _f(first.provider, 'id', '')
        if not first.gate.allowed or first.provider is None or pid in paused:
            continue
        if ((guard := _f(first, 'cache_guard')) and guard.reason()) or not check_cand_turn_gate(first, options, ts)[0]:
            continue
        creds = filter_cand_turn_creds(first, options, ts)
        if any(not pause_remaining(pid, _cid(c), int(_f(c, 'key_generation') or _f(first.leg, 'key_generation') or 1),
                                   now=options.now_ts) for c in creds):
            break
        if creds:
            paused.add(pid)
    else:
        return None
    lid, pid = str(_f(first.leg, 'id', '')), str(_f(first.provider, 'id', ''))
    policy = select_stream_recovery_policy(policies, client_id=client_id, leg_id=lid, provider_id=pid)
    if policy is None and options.stream_recovery_policies is None:
        profile = getattr(options.continuity, 'policy', None)
        if profile is not None and profile.stream is not None:
            return StreamBuffer() if profile.enabled and profile.stream.buffers(pid) else None
        extra = _f(first.provider, 'extra', {})
        if _f(extra, 'buffered_stream_recovery') is True:
            seconds = _f(extra, 'buffered_stream_max_duration_s')
            if type(seconds) is not int or not 1 <= seconds <= 3600:
                seconds = 240
            policy = StreamRecoveryPolicy('provider-buffered-recovery', leg_ids=(lid,), max_duration_s=seconds)
    continuity = options.continuity
    clock = continuity.clock if continuity is not None else time.monotonic
    return StreamRecoveryBudget(policy, clock=clock) if policy is not None else None


def prepare_bounded_wire(prepare: Any, **kwargs: Any) -> Any:
    recovery = kwargs['opts'].stream_recovery_budget
    if recovery is not None:
        from app.atoms.L3_protocol_bridge.codex_token_refresh import is_codex_upstream
        from app.atoms.L3_protocol_bridge.outbound_translator import OutboundClientError
        from protocol_bridge import InvalidProtocolPayloadError
        from app.atoms.L3_protocol_bridge.upstream_exec_types import _f
        cred, provider = kwargs['cred'], kwargs['cand'].provider
        if is_codex_upstream(str(_f(provider, 'base_url', '')), str(_f(cred, 'cred_type', '')), _f(cred, 'oauth_meta', {})):
            raise OutboundClientError(InvalidProtocolPayloadError(
                'Buffered recovery does not support synchronous Codex OAuth refresh',
                code='buffer_unsupported_credential', http_status=400))
    result = prepare(**kwargs)
    if recovery is not None and not result[4]:
        raise OutboundClientError(InvalidProtocolPayloadError(
            'Buffered recovery requires upstream SSE support',
            code='buffer_requires_upstream_stream', http_status=400))
    return result


def charge_dispatch(opts: Any, cred_id: str) -> None:
    recovery = opts.stream_recovery_budget
    if isinstance(recovery, StreamRecoveryBudget):
        if opts.continuity is not None and recovery._request is not opts.continuity:
            recovery.bind(opts.continuity)
        recovery.dispatch(cred_id)
    elif opts.continuity is not None:
        opts.continuity.dispatch(cred_id)


async def bounded_send(send: Any, recovery: StreamBuffer | None, *args: Any, **kwargs: Any) -> Any:
    if recovery is None:
        return await send(*args, **kwargs)
    try:
        # Invalid/auth/policy 400s must not trigger the payload-changing RC11 retry in buffered recovery.
        kwargs['recovery_fn'] = None
        kwargs['on_upstream_chunk'] = recovery.add_upstream
        if not isinstance(recovery, StreamRecoveryBudget):
            return await send(*args, **kwargs)
        with anyio.fail_after(recovery.remaining()):
            return await send(*args, **kwargs)
    except (TimeoutError, StreamRecoveryLimit) as exc:
        if isinstance(exc, TimeoutError):
            if not isinstance(recovery, StreamRecoveryBudget):
                raise
            recovery.limit = StreamRecoveryLimit('time')
        error = recovery.limit or exc
        tx = kwargs.get('tx')
        return None, 504 if error.code == 'buffer_time_limit' else 502, str(error), {}, error, tx, args[1], args[2], False, None, 0.0
