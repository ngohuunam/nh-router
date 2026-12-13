"""[ATOM] L2_domain/continuity_policy — Validated ingress and dispatch limits
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: JSON, client ID -> Outputs: ContinuityPolicy
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from types import MappingProxyType
from typing import Mapping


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

    def cap(self, provider: str, leg: str) -> float:
        return min(self.providers.get(provider, math.inf), self.legs.get(leg, math.inf)) if self.enabled else math.inf


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('Duplicate continuity key')
    return out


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
        elif key == 'max_dispatches':
            if type(value) is not int or not 1 <= value <= 24:
                raise ValueError('max_dispatches must be 1..24')
        elif key.endswith('_s') and key in ContinuityPolicy.__dataclass_fields__:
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
    cfg = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(cfg, dict) or cfg.keys() - {'default', 'clients', 'providers', 'legs'}:
        raise ValueError('Invalid NH_SESSION_CONTINUITY')
    for group in cfg.values():
        if not isinstance(group, dict) or any(not k or k.strip() != k or '*' in k or len(k) > 256 for k in group):
            raise ValueError('Expected exact IDs and object settings')
    caps = {k: MappingProxyType({i: _seconds(v) for i, v in cfg.get(k, {}).items()}) for k in ('providers', 'legs')}
    default = cfg.get('default', {})
    if 'heartbeat_s' in default:
        raise ValueError('heartbeat_s requires explicit client opt-in')
    profiles = {'': _profile(default, caps)}
    for client, options in cfg.get('clients', {}).items():
        if not isinstance(options, dict):
            raise ValueError('Invalid client profile')
        profiles[client] = _profile({**default, **options}, caps)
    return profiles


def parse_policy(raw: str, client_id: str = '') -> ContinuityPolicy:
    profiles = _parse(raw)
    return profiles.get(client_id, profiles[''])
