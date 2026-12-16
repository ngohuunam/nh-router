"""[ATOM] L2_domain/stream_migration — Project legacy provider toggles and compare candidate stream limits
Layer: L2_domain
CLI: nhctl client continuity | Tool: none
Tx: none | Inputs: override, provider routes, applicable admin rules -> Outputs: proposal and route projections
"""
from __future__ import annotations

from collections.abc import Iterator
from math import isfinite

from app.atoms.L2_domain.continuity_policy import ContinuityPolicy, StreamDelivery
from app.atoms.L2_domain.stream_recovery_policy import (
    DEFAULT_BUFFER_MAX_BYTES, StreamRecoveryPolicy, select_stream_recovery_policy,
)

Route = tuple[str, str | None, int | None]
Rules = tuple[StreamRecoveryPolicy, ...]


def provider_stream_notice(provider: dict) -> dict:
    if not {'buffered_stream_recovery', 'buffered_stream_max_duration_s'}.intersection(provider.get('extra') or {}):
        return provider
    warning = ('Cấu hình đệm cũ chỉ áp dụng khi không có quy tắc quản trị khớp và hồ sơ chưa có stream. '
               'Kiểm tra từng tuyến bằng nhctl client continuity get <client_id> --json.')
    return {**provider, 'legacy_stream_warning': warning}


def plan_migration(override: dict | None, routes: list[Route], rules: Rules) -> tuple[dict | None, str]:
    if override and 'stream' in override:
        return override, 'already_migrated'
    if rules:
        return override, 'keep_admin'
    flagged = sorted({pid for pid, _, seconds in routes if seconds is not None})
    if not override or not override['enabled'] or not flagged:
        return override, 'keep_legacy'
    stream = StreamDelivery.parse({'mode': 'buffered', 'provider_ids': flagged})
    return {**override, 'stream': stream.as_dict()}, 'convert'


def _limits(p: ContinuityPolicy, route: Route, rule: StreamRecoveryPolicy | None) -> dict:
    pid, lid, seconds = route
    first = p.first_content_deadline_s if p.enabled else None
    dispatches = p.max_dispatches
    if rule is None and p.stream is None and seconds is not None:
        rule = StreamRecoveryPolicy('provider-buffered-recovery', provider_ids=(pid,), max_duration_s=seconds)
        source = 'provider_toggle'
    elif rule is not None:
        source = f'env:{rule.name}'
    else:
        source = 'profile' if p.stream is not None else 'default'
    buffered = rule is not None or (p.enabled and p.stream is not None and p.stream.buffers(pid))
    if rule is not None:
        first = min(first, rule.max_duration_s) if first is not None else rule.max_duration_s
        dispatches = min(dispatches, 1 + rule.max_retries)
    cap = p.cap(pid, lid or '')
    return dict(mode='buffered' if buffered else 'direct', source=source, first_s=first, max_dispatches=dispatches,
                attempt_cap_s=cap if isfinite(cap) else None, provider_cap_s=p.providers.get(pid), leg_cap_s=p.legs.get(lid or ''),
                max_bytes=rule.max_bytes if rule else (DEFAULT_BUFFER_MAX_BYTES if buffered else None),
                user_inactive='stop' if rule else 'error_script')


def _selected(cid: str, routes: list[Route], rules: Rules) -> Iterator[tuple[Route, StreamRecoveryPolicy | None]]:
    for route in routes:
        pid, lid, _ = route
        yield route, select_stream_recovery_policy(rules, client_id=cid, provider_id=pid, leg_id=lid or '')


def effective_streams(cid: str, routes: list[Route], rules: Rules, policy: ContinuityPolicy) -> list[dict]:
    return [dict(provider_id=route[0], leg_id=route[1], **_limits(policy, route, rule))
            for route, rule in _selected(cid, routes, rules)]


def compare_streams(cid: str, routes: list[Route], rules: Rules, before: ContinuityPolicy, after: ContinuityPolicy) -> list[dict]:
    rows = []
    for route, rule in _selected(cid, routes, rules):
        pid, lid, _ = route
        rows.append(dict(provider_id=pid, leg_id=lid, before=_limits(before, route, rule), after=_limits(after, route, rule)))
    return rows
