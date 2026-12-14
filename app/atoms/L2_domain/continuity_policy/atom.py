"""[ATOM] L2_domain/continuity_policy — Validated ingress and dispatch limits
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: JSON, client ID -> Outputs: ContinuityPolicy
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import MappingProxyType
from typing import Mapping


from app.atoms.L0_foundation.stream_delivery import StreamDelivery
from app.config import get_settings


@dataclass(frozen=True, slots=True)
class ContinuityPolicy:
    enabled: bool = True
    client_idle_timeout_s: float | None = None
    first_content_deadline_s: float = 600
    header_deadline_s: float = 600
    idle_s: float = 600
    hard_deadline_s: float = 3600
    independent_provider_reserve_s: float = 0
    transport_margin_s: float = 15
    heartbeat_s: float = 0
    max_dispatches: int = 24
    providers: Mapping[str, float] = field(default_factory=dict)
    legs: Mapping[str, float] = field(default_factory=dict)
    stream: StreamDelivery | None = None

    def cap(self, provider: str, leg: str) -> float:
        return min(self.providers.get(provider, math.inf), self.legs.get(leg, math.inf))


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('Duplicate continuity key')
    return out


def _finite(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError('Non-finite number')
    return number


def load_continuity_object(raw: str | bytes) -> dict:
    try:
        obj = json.loads(raw, object_pairs_hook=_unique, parse_constant=_finite, parse_float=_finite)
    except (ValueError, RecursionError) as exc:
        raise ValueError('JSON không hợp lệ, trùng khóa hoặc chứa số không hữu hạn.') from exc
    if not isinstance(obj, dict):
        raise ValueError('Cần một đối tượng JSON.')
    return obj


def _seconds(value, *, zero=False):
    if type(value) not in (float, int) or not 0 <= value <= 86400 or (not zero and not value):
        raise ValueError('Invalid continuity duration')
    return value


def _profile(raw, caps):
    values = dict(raw)
    for key, value in raw.items():
        if key == 'enabled':
            if type(value) is not bool:
                raise ValueError('Expected boolean enabled')
        elif key == 'stream':
            values[key] = StreamDelivery.parse(value)
        elif key == 'max_dispatches':
            if type(value) is not int or not 1 <= value <= 24:
                raise ValueError('max_dispatches must be 1..24')
        elif key == 'client_idle_timeout_s' and value is None:
            continue
        elif isinstance(key, str) and key.endswith('_s') and key in ContinuityPolicy.__dataclass_fields__:
            _seconds(value, zero=key in ('transport_margin_s', 'heartbeat_s', 'independent_provider_reserve_s'))
        else:
            raise ValueError('Unknown continuity setting')
    p = ContinuityPolicy(**values)
    upper = p.hard_deadline_s
    if p.client_idle_timeout_s is not None:
        upper = min(upper, p.client_idle_timeout_s - p.transport_margin_s)
    first = min(upper, p.first_content_deadline_s)
    if p.independent_provider_reserve_s >= first or p.heartbeat_s >= min(first, p.header_deadline_s):
        raise ValueError('Invalid continuity margin, reserve or heartbeat interval')
    values.update(first_content_deadline_s=first, idle_s=min(upper, p.idle_s), header_deadline_s=min(first, p.header_deadline_s))
    if not p.enabled:
        values.update(heartbeat_s=0, independent_provider_reserve_s=0, max_dispatches=24)
    return ContinuityPolicy(**values, **caps)


@lru_cache(maxsize=8)
def _parse(raw: str):
    cfg = load_continuity_object(raw)
    if cfg.keys() - {'default', 'clients', 'providers', 'legs'}:
        raise ValueError('Invalid NH_SESSION_CONTINUITY')
    for group in cfg.values():
        if not isinstance(group, dict) or any(not k or k.strip() != k or '*' in k or len(k) > 256 for k in group):
            raise ValueError('Expected exact IDs and object settings')
    caps = {k: MappingProxyType({i: _seconds(v) for i, v in cfg.get(k, {}).items()}) for k in ('providers', 'legs')}
    default = cfg.get('default', {})
    if 'heartbeat_s' in default:
        raise ValueError('heartbeat_s requires explicit client opt-in')
    profiles = {'': _profile(default if 'default' in cfg else {'enabled': False}, caps)}
    for client, options in cfg.get('clients', {}).items():
        if not isinstance(options, dict):
            raise ValueError('Invalid client profile')
        profiles[client] = _profile({**default, **options}, caps)
    return profiles, 'default' in cfg


def resolve_policy(raw: str, client_id: str, override: Mapping | None = None) -> tuple[ContinuityPolicy, str]:
    profiles, has_default = _parse(raw)
    base = profiles['']
    if override is not None:
        policy, source = _profile(override, {'providers': base.providers, 'legs': base.legs}), 'client'
    elif client_id and client_id in profiles:
        policy, source = profiles[client_id], 'env_client'
    else:
        policy, source = base, 'env_default' if has_default else 'system'
    if policy.enabled and client_id in get_settings().responses_replay_clients:
        hard = min(policy.hard_deadline_s, 600)
        first = min(policy.first_content_deadline_s, hard)
        reserve = policy.independent_provider_reserve_s or min(60, first / 5)
        policy = replace(policy, hard_deadline_s=hard, first_content_deadline_s=first, idle_s=min(policy.idle_s, hard),
                         header_deadline_s=min(policy.header_deadline_s, first),
                         independent_provider_reserve_s=first / 2 if reserve >= first else reserve)
    return policy, source


def parse_policy(raw: str, client_id: str = '') -> ContinuityPolicy:
    return resolve_policy(raw, client_id)[0]
