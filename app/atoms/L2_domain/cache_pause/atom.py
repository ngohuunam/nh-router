"""[ATOM] L2_domain/cache_pause — Bounded low-cache pauses and exclusive recovery probes
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: provider, credential, generation, Retry-After, clock -> Outputs: delay or probe permission
"""
from __future__ import annotations

import math
import os
import re
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass

from app.atoms.L2_domain.error_script_custom_rules import parse_retry_after_seconds

CACHE_PAUSE_CODE = 'openai_low_cache_paused'
_DEFAULT_PAUSE_S = 60
_MAX_PAUSE_S = 3600
_PROBE_LEASE_S = 60
_MAX_ENTRIES = 4096
_DAY = r'(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat)'
_HTTP_DATE = re.compile(
    _DAY + r', \d{2} [A-Za-z]{3} \d{4} \d{2}:\d{2}:\d{2} GMT|'
    r'(?:Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday), \d{2}-[A-Za-z]{3}-\d{2} \d{2}:\d{2}:\d{2} GMT|'
    + _DAY + r' [A-Za-z]{3} [ \d]\d \d{2}:\d{2}:\d{2} \d{4}', re.ASCII,
)


@dataclass(frozen=True, slots=True)
class _Pause:
    until: float
    probing: bool = False


_lock = threading.Lock()
_pauses: dict[tuple[str, str, int], _Pause] = {}


def _seconds(raw: str) -> int | None:
    if raw.isascii() and raw.isdigit() and (digits := raw.lstrip('0')):
        if len(digits) > len(str(_MAX_PAUSE_S)):
            return _MAX_PAUSE_S
        return min(int(digits), _MAX_PAUSE_S)
    return None


def retry_after_seconds(response_headers: Mapping[str, str] | None, *, now: float | None = None) -> int | None:
    """Accept one positive Retry-After delta or HTTP date, rounding up to avoid early probes."""
    values = [str(v).strip(' \t') for k, v in (response_headers or {}).items() if k.lower() == 'retry-after']
    if len(values) == 1:
        raw = values[0]
        if delta := _seconds(raw):
            return delta
        if len(raw) <= 64 and _HTTP_DATE.fullmatch(raw):
            try:
                delta = parse_retry_after_seconds(response_headers, now=now, max_s=_MAX_PAUSE_S)
            except OSError:
                delta = None
            if delta is not None:
                return math.ceil(delta)
    return None


def pause_seconds(response_headers: Mapping[str, str] | None, *, now: float | None = None) -> int:
    delay = retry_after_seconds(response_headers, now=now)
    return delay or _seconds(os.getenv('NH_LOW_CACHE_PAUSE_S', '').strip()) or _DEFAULT_PAUSE_S


def _remaining(entry: _Pause | None, ts: float) -> int:
    return max(0, min(_MAX_PAUSE_S, math.ceil(entry.until - ts))) if entry else 0


def record_pause(pid: str, cid: str, gen: int, headers: Mapping[str, str] | None, *, now: float | None = None) -> int:
    ts = time.time() if now is None else now
    delay = pause_seconds(headers, now=ts)
    key = (pid, cid, gen)
    with _lock:
        previous = _pauses.pop(key, None)
        if len(_pauses) >= _MAX_ENTRIES:
            _pauses.pop(next(iter(_pauses)))
        until = ts + delay
        if previous and not previous.probing:
            until = max(previous.until, until)
        _pauses[key] = _Pause(until)
        return _remaining(_pauses[key], ts)


def pause_remaining(pid: str, cid: str, gen: int, *, now: float | None = None) -> int:
    ts = time.time() if now is None else now
    with _lock:
        return _remaining(_pauses.get((pid, cid, gen)), ts)


def acquire_probe(pid: str, cid: str, gen: int, *, now: float | None = None) -> bool:
    """Only a previously paused pair needs a lease. Abandoned probes expire automatically."""
    ts = time.time() if now is None else now
    key = (pid, cid, gen)
    with _lock:
        entry = _pauses.get(key)
        if entry is None:
            return True
        if entry.until > ts:
            return False
        _pauses.pop(key)
        _pauses[key] = _Pause(ts + _PROBE_LEASE_S, probing=True)
        return True


def probe_success(pid: str, cid: str, gen: int) -> None:
    key = (pid, cid, gen)
    with _lock:
        if (entry := _pauses.get(key)) and entry.probing:
            _pauses.pop(key)


def clear_pause_state() -> None:
    with _lock:
        _pauses.clear()
