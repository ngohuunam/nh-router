"""[ATOM] L3_protocol_bridge/bridge_error_response — Pre-commit protocol errors and one log owner
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: correlation and route failure -> Outputs: BridgedResponse
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Mapping
from protocol_bridge import DiagnosticWarning
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L1_persistence.sqlite_tx import DbPath
from app.atoms.L3_protocol_bridge.upstream_exec_types import AttemptTrace
from app.atoms.L2_domain.routing_selector import RouteSelection
from app.atoms.L3_protocol_bridge.bridge_diagnostics import emit_attempt_bridge_warnings
from app.atoms.L3_protocol_bridge.stream_log_flusher import (
    _JSON_HDRS, BridgedResponse, ShieldedLogFlusher, _build_log_bundle, _merge_hdrs,
)
from app.atoms.L3_protocol_bridge.wire_trace_recorder import last_dispatched_attempt, record_wire_trace_event

LOGGER = logging.getLogger(__name__)


def infrastructure_error(proto: str, status: int, code: str) -> dict:
    error = {'message': f'{status} upstream unavailable: {code}', 'code': code, 'type': 'server_error'}
    if code in ('request_loop_detected', 'upstream_error'):
        error['upstream_code'] = code
    if proto == 'gemini_v1beta':
        error.update(code=status, status='DEADLINE_EXCEEDED' if status == 504 else 'UNAVAILABLE')
    if proto == 'anthropic':
        error['type'] = 'api_error'
        return {'type': 'error', 'error': error}
    return {'error': error}


async def _log_bridge_error(
    *, request_id: str, client: Any, snapshot: RoutingSnapshot, eff_db: DbPath | None,
    on_request_logged: Callable[[dict[str, Any]], Any] | None, t0: float,
    st: int, cat: str, ec: str, em: str, body: dict[str, Any] | None,
    sid: str, tid: str, rt: str = "TEXT_TOOL", sel: RouteSelection | None = None,
    atts: tuple[AttemptTrace, ...] = (), pfx: str = "", up: str = "",
    secs: tuple[str, ...] = (), rh: Mapping[str, str] | None = None, warns: tuple[DiagnosticWarning, ...] = (),
    trc_id: str = "", sess_src: str = "", turn_src: str = "", src_proto: str = "",
    req_pay: Mapping[str, Any] | None = None, is_st: bool = False, err_ws: Any = None,
    stream_wt: Mapping[str, Any] | None = None, prior_session_turns: int = 0,
    metadata_only: bool = False,
) -> BridgedResponse:
    if atts or warns:
        emit_attempt_bridge_warnings(
            LOGGER, atts, fallback_warnings=warns, request_id=request_id, default_stage="error", known_secrets=secs
        )
    last_a = last_dispatched_attempt(atts)
    record_wire_trace_event(
        src_proto=src_proto, dst_proto=last_a.dst_proto if last_a else "", is_stream=is_st,
        stream_started=False, client_req_payload=req_pay, error_wire_shape=err_ws, stream_wire_trace=stream_wt,
        outcome_category=cat, status_code=st, error_class=ec, attempts=atts,
        leg_id=last_a.leg_id if last_a else "", provider_id=last_a.provider_id if last_a else "", known_secrets=secs,
    )
    ld, ad = _build_log_bundle(
        request_id=request_id, session_id=sid, turn_id=tid, client=client, request_type=rt,
        selection=sel, attempts=atts, outcome_category=cat, status_code=st, error_class=ec,
        error_message=em, latency_ms=(time.perf_counter() - t0) * 1000.0,
        config_version=snapshot.version, prefix_hash=pfx, user_prompt=up, known_secrets=secs,
        trace_id=trc_id, session_source=sess_src, turn_source=turn_src, src_proto=src_proto,
        prior_session_turns=prior_session_turns, metadata_only=metadata_only,
    )
    if eff_db is not None or on_request_logged is not None:
        await ShieldedLogFlusher(eff_db, ld, ad, secs, on_request_logged).flush_once()
    return BridgedResponse(
        False, st, False, _merge_hdrs(rh, _JSON_HDRS), body, outcome_category=cat, attempts=atts,
        warnings=warns, request_id=request_id, session_id=sid, turn_id=tid, trace_id=trc_id,
    )
