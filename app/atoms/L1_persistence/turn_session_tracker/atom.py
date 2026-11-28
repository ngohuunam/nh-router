"""[ATOM] L1_persistence/turn_session_tracker — Session-scope turn limit LRU+SQLite tracker and pattern/scope normalizers
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: DbPath | None, session_id, patterns/scope -> Outputs: SessionUsageSnapshot, validated scope/patterns
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L1_persistence.sqlite_lock_registry import canonical_db_key
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, resolve_db_path

TURN_LIMIT_SCOPES: tuple[str, ...] = ("turn", "session")
_EMPTY_MAP: Mapping[Any, int] = MappingProxyType({})
_SCOPE_MAP = {"provider": "ep", "leg": "el", "credential": "ec"}


def normalize_turn_limit_scope(raw: Any, *, default: str | None = "turn") -> Literal["turn", "session"]:
    if raw is None:
        if default in TURN_LIMIT_SCOPES:
            return cast(Literal["turn", "session"], default)
        raise CatalogValidationError("turn_limit_scope must be 'turn' or 'session'")
    if isinstance(raw, bool) or not isinstance(raw, str):
        raise CatalogValidationError("turn_limit_scope must be 'turn' or 'session'")
    val = raw.strip().lower()
    if val not in TURN_LIMIT_SCOPES:
        raise CatalogValidationError(f"Invalid turn_limit_scope: {raw!r}")
    return cast(Literal["turn", "session"], val)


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
            if not (pat := p[3:].strip()):
                raise CatalogValidationError("turn_limit_error_patterns regex must not be empty")
            try:
                re.compile(pat)
            except re.error as exc:
                raise CatalogValidationError(f"Invalid regex in turn_limit_error_patterns: {exc}") from exc
        seen.add(p)
        out.append(p)
        if len(out) > 32:
            raise CatalogValidationError("turn_limit_error_patterns supports at most 32 patterns")
    return out


def evict_lru_buckets(buckets: OrderedDict[Any, dict[str, Any]], ts: float, ttl_sec: float, max_entries: int) -> None:
    cutoff = ts - ttl_sec
    for k in [k for k, b in buckets.items() if b["t"] < cutoff]:
        buckets.pop(k, None)
    while len(buckets) > max_entries:
        buckets.popitem(last=False)


def record_bucket_hit(b: dict[str, Any], pid: str, lid: str, cid: str, kfp: str) -> None:
    b["tot"] = int(b.get("tot", 0)) + 1
    for slot, k in (("p", pid), ("l", lid), ("c", cid)):
        if k:
            b[slot][k] = b[slot].get(k, 0) + 1
    if lid and kfp:
        b["f"][(lid, kfp)] = b["f"].get((lid, kfp), 0) + 1


def _observe_prior(b: dict[str, Any], history_turns: int) -> None:
    gap = max(0, int(history_turns) - int(b.get("tot", 0)))
    b["po"] = max(int(b.get("po", 0)), gap)


def hydrate_usage_bucket(
    db_path: DbPath | None, sql: str, params: tuple[Any, ...], ts: float, *, with_prior: bool = False,
) -> tuple[dict[str, Any], bool]:
    b: dict[str, Any] = {"t": ts, "ok": True, "p": {}, "l": {}, "c": {}, "f": {}, "ep": set(), "el": set(), "ec": set(), "tot": 0, "po": 0}
    if db_path is None or (
        not isinstance(db_path, sqlite3.Connection) and isinstance(t := resolve_db_path(db_path), Path) and not t.exists()
    ):
        return b, True
    try:
        with read_transaction(db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
    except sqlite3.Error:
        b["ok"] = False
        return b, False
    for row in rows:
        if with_prior:
            pid_v, lid_v, kfp_v, st_v, po_v = row
            b["po"] = max(b["po"], max(0, int(po_v or 0)))
            if not (200 <= int(st_v or 0) <= 299):
                continue
        else:
            pid_v, lid_v, kfp_v = row
        record_bucket_hit(b, str(pid_v or ""), str(lid_v or ""), "", str(kfp_v or ""))
    return b, True


@dataclass(frozen=True, slots=True)
class SessionUsageSnapshot:
    session_id: str = ""
    provider_counts: Mapping[str, int] = _EMPTY_MAP
    leg_counts: Mapping[str, int] = _EMPTY_MAP
    cred_counts: Mapping[str, int] = _EMPTY_MAP
    fp_counts: Mapping[tuple[str, str], int] = _EMPTY_MAP
    exhausted_providers: frozenset[str] = frozenset()
    exhausted_legs: frozenset[str] = frozenset()
    exhausted_creds: frozenset[str] = frozenset()
    prior_session_turns: int = 0


def _to_session_snap(b: Mapping[str, Any], sid: str) -> SessionUsageSnapshot:
    return SessionUsageSnapshot(
        sid, MappingProxyType(dict(b["p"])), MappingProxyType(dict(b["l"])),
        MappingProxyType(dict(b["c"])), MappingProxyType(dict(b["f"])),
        frozenset(b["ep"]), frozenset(b["el"]), frozenset(b["ec"]), int(b.get("po", 0)),
    )


def _norm_session_id(session_id: str, session_source: str) -> tuple[str, bool]:
    sid, src = str(session_id or "").strip(), str(session_source or "").strip()
    return sid, (not sid or src == "fallback")


class TurnSessionStore:
    def __init__(self, *, max_entries: int = 4096, ttl_sec: float = 7200.0) -> None:
        self._lock = threading.RLock()
        self._max_entries, self._ttl_sec = max(1, int(max_entries)), max(1.0, float(ttl_sec))
        self._buckets: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
        self._watched_mem: set[str] = set()

    def _drop_conn_key(self, db_k: str) -> None:
        with self._lock:
            self._watched_mem.discard(db_k)
            for k in [k for k in self._buckets if k[0] == db_k]:
                self._buckets.pop(k, None)

    def _with_bucket(
        self, db_path: DbPath | None, sid: str, ts: float, *, store_always: bool, mutate: Any = None,
    ) -> SessionUsageSnapshot:
        db_k = canonical_db_key(db_path)
        key = (db_k, sid)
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
                return _to_session_snap(cur, sid)
        sql = (
            "SELECT provider_id, leg_id, key_fingerprint, status_code, prior_session_turns FROM request_logs "
            "WHERE session_id = ? AND (status_code BETWEEN 200 AND 299 OR prior_session_turns > 0)"
        )
        hb, ok = hydrate_usage_bucket(db_path, sql, (sid,), ts, with_prior=True)
        with self._lock:
            if (cur := self._buckets.get(key)) is not None and (ts - cur["t"]) <= self._ttl_sec:
                if ok:
                    for slot in ("p", "l", "f"):
                        for ek, ev in hb[slot].items():
                            cur[slot][ek] = max(cur[slot].get(ek, 0), ev)
                    cur["tot"], cur["po"], cur["ok"] = max(cur.get("tot", 0), hb["tot"]), max(cur.get("po", 0), hb["po"]), True
                target = cur
            else:
                target = hb
                if ok or store_always:
                    self._buckets[key] = target
            if mutate is not None:
                mutate(target)
            target["t"] = ts
            evict_lru_buckets(self._buckets, ts, self._ttl_sec, self._max_entries)
            return _to_session_snap(target, sid)

    def get_session_usage(
        self, db_path: DbPath | None, session_id: str, session_source: str = "", *,
        history_turns: int = 0, now: float | None = None,
    ) -> SessionUsageSnapshot:
        sid, skip = _norm_session_id(session_id, session_source)
        ts, ht = time.time() if now is None else float(now), max(0, int(history_turns or 0))
        if skip:
            return SessionUsageSnapshot(session_id=sid)
        return self._with_bucket(db_path, sid, ts, store_always=ht > 0, mutate=(lambda b: _observe_prior(b, ht)) if ht > 0 else None)

    def record_session_success(
        self, db_path: DbPath | None, session_id: str, *, provider_id: str, leg_id: str,
        cred_id: str = "", key_fingerprint: str = "", session_source: str = "", now: float | None = None,
    ) -> SessionUsageSnapshot:
        sid, skip = _norm_session_id(session_id, session_source)
        if skip:
            return SessionUsageSnapshot(session_id=sid)
        pid, lid, cid, kfp = str(provider_id or ""), str(leg_id or ""), str(cred_id or ""), str(key_fingerprint or "")
        return self._with_bucket(
            db_path, sid, time.time() if now is None else float(now), store_always=True,
            mutate=lambda b: record_bucket_hit(b, pid, lid, cid, kfp),
        )

    def mark_session_exhausted(
        self, db_path: DbPath | None, session_id: str, *, scope: Literal["provider", "leg", "credential"],
        entity_id: str, session_source: str = "", now: float | None = None,
    ) -> SessionUsageSnapshot:
        if scope not in _SCOPE_MAP:
            raise ValueError(f"Invalid turn limit scope: {scope!r}")
        sid, skip = _norm_session_id(session_id, session_source)
        eid, ts = str(entity_id or "").strip(), time.time() if now is None else float(now)
        return SessionUsageSnapshot(session_id=sid) if (skip or not eid) else self._with_bucket(
            db_path, sid, ts, store_always=True, mutate=lambda b: b[_SCOPE_MAP[scope]].add(eid),
        )

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._watched_mem.clear()


_DEFAULT_SESSION_STORE = TurnSessionStore()
get_session_usage = _DEFAULT_SESSION_STORE.get_session_usage
record_session_success = _DEFAULT_SESSION_STORE.record_session_success
mark_session_exhausted = _DEFAULT_SESSION_STORE.mark_session_exhausted
reset_turn_session_store = _DEFAULT_SESSION_STORE.reset
