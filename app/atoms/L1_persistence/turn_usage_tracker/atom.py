"""[ATOM] L1_persistence/turn_usage_tracker — Per-prompt and per-session turn limit normalization and LRU+SQLite tracker
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: DbPath | None, session_id, turn_id, limit scalars -> Outputs: TurnUsageSnapshot, normalized limits
"""
from __future__ import annotations

import sqlite3
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError, parse_catalog_int
from app.atoms.L1_persistence.sqlite_lock_registry import canonical_db_key
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L1_persistence.turn_session_tracker import (
    TURN_LIMIT_SCOPES, SessionUsageSnapshot, TurnSessionStore, evict_lru_buckets,
    hydrate_usage_bucket, normalize_turn_limit_patterns, normalize_turn_limit_scope, record_bucket_hit,
)

_EMPTY_MAP: Mapping[Any, int] = MappingProxyType({})
_SCOPE_MAP = {"provider": "ep", "leg": "el", "credential": "ec"}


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
        if cur_max is None:
            return (None, None)
        return int(cur_max), default_allow_requests_per_turn(cur_max) if cur_allow is None else int(cur_allow)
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
    session_provider_counts: Mapping[str, int] = _EMPTY_MAP
    session_leg_counts: Mapping[str, int] = _EMPTY_MAP
    session_cred_counts: Mapping[str, int] = _EMPTY_MAP
    session_fp_counts: Mapping[tuple[str, str], int] = _EMPTY_MAP
    exhausted_session_providers: frozenset[str] = frozenset()
    exhausted_session_legs: frozenset[str] = frozenset()
    exhausted_session_creds: frozenset[str] = frozenset()
    uniform_session_count: int | None = None
    session_prior_turns: int = 0
    def _u(self, base: int, *, scope: str = "turn") -> int:
        eff = base + self.session_prior_turns if scope == "session" else base
        u = self.uniform_session_count if scope == "session" else self.uniform_count
        return max(eff, int(u)) if u is not None else eff
    def provider_used(self, provider_id: str, *, scope: str = "turn") -> int:
        counts = self.session_provider_counts if scope == "session" else self.provider_counts
        return self._u(int(counts.get(str(provider_id or ""), 0)), scope=scope)
    def leg_used(self, leg_id: str, *, scope: str = "turn") -> int:
        counts = self.session_leg_counts if scope == "session" else self.leg_counts
        return self._u(int(counts.get(str(leg_id or ""), 0)), scope=scope)
    def cred_used(self, cred_id: str, leg_id: str = "", key_fingerprint: str = "", *, scope: str = "turn") -> int:
        cc = self.session_cred_counts if scope == "session" else self.cred_counts
        fc = self.session_fp_counts if scope == "session" else self.fp_counts
        c = int(cc.get(str(cred_id or ""), 0))
        f = int(fc.get((str(leg_id or ""), str(key_fingerprint or "")), 0)) if key_fingerprint else 0
        return self._u(max(c, f), scope=scope)
    def is_provider_exhausted(self, pid: str, *, scope: str = "turn") -> bool:
        ex = self.exhausted_session_providers if scope == "session" else self.exhausted_providers
        return str(pid or "") in ex
    def is_leg_exhausted(self, lid: str, *, scope: str = "turn") -> bool:
        ex = self.exhausted_session_legs if scope == "session" else self.exhausted_legs
        return str(lid or "") in ex
    def is_cred_exhausted(self, cid: str, *, scope: str = "turn") -> bool:
        ex = self.exhausted_session_creds if scope == "session" else self.exhausted_creds
        return str(cid or "") in ex


def _freeze_turn_bucket(b: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        MappingProxyType(dict(b["p"])), MappingProxyType(dict(b["l"])),
        MappingProxyType(dict(b["c"])), MappingProxyType(dict(b["f"])),
        frozenset(b["ep"]), frozenset(b["el"]), frozenset(b["ec"]),
    )


def _combine_snap(tb: tuple[Any, ...] | None, sid: str, tid: str, sess: SessionUsageSnapshot) -> TurnUsageSnapshot:
    if tb is None:
        return TurnUsageSnapshot(
            session_id=sid, turn_id=tid, session_provider_counts=sess.provider_counts,
            session_leg_counts=sess.leg_counts, session_cred_counts=sess.cred_counts,
            session_fp_counts=sess.fp_counts, exhausted_session_providers=sess.exhausted_providers,
            exhausted_session_legs=sess.exhausted_legs, exhausted_session_creds=sess.exhausted_creds,
            session_prior_turns=sess.prior_session_turns,
        )
    return TurnUsageSnapshot(
        sid, tid, tb[0], tb[1], tb[2], tb[3], tb[4], tb[5], tb[6], None,
        sess.provider_counts, sess.leg_counts, sess.cred_counts, sess.fp_counts,
        sess.exhausted_providers, sess.exhausted_legs, sess.exhausted_creds, None, sess.prior_session_turns,
    )


def _norm_ids(session_id: str, turn_id: str, turn_source: str) -> tuple[str, str, bool]:
    sid, tid, src = str(session_id or "").strip(), str(turn_id or "").strip(), str(turn_source or "").strip()
    return sid, tid, (not sid or not tid or src == "fallback")


class TurnUsageStore:
    def __init__(self, *, max_entries: int = 4096, ttl_sec: float = 7200.0) -> None:
        self._lock = threading.RLock()
        self._max_entries, self._ttl_sec = max(1, int(max_entries)), max(1.0, float(ttl_sec))
        self._buckets: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
        self._watched_mem: set[str] = set()
        self._session = TurnSessionStore(max_entries=self._max_entries, ttl_sec=self._ttl_sec)
    def _drop_conn_key(self, db_k: str) -> None:
        with self._lock:
            self._watched_mem.discard(db_k)
            for k in [k for k in self._buckets if k[0] == db_k]:
                self._buckets.pop(k, None)
    def _with_bucket(
        self, db_path: DbPath | None, sid: str, tid: str, ts: float, *, store_always: bool, mutate: Any = None,
    ) -> tuple[Any, ...]:
        db_k, key = canonical_db_key(db_path), (canonical_db_key(db_path), sid, tid)
        with self._lock:
            if db_k.startswith("conn:") and isinstance(db_path, sqlite3.Connection) and db_k not in self._watched_mem:
                self._watched_mem.add(db_k)
                try:
                    weakref.finalize(db_path, self._drop_conn_key, db_k)
                except TypeError:
                    pass
            if (cur := self._buckets.get(key)) is not None and (ts - cur["t"]) <= self._ttl_sec and cur.get("ok", True):
                if mutate is not None:
                    mutate(cur)
                cur["t"] = ts
                self._buckets.move_to_end(key)
                return _freeze_turn_bucket(cur)
        sql = (
            "SELECT provider_id, leg_id, key_fingerprint FROM request_logs "
            "WHERE session_id = ? AND turn_id = ? AND status_code BETWEEN 200 AND 299"
        )
        hb, ok = hydrate_usage_bucket(db_path, sql, (sid, tid), ts)
        with self._lock:
            if (cur := self._buckets.get(key)) is not None and (ts - cur["t"]) <= self._ttl_sec:
                if ok:
                    for slot in ("p", "l", "f"):
                        for ek, ev in hb[slot].items():
                            cur[slot][ek] = max(cur[slot].get(ek, 0), ev)
                    cur["ok"] = True
                target = cur
            else:
                target = hb
                if ok or store_always:
                    self._buckets[key] = target
            if mutate is not None:
                mutate(target)
            target["t"] = ts
            evict_lru_buckets(self._buckets, ts, self._ttl_sec, self._max_entries)
            return _freeze_turn_bucket(target)
    def get_turn_usage(
        self, db_path: DbPath | None, session_id: str, turn_id: str,
        turn_source: str = "", session_source: str = "", *, history_turns: int = 0, now: float | None = None,
    ) -> TurnUsageSnapshot:
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        ts = time.time() if now is None else float(now)
        sess = self._session.get_session_usage(db_path, sid, session_source, history_turns=history_turns, now=ts)
        return _combine_snap(None if skip else self._with_bucket(db_path, sid, tid, ts, store_always=False), sid, tid, sess)
    def record_turn_success(
        self, db_path: DbPath | None, session_id: str, turn_id: str, *, provider_id: str, leg_id: str,
        cred_id: str = "", key_fingerprint: str = "", turn_source: str = "", session_source: str = "", now: float | None = None,
    ) -> TurnUsageSnapshot:
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        ts = time.time() if now is None else float(now)
        sess = self._session.record_session_success(
            db_path, sid, provider_id=provider_id, leg_id=leg_id, cred_id=cred_id,
            key_fingerprint=key_fingerprint, session_source=session_source, now=ts,
        )
        if skip:
            return _combine_snap(None, sid, tid, sess)
        pid, lid, cid, kfp = str(provider_id or ""), str(leg_id or ""), str(cred_id or ""), str(key_fingerprint or "")
        tb = self._with_bucket(db_path, sid, tid, ts, store_always=True, mutate=lambda b: record_bucket_hit(b, pid, lid, cid, kfp))
        return _combine_snap(tb, sid, tid, sess)
    def mark_turn_exhausted(
        self, db_path: DbPath | None, session_id: str, turn_id: str, *, scope: Literal["provider", "leg", "credential"],
        entity_id: str, turn_source: str = "", session_source: str = "",
        limit_scope: Literal["turn", "session"] = "turn", now: float | None = None,
    ) -> TurnUsageSnapshot:
        if scope not in _SCOPE_MAP:
            raise ValueError(f"Invalid turn limit scope: {scope!r}")
        if limit_scope not in TURN_LIMIT_SCOPES:
            raise ValueError(f"Invalid limit_scope: {limit_scope!r}")
        sid, tid, skip = _norm_ids(session_id, turn_id, turn_source)
        eid, ts = str(entity_id or "").strip(), time.time() if now is None else float(now)
        if limit_scope == "session":
            sess = self._session.mark_session_exhausted(
                db_path, sid, scope=scope, entity_id=eid, session_source=session_source, now=ts,
            )
            return _combine_snap(None if skip else self._with_bucket(db_path, sid, tid, ts, store_always=False), sid, tid, sess)
        sess = self._session.get_session_usage(db_path, sid, session_source=session_source, now=ts)
        b = None if (skip or not eid) else self._with_bucket(
            db_path, sid, tid, ts, store_always=True, mutate=lambda bk: bk[_SCOPE_MAP[scope]].add(eid),
        )
        return _combine_snap(b, sid, tid, sess)
    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._watched_mem.clear()
        self._session.reset()


_DEFAULT_TRACKER = TurnUsageStore()
get_turn_usage = _DEFAULT_TRACKER.get_turn_usage
record_turn_success = _DEFAULT_TRACKER.record_turn_success
mark_turn_exhausted = _DEFAULT_TRACKER.mark_turn_exhausted
reset_turn_usage_store = _DEFAULT_TRACKER.reset
