"""[ATOM] L3_protocol_bridge/stream_log_flusher — BridgedResponse, SSE error frames, log bundle, and ShieldedLogFlusher
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: AttemptTrace sequence, CanonicalUsage, DbPath -> Outputs: BridgedResponse, log_pk
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import sqlite3
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from protocol_bridge import CanonicalUsage, DiagnosticWarning

from app.atoms.L0_foundation.log_correlation import get_event_collector, get_log_context
from app.atoms.L1_persistence.logs_filter_spec import build_request_logged_sse_data
from app.atoms.L1_persistence.repo_logs_live import build_live_logged_event
from app.atoms.L1_persistence.repo_logs_diagnostics import fetch_attempt_id_map, insert_diagnostic_events
from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.sqlite_log_writer import get_active_log_writer
from app.atoms.L1_persistence.sqlite_tx import DbPath, SqliteTxError, resolve_db_path, transaction
from app.atoms.L2_domain.billing_and_cost import aggregate_request_cost, compute_attempt_cost
from app.atoms.L2_domain.error_script_engine import sanitize_error_message
from app.atoms.L2_domain.routing_selector import RouteSelection, format_path_summary
from app.atoms.L3_protocol_bridge.bridge_diagnostics import serialize_warnings
from app.atoms.L3_protocol_bridge.log_event_pipeline import classify_bridge_code
from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace
from app.atoms.L3_protocol_bridge.wire_trace_recorder import last_dispatched_attempt

LOGGER = logging.getLogger(__name__)
_JSON_HDRS = {"content-type": "application/json"}
_SSE_HDRS = {"content-type": "text/event-stream", "cache-control": "no-cache"}


class StreamBridgeError(RuntimeError):
    pass


class StreamPreByteFailure(StreamBridgeError):
    def __init__(
        self, message: str, *, error_class: str = "stream_error", status_code: int = 502,
        terminal_error: dict[str, Any] | None = None, warnings: tuple[DiagnosticWarning, ...] = (),
        error_wire_shape: Any = None, wire_trace: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.error_class, self.status_code = error_class, status_code
        self.terminal_error, self.warnings = terminal_error, warnings
        self.error_wire_shape, self.wire_trace = error_wire_shape, wire_trace


@dataclass(frozen=True, slots=True)
class BridgedResponse:
    ok: bool
    status_code: int
    is_stream: bool
    headers: dict[str, str]
    body: dict[str, Any] | None = None
    stream_iter: Any = None
    chunks: tuple[bytes, ...] = ()
    usage: CanonicalUsage | None = None
    outcome_category: str = "success"
    attempts: tuple[AttemptTrace, ...] = ()
    warnings: tuple[DiagnosticWarning, ...] = ()
    request_id: str = ""
    session_id: str = ""
    turn_id: str = ""
    trace_id: str = ""

    def serialized_warnings(self) -> list[dict[str, Any]]:
        return serialize_warnings(self.warnings)


def _f(obj: Any, name: str, default: Any = None) -> Any:
    return default if obj is None else (obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default))


def _merge_hdrs(rh: Mapping[str, str] | None, extra: Mapping[str, str]) -> dict[str, str]:
    drop = {k.lower() for k in extra}
    return {**{k: v for k, v in (rh or {}).items() if k.lower() not in drop}, **extra}


def format_sse_error_event(src_proto: str, message: str, *, code: str = "stream_error") -> bytes:
    if src_proto == "anthropic":
        payload = {"type": "error", "error": {"type": code, "message": message}}
        return f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
    if src_proto == "openai_responses":
        payload = {"type": "error", "code": code, "message": message}
        return f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
    payload = {"error": {"code": code, "message": message}}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")


def build_request_logged_sse_event(log_data: Mapping[str, Any], *, log_pk: int | None = None) -> dict[str, Any]:
    return {"event": "request_logged", "data": build_request_logged_sse_data(log_data, log_pk=log_pk)}


def flush_proxy_log_sync(
    db_path: DbPath | sqlite3.Connection, log_data: Mapping[str, Any], attempts: Sequence[Mapping[str, Any]],
    *, diagnostic_events: Sequence[Mapping[str, Any]] = (), known_secrets: Iterable[str] = (),
) -> int:
    data = dict(log_data)
    if not data.get("path_summary") and "summary_hops" in data:
        data["path_summary"], data["path_full"] = format_path_summary(
            data.pop("summary_hops") or (), data.pop("full_hops", None)
        )
    with transaction(db_path) as conn:
        pk = record_request_log(conn, data, attempts, known_secrets=known_secrets)
        if diagnostic_events:
            att_map = fetch_attempt_id_map(conn, pk)
            insert_diagnostic_events(conn, diagnostic_events, request_log_id=pk, attempt_id_map=att_map, known_secrets=known_secrets)
        return pk


@dataclass(slots=True)
class ShieldedLogFlusher:
    db_path: DbPath | sqlite3.Connection | None
    log_data: dict[str, Any]
    attempts: list[dict[str, Any]] = field(default_factory=list)
    known_secrets: tuple[str, ...] = field(default=(), repr=False)
    on_request_logged: Callable[[dict[str, Any]], Any] | None = None
    _best_effort: bool = False
    diagnostic_events: list[dict[str, Any]] = field(default_factory=list)
    flushed: bool = False
    log_pk: int | None = None
    _task: asyncio.Task[int | None] | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not self.diagnostic_events and (col := get_event_collector()) is not None:
            self.diagnostic_events = col.drain_with_cap_summary(get_log_context())

    async def _persist_and_notify(self) -> int | None:
        if self.db_path is not None:
            writer = get_active_log_writer()
            if (not isinstance(self.db_path, sqlite3.Connection) and writer is not None
                    and resolve_db_path(writer.db_path) == resolve_db_path(self.db_path)):
                fut = asyncio.get_running_loop().create_future()
                if writer.enqueue_request_bundle(
                    self.log_data, self.attempts, self.diagnostic_events,
                    known_secrets=self.known_secrets, on_request_logged=self.on_request_logged, done_fut=fut,
                ):
                    self.log_pk = await fut
                    if self.log_pk is not None:
                        return self.log_pk
            try:
                self.log_pk = flush_proxy_log_sync(
                    self.db_path, self.log_data, self.attempts,
                    diagnostic_events=self.diagnostic_events, known_secrets=self.known_secrets,
                )
            except (sqlite3.Error, SqliteTxError, OSError):
                if not self._best_effort and int(self.log_data.get("status_code") or 0) != 200:
                    raise
                LOGGER.exception("Best-effort proxy log flush failed for request_id=%s", self.log_data.get("request_id"))
        if self.on_request_logged is not None and self.log_pk is not None:
            try:
                ev = build_live_logged_event(self.db_path, self.log_pk, known_secrets=self.known_secrets)
                if ev is None:
                    return self.log_pk
                res = self.on_request_logged(ev)
                if inspect.isawaitable(res):
                    await res
            except Exception as exc:
                LOGGER.warning("on_request_logged hook failed: %s", exc)
        return self.log_pk

    async def flush_once(self) -> int | None:
        if self.flushed:
            if self._task is not None and not self._task.done():
                return await asyncio.shield(self._task)
            return self.log_pk
        self.flushed = True
        self._task = asyncio.ensure_future(self._persist_and_notify())
        return await asyncio.shield(self._task)


def _build_log_bundle(
    *,
    request_id: str, session_id: str, turn_id: str, client: Any, request_type: str,
    selection: RouteSelection | None, attempts: Sequence[AttemptTrace],
    ok_leg: Any = None, ok_prov: Any = None, ok_gate: Any = None, ok_proto: str = "", src_proto: str = "",
    usage: CanonicalUsage | None = None, outcome_category: str = "success", status_code: int = 200,
    error_class: str = "", error_message: str = "", latency_ms: float = 0.0, config_version: int = 1,
    prefix_hash: str = "", user_prompt: str = "", known_secrets: Iterable[str] = (), now_ts: float | None = None,
    trace_id: str = "", session_source: str = "", turn_source: str = "", prior_session_turns: int = 0,
    metadata_only: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    ts = time.time() if now_ts is None else float(now_ts)
    att_dicts, cost_items, hops = [], [], []
    for idx, a in enumerate(attempts):
        is_ok = (
            (idx == len(attempts) - 1) and (outcome_category in ("success", "recovered"))
            and (a.attempt_kind == "upstream_call") and (200 <= a.status_code < 300)
        )
        ac = compute_attempt_cost(
            usage if is_ok else None, leg=ok_leg if is_ok else None, provider=ok_prov if is_ok else None,
            gate_result=ok_gate if is_ok else None, at_utc=ts, attempt_kind=a.attempt_kind,
            status_code=a.status_code if is_ok else (a.status_code or 502),
        )
        cost_items.append(ac)
        d = a.to_attempt_dict()
        if metadata_only:
            d['error_message'] = ''
        d.update(ac.to_attempt_fields())
        att_dicts.append(d)
        if a.leg_id:
            tag = a.error_class or ("gate" if a.attempt_kind == "gate_blocked" else (error_class or "error"))
            hops.append(a.leg_id if is_ok else f"{a.leg_id} ({tag})")
    roll = aggregate_request_cost(cost_items)
    ps, pf = format_path_summary(hops)
    last_a, tpl = last_dispatched_attempt(attempts), (selection.template if selection else None)
    ctx, col = get_log_context(), get_event_collector()
    ev_snap = col.snapshot() if col is not None else []
    w_cnt = sum(1 for e in ev_snap if str(e.get("severity") or "").upper() in ("WARNING", "ERROR"))
    d_cnt = sum(
        1 for e in ev_snap
        if str(e.get("category") or "") in ("stream_drift", "response_drift")
        or (str(e.get("category") or "") == "wire_trace" and str(e.get("severity") or "").upper() in ("WARNING", "ERROR"))
    )
    if not ev_snap:
        for a in attempts:
            for w in a.warnings:
                sev, cat = classify_bridge_code(str(w.get("code") or ""), has_wire_shape=w.get("wire_shape") is not None)
                w_cnt += 1 if sev in ("WARNING", "ERROR") else 0
                d_cnt += 1 if (cat in ("stream_drift", "response_drift") or (cat == "wire_trace" and sev in ("WARNING", "ERROR"))) else 0
    log_data = {
        "request_id": request_id, "trace_id": trace_id or (ctx.trace_id if ctx else ""),
        "timestamp": ts, "session_id": session_id, "session_source": session_source,
        "turn_id": turn_id, "turn_source": turn_source, "prior_session_turns": int(prior_session_turns),
        "client_id": str(_f(client, "id", "")), "client_label": str(_f(client, "name", "")),
        "request_type": request_type, "template_id": str(_f(tpl, "id", "")), "template_name": str(_f(tpl, "name", "")),
        "provider_id": str(_f(ok_prov, "id", "") or (last_a.provider_id if last_a else "")),
        "leg_id": str(_f(ok_leg, "id", "") or (last_a.leg_id if last_a else "")),
        "model_id": str(_f(ok_leg, "model_id", "") or (last_a.model_id if last_a else "")),
        "src_proto": src_proto, "protocol": ok_proto or (last_a.dst_proto if last_a else ""),
        "config_version": config_version, "path_summary": ps, "path_full": pf,
        "outcome_category": outcome_category, "status_code": status_code, "final_error_class": error_class,
        "final_error_message": "" if metadata_only else sanitize_error_message(error_message, known_secrets=known_secrets),
        **roll.to_log_fields(), "latency_ms": latency_ms, "warning_count": w_cnt, "drift_count": d_cnt,
        "key_fingerprint": last_a.key_fingerprint if last_a else "", "key_masked": last_a.key_masked if last_a else "",
        "provider_request_id": last_a.provider_request_id if last_a else "",
        "prefix_hash": prefix_hash, "user_prompt": "" if metadata_only else user_prompt,
        "route_reason": selection.reason if selection else "",
    }
    return log_data, att_dicts
