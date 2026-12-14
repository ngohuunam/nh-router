"""[ATOM] L2_domain/cache_hit_guard — Bounded cache-hit windows for scoped leg gates
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: route scope, completed usage -> Outputs: gate reason
"""
from __future__ import annotations

import sqlite3
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from app.atoms.L1_persistence.sqlite_lock_registry import DbPath, canonical_db_key


@dataclass(slots=True)
class _Window:
    size: int
    threshold: int
    reset_after: int
    samples: deque[tuple[int, int]] = field(default_factory=deque)
    blocked: bool = False
    streak: int = 0

    def observe(self, target: bool, cached: int, total: int) -> None:
        if self.blocked:
            # The guarded leg cannot receive new calls. Count healthy fallback completions too.
            self.streak = self.streak + 1 if cached * 2 > total else 0
            if self.streak >= self.reset_after:
                self.samples.clear()
                self.streak = 0
                self.blocked = False
            return
        if not target:
            return
        self.samples.append((cached, total))
        if len(self.samples) > self.size:
            self.samples.popleft()
        if len(self.samples) == self.size:
            hits = sum(c for c, _ in self.samples)
            inputs = sum(n for _, n in self.samples)
            self.blocked = hits * 100 < inputs * self.threshold


@dataclass(frozen=True, slots=True)
class CacheHitGuard:
    db: str
    client: str
    template: str
    leg: str
    hooks: tuple[str, ...]

    @classmethod
    def bind(cls, db: DbPath | sqlite3.Connection | None, client: str, template: str, leg: str,
             hooks: tuple[str, ...]) -> CacheHitGuard | None:
        if not hooks or not client:
            return None
        return cls(canonical_db_key(db), client, template, leg, hooks)

    def reason(self) -> str:
        with _LOCK:
            active = [f'<{w.threshold}%/{w.size} req (reset {w.streak}/{w.reset_after})'
                      for w in _STATE.get(self, ()) if w.blocked]
        return 'cache_hit_guard: ' + ', '.join(active) if active else ''


_LOCK = Lock()
_MAX_ENTRIES = 4096
_STATE: OrderedDict[CacheHitGuard, tuple[_Window, ...]] = OrderedDict()


def record_cache_usage(selection: Any, leg_id: str, usage: Any) -> None:
    """Called once per successful response, never per attempt, SSE chunk or simulation."""
    cached = getattr(usage, 'cached_tokens', None)
    total = getattr(usage, 'input_tokens', None)
    if type(cached) is not int or type(total) is not int or total <= 0 or not 0 <= cached <= total:
        return
    guards = {g for c in getattr(selection, 'candidates', ()) if (g := getattr(c, 'cache_guard', None))}
    if not guards or not leg_id:
        return
    with _LOCK:
        for guard in guards:
            target = guard.leg == leg_id
            windows = _STATE.get(guard)
            if windows is None:
                if not target:
                    continue
                if len(_STATE) >= _MAX_ENTRIES:
                    _STATE.popitem(last=False)
                windows = (_Window(5, 30, 8), _Window(8, 40, 10))
                _STATE[guard] = windows
            _STATE.move_to_end(guard)
            for window in windows:
                window.observe(target, cached, total)
