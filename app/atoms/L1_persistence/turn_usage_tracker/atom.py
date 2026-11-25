"""[ATOM] L1_persistence/turn_usage_tracker — Per-prompt turn limit normalization and LRU+SQLite turn counter
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: DbPath | None, session_id, turn_id, limit scalars -> Outputs: TurnUsageSnapshot, normalized limits
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, parse_catalog_int
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, resolve_db_path

_EMPTY_MAP: Mapping[Any, int] = MappingProxyType({})


def default_allow_requests_per_turn(max_turns: int) -> int:
    return max(1, int(max_turns) - 2)


def _opt_pos_int(v: Any, k: str) -> int | None:
    if v is None or (isinstance(v, str) and v.strip().lower() in {"", "none", "null"}):
        return None
    if (n := parse_catalog_int(v, k)) <= 0:
        raise CatalogValidationError(f"{k} must be >= 1")
    return n


def normalize_turn_limit_pair(
    max_val: Any = None, allow_val: Any = None, *, has_max: bool = False, has_allow: bool = False,
    cur_max: int | None = None, cur_allow: int | None = None,
) -> tuple[int | None, int | None]:
    if not has_max and not has_allow:
        return (None, None) if (cur_max is None and cur_allow is None) else (int(cur_max), int(cur_allow))
    m = _opt_pos_int(max_val, "max_requests_per_turn") if has_max else cur_max
    a = _opt_pos_int(allow_val, "allow_requests_per_turn") if has_allow else cur_allow
    if (has_max and m is None and not has_allow) or (has_allow and a is None and not has_max) or (m is None and a is None):
        return None, None
    if m is None and a is not None:
        m = a
    elif m is not None and a is None:
        a = default_allow_requests_per_turn(m)
    elif m is not None and has_max and not has_allow:
        use_def = cur_max is None or cur_allow is None or cur_allow == default_allow_requests_per_turn(cur_max)
        a = default_allow_requests_per_turn(m) if use_def else min(cur_allow, m)
    if a is None or m is None or a < 1 or a > m:
        raise CatalogValidationError(f"allow_requests_per_turn ({a}) must be in 1..{m}")
    return m, a


def normalize_turn_limit_patterns(raw: Any) -> list[str]:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return []
    try:
        val = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise CatalogValidationError("turn_limit_error_patterns must be a JSON array of strings") from exc
    if not isinstance(val, Sequence) or isinstance(val, (str, bytes)):
        raise CatalogValidationError("turn_limit_error_patterns must be a list of strings")
    out: list[str] = []
    seen: set[str] = set()
    for item in val:
        if not isinstance(item, str):
            raise CatalogValidationError("turn_limit_error_patterns items must be strings")
        if not (p := item.strip()) or p in seen:
            continue
        if len(p) > 200:
            raise CatalogValidationError("turn_limit_error_patterns item exceeds 200 chars")
        if p.startswith("re:"):
            try:
                re.compile(p[3:])
            except re.error as exc:
                raise CatalogValidationError(f"Invalid regex in turn_limit_error_patterns: {exc}") from exc
        seen.add(p)
        out.append(p)
        if len(out) > 32:
            raise CatalogValidationError("turn_limit_error_patterns supports at most 32 patterns")
    return out


@dataclass(frozen=True, slots=True)
class TurnUsageSnapshot:
    session_id: str = ""
    turn_id: str = ""
    provider_counts: Mapping[str, int] = _EMPTY_MAP
    leg_counts: Mapping[str, int] = _EMPTY_MAP
    cred_counts: Mapping[str, int] = _EMPTY_MAP
    fp_counts: Mapping[tuple[str, str], int] = _EMPTY_MAP
    exhausted_providers: frozenset[str] = frozenset()
    exhausted_legs: frozenset[str] = frozenset()
    exhausted_creds: frozenset[str] = frozenset()
    uniform_count: int | None = None

    def _u(self, base: int) -> int:
        return max(base, int(self.uniform_count)) if self.uniform_count is not None else base

    def provider_used(self, provider_id: str) -> int:
        return self._u(int(self.provider_counts.get(str(provider_id or ""), 0)))

    def leg_used(self, leg_id: str) -> int:
        return self._u(int(self.leg_counts.get(str(leg_id or ""), 0)))

    def cred_used(self, cred_id: str, leg_id: str = "", key_fingerprint: str = "") -> int:
        c = int(self.cred_counts.get(str(cred_id or ""), 0))
        f = int(self.fp_counts.get((str(leg_id or ""), str(key_fingerprint or "")), 0)) if key_fingerprint else 0
        return self._u(max(c, f))

    def is_provider_exhausted(self, pid: str) -> bool:
        return str(pid or "") in self.exhausted_providers

    def is_leg_exhausted(self, lid: str) -> bool:
        return str(lid or "") in self.exhausted_legs

    def is_cred_exhausted(self, cid: str) -> bool:
        return str(cid or "") in self.exhausted_creds


def _to_snap(b: Mapping[str, Any], sid: str, tid: str) -> TurnUsageSnapshot:
    return TurnUsageSnapshot(
        sid, tid, MappingProxyType(dict(b["p"])), MappingProxyType(dict(b["l"])),
        MappingProxyType(dict(b["c"])), MappingProxyType(dict(b["f"])),
        frozenset(b["ep"]), frozenset(b["el"]), frozenset(b["ec"]),
    )


def _db_key(db_path: DbPath | None) -> str:
    if db_path is None:
        return ":none:"
    return f"conn:{id(db_path)}" if isinstance(db_path, sqlite3.Connection) else str(resolve_db_path(db_path))


def _norm_ids(session_id: str, turn_id: str, turn_source: str) -> tuple[str, str, bool]:
    sid, tid, src = str(session_id or "").strip(), str(turn_id or "").strip(), str(turn_source or "").strip()
    return sid, tid, (not sid or not tid or src == "fallback")


class TurnUsageStore:
    def __init__(self, *, max_entries: int = 4096, ttl_sec: float = 7200.0) -> None:
        self._lock = threading.RLock()
        self._max_entries, self._ttl_sec = max(1, int(max_entries)), max(1.0, float(ttl_sec))
        self._buckets: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()

    def _evict_expired(self, ts: float) -> None:
        cutoff = ts - self._ttl_sec
        for k in [k for k, b in self._buckets.items() if b["t"] < cutoff]:
            self._buckets.pop(k, None)
        while len(self._buckets) > self._max_entries:
            self._buckets.popitem(last=False)

    def _hydrate_bucket(self, db_path: DbPath | None, sid: str, tid: str, ts: float) -> dict[str, Any]:
        b: dict[str, Any] = {"t": ts, "p": {}, "l": {}, "c": {}, "f": {}, "ep": set(), "el": set(), "ec": set()}
        if db_path is None or (
            not isinstance(db_path, sqlite3.Connection) and isinstance(t := resolve_db_path(db_path), Path) and not t.exists()
        ):
            return b
        try:
            with read_transaction(db_path) as conn:
                rows = conn.execute(
                    "SELECT provider_id, leg_id, key_fingerprint FROM request_logs "
                    "WHERE session_id = ? AND turn_id = ? AND status_code BETWEEN 200 AND 299", (sid, tid),
                ).fetchall()
        except sqlite3.Error:
            return b
        for pid_v, lid_v, kfp_v in rows:
            pid, lid, kfp = str(pid_v or ""), str(lid_v or ""), str(kfp_v or "")
            if pid:
                b["p"][pid] = b["p"].get(pid, 0) + 1
            if lid:
                b["l"][lid] = b["l"].get(lid, 0) + 1
            if lid and kfp:
                b["f"][(lid, kfp)] = b["f"].get((lid, kfp), 0) + 1
        return b

    def _get_or_hydrate(self, db_path: DbPath | None, sid: str, tid: str, ts: float) -> dict[str, Any]:
        key = (_db_key(db_path), sid, tid)
        if (b := self._buckets.get(key)) is not None and (ts - b["t"]) <= self._ttl_sec:
            b["t"] = ts
            self._buckets.move_to_end(key)
            return b
        self._buckets.pop(key, None)
        b = self._hydrate_bucket(db_path, sid, tid, ts)
        self._buckets[key] = b
        self._evict_expired(ts)
        return b

    def get_turn_usage(
        self, db_path: DbPath | None, session_id: str, turn_id: str, *, turn_source: str = "", now: float | None = None,
    ) -> TurnUsageSnapshot:
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        if skip:
            return TurnUsageSnapshot(session_id=sid, turn_id=tid)
        ts = time.time() if now is None else float(now)
        with self._lock:
            self._evict_expired(ts)
            return _to_snap(self._get_or_hydrate(db_path, sid, tid, ts), sid, tid)

    def record_turn_success(
        self, db_path: DbPath | None, session_id: str, turn_id: str, *, provider_id: str, leg_id: str,
        cred_id: str = "", key_fingerprint: str = "", turn_source: str = "", now: float | None = None,
    ) -> TurnUsageSnapshot:
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        if skip:
            return TurnUsageSnapshot(session_id=sid, turn_id=tid)
        ts = time.time() if now is None else float(now)
        pid, lid, cid, kfp = str(provider_id or ""), str(leg_id or ""), str(cred_id or ""), str(key_fingerprint or "")
        with self._lock:
            b = self._get_or_hydrate(db_path, sid, tid, ts)
            for slot, k in (("p", pid), ("l", lid), ("c", cid)):
                if k:
                    b[slot][k] = b[slot].get(k, 0) + 1
            if lid and kfp:
                b["f"][(lid, kfp)] = b["f"].get((lid, kfp), 0) + 1
            b["t"] = ts
            return _to_snap(b, sid, tid)

    def mark_turn_exhausted(
        self, db_path: DbPath | None, session_id: str, turn_id: str, *,
        scope: Literal["provider", "leg", "credential"], entity_id: str, turn_source: str = "", now: float | None = None,
    ) -> TurnUsageSnapshot:
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        eid = str(entity_id or "").strip()
        if skip or not eid:
            return TurnUsageSnapshot(session_id=sid, turn_id=tid)
        ts = time.time() if now is None else float(now)
        with self._lock:
            b = self._get_or_hydrate(db_path, sid, tid, ts)
            b[{"provider": "ep", "leg": "el", "credential": "ec"}[scope]].add(eid)
            b["t"] = ts
            return _to_snap(b, sid, tid)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


_DEFAULT_TRACKER = TurnUsageStore()
get_turn_usage = _DEFAULT_TRACKER.get_turn_usage
record_turn_success = _DEFAULT_TRACKER.record_turn_success
mark_turn_exhausted = _DEFAULT_TRACKER.mark_turn_exhausted
reset_turn_usage_store = _DEFAULT_TRACKER.reset
