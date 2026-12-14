"""[ATOM] L3_protocol_bridge/upstream_exec_types — Upstream execution dataclasses, traces, and stream slot semaphores
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: ExecutionOptions, httpx.Response -> Outputs: AttemptTrace, OpenUpstreamStream, stream slot
"""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal
from weakref import WeakKeyDictionary

import httpx
from protocol_bridge import CanonicalUsage, DiagnosticWarning, RequestTranslation

from app.atoms.L0_foundation.log_correlation import get_log_context
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L3_protocol_bridge.bridge_client_pool import ResolvedLegBridge
from app.atoms.L3_protocol_bridge.log_event_pipeline import serialize_attempt_for_db
from app.config import get_settings

_HOP_BY_HOP = frozenset({
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade",
    "content-length", "content-encoding", "set-cookie", "set-cookie2", "www-authenticate", "clear-site-data", "alt-svc", "location",
    "authorization", "x-api-key", "x-goog-api-key", "x-auth-token",
})
_SEM_LOCK = threading.Lock()
_ACTIVE_STREAMS = 0
_SEMAPHORES: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[int, asyncio.Semaphore]] = WeakKeyDictionary()

class StreamConcurrencyError(RuntimeError):
    http_status = 503
    code = "stream_concurrency_exceeded"

@dataclass(frozen=True, slots=True)
class ExecutionOptions:
    db_path: DbPath | None = None
    snapshot_store: Any = None
    aead_key: str | bytes | None = None
    inbound_headers: Mapping[str, str] | None = None
    passthrough_mock_headers: bool | None = None
    include_stream_usage: bool = True
    ssrf_resolve_dns: bool = True
    pin_dns_ip: bool | None = None
    stream_slot_limit: int | None = None
    stream_slot_wait_sec: float | None = None
    now_ts: float | None = None
    refresh_snapshot: bool = True
    session_id: str = ""
    turn_id: str = ""
    turn_source: str = ""
    stream_recovery_policies: tuple[Any, ...] | None = None
    stream_recovery_budget: Any = None
    continuity: Any = None
    unified_stream_errors: bool = False

@dataclass(frozen=True, slots=True)
class AttemptTrace:
    attempt_no: int
    leg_id: str
    provider_id: str
    model_id: str
    cred_id: str = ""
    issuer_id: str = ""
    dst_proto: str = ""
    key_fingerprint: str = ""
    key_masked: str = ""
    attempt_kind: Literal["upstream_call", "gate_blocked"] = "upstream_call"
    gate_reason: str = ""
    status_code: int = 0
    error_class: str = ""
    error_message: str = ""
    script_action: str = ""
    recovered: bool = False
    url: str = ""
    action_suffix: str = ""
    headers: dict[str, str] = field(default_factory=dict, repr=False)
    payload_wire: dict[str, Any] = field(default_factory=dict)
    stream: bool = False
    provider_request_id: str = ""
    latency_ms: float = 0.0
    timestamp: float = 0.0
    warnings: tuple[dict[str, Any], ...] = ()
    error_wire_shape: Any = None
    error_code: str = ""
    attempt_uid: str = ""
    cap_reached: bool = False
    matched_window_id: str = ""

    def to_attempt_dict(self) -> dict[str, Any]:
        uid = self.attempt_uid
        if not uid and (ctx := get_log_context()) is not None and ctx.request_id:
            uid = f"{ctx.request_id}:a{self.attempt_no}"
        return serialize_attempt_for_db(
            {
                "attempt_no": self.attempt_no, "attempt_uid": uid, "leg_id": self.leg_id,
                "provider_id": self.provider_id, "model_id": self.model_id, "cred_id": self.cred_id,
                "credential_id": self.cred_id or None, "issuer_id": self.issuer_id, "dst_proto": self.dst_proto,
                "key_fingerprint": self.key_fingerprint, "key_masked": self.key_masked,
                "attempt_kind": self.attempt_kind, "gate_reason": self.gate_reason, "status_code": self.status_code,
                "error_class": self.error_class, "error_code": self.error_code, "error_message": self.error_message,
                "script_action": self.script_action, "cap_reached": self.cap_reached,
                "matched_window_id": self.matched_window_id, "recovered": self.recovered,
                "upstream_url": self.url, "action_suffix": self.action_suffix,
                "provider_request_id": self.provider_request_id, "latency_ms": self.latency_ms,
                "timestamp": self.timestamp, "warnings": self.warnings, "error_wire_shape": self.error_wire_shape,
            }
        )


@dataclass(slots=True)
class OpenUpstreamStream:
    response: httpx.Response
    leg: Any
    provider: Any
    cred: Any
    gate: GateResult
    resolved_bridge: ResolvedLegBridge
    effective_tx: RequestTranslation
    issuer_id: str
    attempts: tuple[AttemptTrace, ...]
    known_secrets: tuple[str, ...] = field(repr=False)
    has_prior_error: bool = False
    warnings: tuple[DiagnosticWarning, ...] = ()
    _release_fn: Callable[[], None] = lambda: None
    _closed: bool = False

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            await self.response.aclose()
        finally:
            self._release_fn()


@dataclass(frozen=True, slots=True)
class StreamConsumerResult:
    ok: bool
    status_code: int = 200
    body: dict[str, Any] | None = None
    chunks: tuple[bytes, ...] = ()
    usage: CanonicalUsage | None = None
    error_message: str = ""
    warnings: tuple[DiagnosticWarning, ...] = ()
    live_iter: AsyncIterator[bytes] | None = None
    error_wire_shape: Any = None
    wire_trace: dict[str, Any] | None = None
    error_class: str = ""
    terminal_error: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class UpstreamExecutionOutcome:
    ok: bool
    status_code: int
    outcome_category: str
    final_error_class: str = ""
    final_error_message: str = ""
    error_body: dict[str, Any] | None = None
    response_headers: dict[str, str] = field(default_factory=dict)
    raw_json: dict[str, Any] | None = None
    open_stream: OpenUpstreamStream | None = None
    buffered_stream: StreamConsumerResult | None = None
    leg: Any | None = None
    provider: Any | None = None
    cred: Any | None = None
    gate: GateResult | None = None
    resolved_bridge: ResolvedLegBridge | None = None
    effective_tx: RequestTranslation | None = None
    attempts: tuple[AttemptTrace, ...] = ()
    known_secrets: tuple[str, ...] = field(default=(), repr=False)
    warnings: tuple[DiagnosticWarning, ...] = ()
    error_wire_shape: Any = None
    stream_wire_trace: dict[str, Any] | None = None

def _f(obj: Any, name: str, default: Any = None) -> Any:
    return default if obj is None else (obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default))


def _cid(c: Any) -> str:
    return str(_f(c, "cred_id") or _f(c, "id") or "")


def get_active_stream_count() -> int:
    with _SEM_LOCK:
        return _ACTIVE_STREAMS


def reset_stream_semaphores() -> None:
    global _ACTIVE_STREAMS
    with _SEM_LOCK:
        _SEMAPHORES.clear()
        _ACTIVE_STREAMS = 0


def _safe_hdrs(hdrs: httpx.Headers) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in hdrs.items():
        lk = k.lower()
        if lk in _HOP_BY_HOP or lk.startswith("access-control-"):
            continue
        if any(ord(c) < 32 or ord(c) >= 127 for c in k) or any(ord(c) < 32 or ord(c) >= 127 for c in v):
            continue
        out[k] = v
    return out


def _req_id_hdr(hdrs: Mapping[str, str]) -> str:
    return next((str(v) for k, v in hdrs.items() if k.lower() in ("x-request-id", "request-id") and v), "")


async def acquire_stream_slot(limit: int | None = None, wait_sec: float | None = None) -> Callable[[], None]:
    global _ACTIVE_STREAMS
    s = get_settings()
    eff_lim = max(1, int(s.stream_max_concurrency if limit is None else limit))
    eff_wait = max(0.0, float(s.stream_slot_wait_sec if wait_sec is None else wait_sec))
    loop = asyncio.get_running_loop()
    with _SEM_LOCK:
        per_loop = _SEMAPHORES.get(loop)
        if per_loop is None:
            per_loop = {}
            _SEMAPHORES[loop] = per_loop
        sem = per_loop.get(eff_lim) or per_loop.setdefault(eff_lim, asyncio.Semaphore(eff_lim))
    try:
        if not sem.locked():
            await sem.acquire()  # free slot: acquire without wait_for (timeout=0 would cancel immediately)
        else:
            await asyncio.wait_for(sem.acquire(), timeout=eff_wait)
    except TimeoutError as exc:
        raise StreamConcurrencyError("Stream concurrency slot wait timed out.") from exc
    with _SEM_LOCK:
        _ACTIVE_STREAMS += 1
    released = False

    def _release() -> None:
        nonlocal released
        global _ACTIVE_STREAMS
        if released:
            return
        released = True
        with _SEM_LOCK:
            _ACTIVE_STREAMS = max(0, _ACTIVE_STREAMS - 1)
        sem.release()

    return _release
