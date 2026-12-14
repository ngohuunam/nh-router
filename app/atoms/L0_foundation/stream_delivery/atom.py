"""[ATOM] L0_foundation/stream_delivery — Immutable stream mode and exact provider scope
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: mapping -> Outputs: StreamDelivery, JSON object
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StreamDelivery:
    mode: str = 'direct'
    provider_ids: tuple[str, ...] = ()

    def buffers(self, provider_id: str) -> bool:
        return self.mode == 'buffered' and (not self.provider_ids or provider_id in self.provider_ids)

    def as_dict(self) -> dict:
        data: dict = {'mode': self.mode}
        if self.provider_ids:
            data['provider_ids'] = list(self.provider_ids)
        return data

    @classmethod
    def parse(cls, raw: Mapping) -> StreamDelivery:
        if not isinstance(raw, Mapping) or raw.keys() - {'mode', 'provider_ids'}:
            raise ValueError('Invalid stream profile')
        mode = raw.get('mode', 'direct')
        if mode not in ('direct', 'buffered'):
            raise ValueError('Invalid stream mode')
        if 'provider_ids' not in raw:
            return cls(mode)
        ids = raw['provider_ids']
        if mode != 'buffered' or not isinstance(ids, (list, tuple)) or not ids:
            raise ValueError('Expected a nonempty provider list for buffered mode')
        if any(not isinstance(i, str) or not i or i.strip() != i or '*' in i or len(i) > 256 for i in ids) or len(set(ids)) != len(ids):
            raise ValueError('Expected unique exact provider IDs')
        return cls(mode, tuple(ids))
