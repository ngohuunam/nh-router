"""[ATOM] L0_foundation/log_correlation — ContextVar correlation context and bounded per-request event collector
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: correlation ids and event payloads -> Outputs: immutable contexts and buffered events
"""
from __future__ import annotations

import math
import re
import threading
import time
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field, fields, replace
from datetime import datetime, timedelta, timezone
from typing import Any

MAX_EVENTS_PER_REQUEST = 64
ERROR_RESERVE_SLOTS = 4
MAX_WIRE_SHAPE_BYTES = 4096
MAX_ERROR_MSG_CHARS = 1024
MAX_EVENT_DETAIL_BYTES = 4096

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_RE_TRACE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_RE_REL_DURATION = re.compile(r"^(\d+)([smhdwSMHDW])$")
_REL_UNIT_SECS = {"s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0}
DedupeKey = tuple[str, str, str, int | None]


def utc_iso_ms(ts: float | None = None) -> str:
    """Format timestamp as UTC ISO-8601 with millisecond precision and trailing Z."""
    if ts is None:
        dt = datetime.now(timezone.utc)
    else:
        if isinstance(ts, bool):
            raise ValueError("Timestamp must not be bool")
        val = float(ts)
        if not math.isfinite(val):
            raise ValueError("Timestamp must be finite")
        try:
            dt = _EPOCH + timedelta(seconds=val)
        except (OverflowError, ValueError, OSError) as exc:
            raise ValueError(f"Timestamp out of range: {ts!r}") from exc
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_time_bound(value: Any, *, now_ts: float | None = None, allow_negative: bool = False) -> float:
    """Parse epoch seconds, ISO-8601 UTC string, or relative duration (15m, 1h, 7d, 2w) into UTC epoch float."""
    if isinstance(value, bool):
        raise ValueError("time bound must not be bool")
    if isinstance(value, (int, float)):
        num = float(value)
    else:
        s = str(value or "").strip()
        if not s:
            raise ValueError("time bound must not be empty")
        if (m := _RE_REL_DURATION.match(s)) is not None:
            base = time.time() if now_ts is None else float(now_ts)
            if not math.isfinite(base):
                raise ValueError("now_ts must be finite")
            num = base - int(m.group(1)) * _REL_UNIT_SECS[m.group(2).lower()]
            return num if allow_negative else max(0.0, num)
        try:
            num = float(s)
        except ValueError:
            iso = f"{s[:-1]}+00:00" if s.endswith(("Z", "z")) else s
            dt = datetime.fromisoformat(iso)
            dt_utc = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
            num = (dt_utc - _EPOCH).total_seconds()
    if not math.isfinite(num) or (not allow_negative and num < 0):
        raise ValueError("time bound must be finite >= 0" if not allow_negative else "time bound must be finite")
    return num


def parse_utc_timestamp(value: Any, *, allow_negative: bool = False, now_ts: float | None = None) -> float:
    """Parse finite epoch seconds, ISO-8601 string, or relative duration into UTC epoch float safely on all OSes."""
    return parse_time_bound(value, now_ts=now_ts, allow_negative=allow_negative)


def sanitize_trace_id(raw: str | None, *, fallback_request_id: str = "") -> str:
    """Validate incoming trace ID or derive a safe trc-... identifier from request_id/UUID."""
    if isinstance(raw, str):
        cleaned = raw.strip()
        if _RE_TRACE_ID.match(cleaned):
            return cleaned
    req = str(fallback_request_id or "").strip()
    if req.startswith("req-") and len(req) > 4:
        return f"trc-{req[4:]}"
    if req:
        return f"trc-{req}"
    return f"trc-{uuid.uuid4().hex}"


@dataclass(frozen=True, slots=True)
class LogCorrelationContext:
    request_id: str = ""
    trace_id: str = ""
    attempt_no: int | None = None
    attempt_uid: str = ""
    leg_id: str = ""
    provider_id: str = ""
    session_id: str = ""
    turn_id: str = ""
    client_id: str = ""
    stage: str = "http"

    def with_attempt(self, *, attempt_no: int, leg_id: str = "", provider_id: str = "", stage: str = "upstream") -> LogCorrelationContext:
        uid = f"{self.request_id}:a{attempt_no}" if self.request_id else ""
        return replace(
            self, attempt_no=attempt_no, attempt_uid=uid,
            leg_id=leg_id or self.leg_id, provider_id=provider_id or self.provider_id, stage=stage,
        )

    def with_fields(self, **overrides: Any) -> LogCorrelationContext:
        valid = {f.name for f in fields(self)}
        patch = {k: v for k, v in overrides.items() if k in valid}
        if not patch:
            return self
        updated = replace(self, **patch)
        if "attempt_uid" not in patch and updated.attempt_no is not None and updated.request_id:
            updated = replace(updated, attempt_uid=f"{updated.request_id}:a{updated.attempt_no}")
        return updated


@dataclass(slots=True)
class RequestEventCollector:
    max_events: int = MAX_EVENTS_PER_REQUEST
    reserve_error_slots: int = ERROR_RESERVE_SLOTS
    events: list[dict[str, Any]] = field(default_factory=list)
    seen_dedupe: set[DedupeKey] = field(default_factory=set)
    dropped_events: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def append(self, event: Mapping[str, Any], *, dedupe_key: DedupeKey | None = None) -> bool:
        with self._lock:
            if dedupe_key is not None and dedupe_key in self.seen_dedupe:
                return False
            sev = str(event.get("severity") or "INFO").upper()
            non_err_limit = max(0, self.max_events - max(0, self.reserve_error_slots))
            if len(self.events) >= self.max_events or (sev != "ERROR" and len(self.events) >= non_err_limit):
                self.dropped_events += 1
                return False
            if dedupe_key is not None:
                self.seen_dedupe.add(dedupe_key)
            self.events.append(dict(event))
            return True

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(ev) for ev in self.events]

    def drain_with_cap_summary(self, ctx: LogCorrelationContext | None = None) -> list[dict[str, Any]]:
        eff_ctx = ctx if ctx is not None else get_log_context()
        with self._lock:
            out = [dict(ev) for ev in self.events]
            if self.dropped_events > 0:
                out.append({
                    "ts_utc": utc_iso_ms(), "severity": "WARNING", "category": "log_pipeline",
                    "event_code": "NH_EVENT_CAP_REACHED", "source": "nh_router.log_correlation",
                    "request_id": eff_ctx.request_id if eff_ctx else "", "trace_id": eff_ctx.trace_id if eff_ctx else "",
                    "attempt_no": eff_ctx.attempt_no if eff_ctx else None, "attempt_uid": eff_ctx.attempt_uid if eff_ctx else "",
                    "session_id": eff_ctx.session_id if eff_ctx else "", "turn_id": eff_ctx.turn_id if eff_ctx else "",
                    "client_id": eff_ctx.client_id if eff_ctx else "", "leg_id": eff_ctx.leg_id if eff_ctx else "",
                    "provider_id": eff_ctx.provider_id if eff_ctx else "", "field": "", "spec_ref": "",
                    "message_redacted": f"Per-request diagnostic cap reached ({self.max_events}); dropped {self.dropped_events} events",
                    "wire_shape_json": None, "context_json": {"max_events": self.max_events, "dropped_events": self.dropped_events},
                })
            self.events.clear()
            self.seen_dedupe.clear()
            self.dropped_events = 0
            return out


_LOG_CTX: ContextVar[LogCorrelationContext | None] = ContextVar("nh_log_ctx", default=None)
_EVENT_COLLECTOR: ContextVar[RequestEventCollector | None] = ContextVar("nh_event_collector", default=None)
_ACTIVE_SECRETS: ContextVar[tuple[str, ...]] = ContextVar("nh_active_secrets", default=())


def get_log_context() -> LogCorrelationContext | None:
    return _LOG_CTX.get()


def get_event_collector() -> RequestEventCollector | None:
    return _EVENT_COLLECTOR.get()


def get_active_secrets() -> tuple[str, ...]:
    return _ACTIVE_SECRETS.get()


@contextmanager
def bind_log_context(
    ctx: LogCorrelationContext | None = None,
    *,
    collector: RequestEventCollector | None = None,
    active_secrets: Iterable[str] | None = None,
    **overrides: Any,
) -> Iterator[LogCorrelationContext]:
    base = ctx if ctx is not None else (_LOG_CTX.get() or LogCorrelationContext())
    eff = base.with_fields(**overrides) if overrides else base
    merged = (
        tuple(dict.fromkeys([*_ACTIVE_SECRETS.get(), *(str(s) for s in active_secrets if s)]))
        if active_secrets is not None
        else None
    )
    tok_ctx: Token[LogCorrelationContext | None] = _LOG_CTX.set(eff)
    tok_col: Token[RequestEventCollector | None] | None = (
        _EVENT_COLLECTOR.set(collector) if collector is not None else None
    )
    tok_sec: Token[tuple[str, ...]] | None = _ACTIVE_SECRETS.set(merged) if merged is not None else None
    try:
        yield eff
    finally:
        if tok_sec is not None:
            _ACTIVE_SECRETS.reset(tok_sec)
        if tok_col is not None:
            _EVENT_COLLECTOR.reset(tok_col)
        _LOG_CTX.reset(tok_ctx)


def record_context_event(event: Mapping[str, Any], *, dedupe_key: DedupeKey | None = None) -> bool:
    collector = _EVENT_COLLECTOR.get()
    if collector is None:
        return False
    ctx = _LOG_CTX.get()
    merged = dict(event)
    merged.setdefault("ts_utc", utc_iso_ms())
    if ctx is not None:
        for key in (
            "request_id", "trace_id", "attempt_no", "attempt_uid",
            "leg_id", "provider_id", "session_id", "turn_id", "client_id",
        ):
            if merged.get(key) in (None, ""):
                val = getattr(ctx, key)
                if val not in (None, ""):
                    merged[key] = val
    return collector.append(merged, dedupe_key=dedupe_key)
