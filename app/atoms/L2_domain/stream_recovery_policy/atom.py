"""[ATOM] L2_domain/stream_recovery_policy — Validated selective named buffered recovery policies
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: JSON policies, client/provider/leg selectors -> Outputs: immutable StreamRecoveryPolicy
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass


DEFAULT_BUFFER_MAX_BYTES = 256 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class StreamRecoveryPolicy:
    name: str
    client_ids: tuple[str, ...] = ()
    leg_ids: tuple[str, ...] = ()
    max_bytes: int = DEFAULT_BUFFER_MAX_BYTES
    max_duration_s: float = 120.0
    max_retries: int = 1
    provider_ids: tuple[str, ...] = ()
    global_default: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', self.name):
            raise ValueError('stream recovery policy name must be a nonempty identifier (max 64 characters)')
        for field in ('client_ids', 'leg_ids', 'provider_ids'):
            values = getattr(self, field)
            if not isinstance(values, (tuple, list)) or any(
                not isinstance(v, str) or not v.strip() or v != v.strip() or '*' in v for v in values
            ):
                raise ValueError(f'{field} must contain exact nonempty identifiers without wildcards')
            if len(set(values)) != len(values):
                raise ValueError(f'{field} contains duplicate identifiers')
            object.__setattr__(self, field, tuple(values))
        scoped = bool(self.client_ids or self.leg_ids or self.provider_ids)
        if type(self.global_default) is not bool or scoped == self.global_default:
            raise ValueError('stream recovery requires selectors or explicit global=true, not both')
        if type(self.max_bytes) is not int or not 1 <= self.max_bytes <= 256 * 1024 * 1024:
            raise ValueError('max_bytes must be an integer in 1..268435456')
        if (isinstance(self.max_duration_s, bool) or not isinstance(self.max_duration_s, (int, float))
                or not math.isfinite(self.max_duration_s) or not 0 < self.max_duration_s <= 3600):
            raise ValueError('max_duration_s must be finite and in (0,3600]')
        if type(self.max_retries) is not int or not 0 <= self.max_retries <= 4:
            raise ValueError('max_retries must be an integer in 0..4')


def parse_stream_recovery_policies(raw: str) -> tuple[StreamRecoveryPolicy, ...]:
    try:
        values = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError('NH_STREAM_RECOVERY_POLICIES must be a JSON list') from exc
    if not isinstance(values, list):
        raise ValueError('NH_STREAM_RECOVERY_POLICIES must be a JSON list')
    policies = []
    fields = {'name', 'client_ids', 'leg_ids', 'provider_ids', 'global', 'max_bytes', 'max_duration_s', 'max_retries'}
    for value in values:
        if not isinstance(value, dict) or set(value) - fields or 'name' not in value:
            raise ValueError('stream recovery policy has unknown fields or missing name')
        policies.append(StreamRecoveryPolicy(global_default=value.pop('global', False), **value))
    if len({p.name for p in policies}) != len(policies):
        raise ValueError('stream recovery policy names must be unique')
    if sum(p.global_default for p in policies) > 1:
        raise ValueError('only one global stream recovery policy is allowed')
    return tuple(policies)


def select_stream_recovery_policy(
    policies: tuple[StreamRecoveryPolicy, ...], *, client_id: str, leg_id: str, provider_id: str = '',
) -> StreamRecoveryPolicy | None:
    fallback = None
    for p in policies:
        if not isinstance(p, StreamRecoveryPolicy):
            raise ValueError('stream_recovery_policies must contain StreamRecoveryPolicy values')
        if p.global_default:
            fallback = p
        elif ((not p.client_ids or client_id in p.client_ids) and (not p.leg_ids or leg_id in p.leg_ids)
              and (not p.provider_ids or provider_id in p.provider_ids)):
            return p
    return fallback
