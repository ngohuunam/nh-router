"""[ATOM] L3_protocol_bridge/stream_recovery_budget — Shared buffered deadline, dispatch/byte limits and sidecar staging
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
from app.atoms.L2_domain.stream_recovery_policy import (
    StreamRecoveryPolicy, parse_stream_recovery_policies, select_stream_recovery_policy,
)
from app.config import get_settings


class StreamRecoveryLimit(RuntimeError):
    def __init__(self, kind: str) -> None:
        self.code = f'buffer_{kind}_limit'
        super().__init__(f'Buffered recovery {kind} limit exceeded')


class StreamRecoveryBudget:
    def __init__(self, policy: StreamRecoveryPolicy) -> None:
        self.policy = policy
        self.deadline = time.monotonic() + policy.max_duration_s
        self.upstream_bytes = 0
        self.output_bytes = 0
        self.client_bytes = 0
        self.attempts = 0
        self.retried: set[tuple[str, str]] = set()
        self.limit: StreamRecoveryLimit | None = None

    def remaining(self) -> float:
        value = self.deadline - time.monotonic()
        if value <= 0:
            self.fail('time')
        return value

    def fail(self, kind: str) -> None:
        self.limit = StreamRecoveryLimit(kind)
        raise self.limit

    def dispatch(self) -> None:
        self.remaining()
        if self.attempts >= 1 + self.policy.max_retries:
            self.fail('retry')
        self.attempts += 1

    def check(self) -> None:
        self.remaining()
        if self.upstream_bytes + self.output_bytes > self.policy.max_bytes:
            self.fail('byte')

    def add_upstream(self, count: int) -> None:
        self.upstream_bytes += count
        self.check()

    def add_output(self, count: int) -> None:
        self.output_bytes += count
        self.check()

    def failure_policy(
        self, cls: Any, script: Any, *, lid: str, cid: str, st: int, message: str, exc: Any, retry_count: int = 0,
    ) -> tuple[Any, Any]:
        terminal = bool(getattr(exc, 'sse_terminal', False))
        if cls.force_stop or self.limit is not None or cls.error_class in ('ssrf_blocked', 'turn_limit'):
            return replace(cls, force_stop=True), script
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
        if pair not in self.retried:
            self.retried.add(pair)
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


def resolve_stream_recovery(options: Any, client_id: str, selection: Any, enabled: bool) -> StreamRecoveryBudget | None:
    policies = options.stream_recovery_policies
    if policies is None:
        policies = parse_stream_recovery_policies(get_settings().stream_recovery_policies_json)
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import check_cand_turn_gate, filter_cand_turn_creds
    ts = time.time() if options.now_ts is None else options.now_ts
    first = next((c for c in selection.candidates if c.gate.allowed and c.provider is not None
        and check_cand_turn_gate(c, options, ts)[0] and filter_cand_turn_creds(c, options, ts)), None)
    if not enabled or first is None:
        return None
    from app.atoms.L3_protocol_bridge.upstream_exec_types import _f
    lid, pid = str(_f(first.leg, 'id', '')), str(_f(first.provider, 'id', ''))
    policy = select_stream_recovery_policy(policies, client_id=client_id, leg_id=lid, provider_id=pid)
    if policy is None and options.stream_recovery_policies is None:
        extra = _f(first.provider, 'extra', {})
        if _f(extra, 'buffered_stream_recovery') is True:
            policy = StreamRecoveryPolicy('provider-buffered-recovery', leg_ids=(lid,))
    return StreamRecoveryBudget(policy) if policy is not None else None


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


async def bounded_send(send: Any, recovery: StreamRecoveryBudget | None, *args: Any, **kwargs: Any) -> Any:
    if recovery is None:
        return await send(*args, **kwargs)
    try:
        recovery.dispatch()
        # Invalid/auth/policy 400s must not trigger the payload-changing RC11 retry in buffered recovery.
        kwargs['recovery_fn'] = lambda *a, **k: None
        kwargs['on_upstream_chunk'] = recovery.add_upstream
        with anyio.fail_after(recovery.remaining()):
            result = await send(*args, **kwargs)
        return result
    except (TimeoutError, StreamRecoveryLimit) as exc:
        if isinstance(exc, TimeoutError):
            recovery.limit = StreamRecoveryLimit('time')
        error = recovery.limit or exc
        tx = kwargs.get('tx')
        return None, 504 if error.code == 'buffer_time_limit' else 502, str(error), {}, error, tx, args[1], args[2], False, None, 0.0
