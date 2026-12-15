"""[ATOM] L3_protocol_bridge/wire_trace_recorder — Zero-Content 4-stage wire trace and error stage classifier
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: Wire payloads, stream trace & AttemptTrace -> Outputs: redacted NH_WIRE_TRACE/NH_WIRE_ANOMALY dict
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Literal, cast

from protocol_bridge import ProtocolName, summarize_protocol_wire

from app.atoms.L0_foundation.log_correlation import record_context_event
from app.atoms.L2_domain.turn_limit_policy import classify_turn_limit_gate_reason
from app.atoms.L3_protocol_bridge.log_event_codec import redact_nested_secrets

_PROTO_ALIASES = {"gemini": "gemini_v1beta", "openai_chat": "openai", "anthropic_messages": "anthropic"}
_VALID_PROTOS = frozenset({"openai", "anthropic", "openai_responses", "gemini_v1beta"})


def _safe_proto(raw: str) -> ProtocolName | None:
    norm = _PROTO_ALIASES.get(str(raw or "").strip().lower(), str(raw or "").strip().lower())
    return cast(ProtocolName, norm) if norm in _VALID_PROTOS else None


def _att_attr(att: Any, name: str, default: Any = None) -> Any:
    if att is None:
        return default
    return att.get(name, default) if isinstance(att, Mapping) else getattr(att, name, default)


def last_dispatched_attempt(attempts: Sequence[Any]) -> Any | None:
    for a in reversed(attempts):
        if str(_att_attr(a, "attempt_kind", "") or "") != "gate_blocked":
            return a
    return attempts[-1] if attempts else None


def classify_error_stage(
    *,
    outcome_category: str,
    status_code: int,
    error_class: str = "",
    attempts: Sequence[Any] = (),
    stream_started: bool = False,
) -> dict[str, str]:
    last_a = last_dispatched_attempt(attempts)
    ec = str(error_class or _att_attr(last_a, "error_class", "") or "").strip()
    st = int(status_code or _att_attr(last_a, "status_code", 0) or 0)
    if outcome_category == "gate_blocked_all":
        if any(classify_turn_limit_gate_reason(str(_att_attr(a, "gate_reason", ""))) for a in attempts):
            return {"code": "routing_turn_limit", "label": "Hết lượt prompt (Gate)", "source": "router_gate"}
        return {"code": "routing_gate", "label": "AND-Gate chặn", "source": "router_gate"}
    if outcome_category == "unassigned_type":
        return {"code": "unassigned_type", "label": "Chưa gán dây", "source": "router_config"}
    if outcome_category == "client_disabled":
        return {"code": "client_disabled", "label": "Client đang tắt", "source": "router_auth"}
    if outcome_category == "client_4xx":
        last_is_upstream = _att_attr(last_a, "attempt_kind", "") == "upstream_call"
        if ec == "turn_limit" or _att_attr(last_a, "error_code", "") == "turn_limit_reached":
            if last_is_upstream:
                return {"code": "upstream_turn_limit", "label": "Hết lượt prompt (upstream → 400)", "source": "upstream_turn_limit"}
            return {"code": "routing_turn_limit", "label": "Hết lượt prompt (Gate → 400)", "source": "router_gate"}
        if not last_is_upstream and any(
            classify_turn_limit_gate_reason(str(_att_attr(a, "gate_reason", ""))) for a in attempts
        ):
            return {"code": "routing_turn_limit", "label": "Hết lượt prompt (Gate → 400)", "source": "router_gate"}
        return {"code": "client_inbound", "label": "Client gửi sai (4xx)", "source": "client_inbound"}
    if ec == "client_disconnected" or st == 499:
        return {"code": "client_disconnect", "label": "Client tự ngắt (499)", "source": "client_disconnect"}
    if _att_attr(last_a, "error_code", "") == "dns_resolution_failed":
        return {"code": "upstream_dns", "label": "Lỗi phân giải DNS", "source": "upstream_network"}
    if ec == "ssrf_blocked":
        return {"code": "ssrf_guard", "label": "SSRF guard chặn", "source": "ssrf_guard"}
    if st == 504 and _att_attr(last_a, "attempt_kind") != "gate_blocked" and _att_attr(last_a, "error_code") == "buffer_time_limit":
        return {"code": "buffer_time_limit", "label": "Hết thời gian chờ của bộ đệm", "source": "router_buffer"}
    if ec == "timeout" or st == 504:
        if stream_started:
            return {"code": "upstream_timeout_mid_stream", "label": "Upstream Timeout (giữa luồng)", "source": "upstream_stream"}
        return {"code": "upstream_timeout_pre_byte", "label": "Upstream Timeout (chờ byte đầu)", "source": "upstream_timeout"}
    if ec == "stream_error":
        if stream_started:
            return {"code": "upstream_mid_stream", "label": "Đứt giữa luồng SSE", "source": "upstream_stream"}
        return {"code": "upstream_pre_byte_stream", "label": "Upstream SSE lỗi trước byte đầu", "source": "upstream_stream"}
    if ec == "turn_limit" or _att_attr(last_a, "error_code", "") == "turn_limit_reached":
        return {"code": "upstream_turn_limit", "label": "Hết lượt prompt (upstream)", "source": "upstream_turn_limit"}
    if ec == "429" or st == 429:
        return {"code": "upstream_429", "label": "Upstream 429 / Quota", "source": "upstream_http"}
    if outcome_category == "recovered":
        return {"code": "recovered", "label": "Đã cứu qua failover", "source": "failover_recovered"}
    if outcome_category == "success" and st < 400:
        return {"code": "ok", "label": "Bình thường", "source": "ok"}
    if st >= 500 or ec == "5xx":
        return {"code": "upstream_http_5xx", "label": f"Upstream HTTP {st or 502}", "source": "upstream_http"}
    if 400 <= st < 500 or ec == "4xx":
        return {"code": "upstream_http_4xx", "label": f"Upstream HTTP {st or 400}", "source": "upstream_http"}
    return {"code": "upstream_error", "label": "Lỗi định tuyến/upstream", "source": "upstream"}


def _summarize_json_stage(
    payload: Mapping[str, Any] | None, proto: str, *, kind: Literal["request", "response"]
) -> dict[str, Any]:
    pb_proto = _safe_proto(proto)
    if payload is None or pb_proto is None:
        return {"protocol": proto or "none", "kind": kind, "skipped": True, "schema_ok": True, "anomalies": []}
    try:
        return summarize_protocol_wire(payload, pb_proto, kind=kind)
    except Exception:
        return {"protocol": proto or "none", "kind": kind, "skipped": True, "schema_ok": True, "anomalies": []}


def build_wire_trace_payload(
    *,
    src_proto: str = "",
    dst_proto: str = "",
    is_stream: bool = False,
    stream_started: bool = False,
    client_req_payload: Mapping[str, Any] | None = None,
    upstream_req_payload: Mapping[str, Any] | None = None,
    upstream_res_payload: Mapping[str, Any] | None = None,
    client_res_payload: Mapping[str, Any] | None = None,
    error_wire_shape: Any = None,
    stream_wire_trace: Mapping[str, Any] | None = None,
    outcome_category: str = "success",
    status_code: int = 200,
    error_class: str = "",
    attempts: Sequence[Any] = (),
    known_secrets: Iterable[str] = (),
) -> dict[str, Any]:
    last_up = next((a for a in reversed(attempts) if _att_attr(a, "attempt_kind", "") == "upstream_call"), None)
    eff_dst = dst_proto or str(_att_attr(last_up, "dst_proto", "") or "")
    eff_up_req = upstream_req_payload
    if eff_up_req is None and last_up is not None:
        cand_wire = _att_attr(last_up, "payload_wire", None)
        if isinstance(cand_wire, Mapping) and cand_wire:
            eff_up_req = cand_wire

    stage1 = _summarize_json_stage(client_req_payload, src_proto, kind="request")
    stage2 = _summarize_json_stage(eff_up_req, eff_dst, kind="request")

    st_code = int(status_code or 0)
    up_stream = stream_wire_trace.get("upstream_stream") if isinstance(stream_wire_trace, Mapping) else None
    cl_stream = stream_wire_trace.get("client_stream") if isinstance(stream_wire_trace, Mapping) else None

    if isinstance(up_stream, Mapping):
        stage3: dict[str, Any] = dict(up_stream)
        if error_wire_shape is not None:
            stage3["error_wire_shape"] = error_wire_shape
    elif upstream_res_payload is not None and 200 <= st_code < 300:
        stage3 = _summarize_json_stage(upstream_res_payload, eff_dst, kind="response")
    elif error_wire_shape is not None or st_code >= 400 or error_class:
        stage3 = {
            "protocol": eff_dst or "none",
            "kind": "stream" if is_stream else "response",
            "status_code": st_code,
            "error_class": str(error_class or ""),
            "stream_started": bool(stream_started),
            **({"wire_shape": error_wire_shape} if error_wire_shape is not None else {}),
            "schema_ok": error_wire_shape is None,
            "anomalies": [],
        }
    else:
        stage3 = {"protocol": eff_dst or "none", "kind": "response", "skipped": True, "schema_ok": True, "anomalies": []}

    if isinstance(cl_stream, Mapping):
        stage4: dict[str, Any] = dict(cl_stream)
    elif client_res_payload is not None and 200 <= st_code < 300:
        stage4 = _summarize_json_stage(client_res_payload, src_proto, kind="response")
    elif stream_started and isinstance(up_stream, Mapping):
        stage4 = {
            "protocol": src_proto or "none", "kind": "stream_tap_passthrough", "stream_started": True,
            "frame_count": int(up_stream.get("frame_count") or 0), "status_code": st_code,
            "error_class": str(error_class or ""), "schema_ok": True, "anomalies": [],
        }
    elif st_code >= 400 or error_class:
        stage4 = {
            "protocol": src_proto or "none", "kind": "error_response", "status_code": st_code,
            "error_class": str(error_class or ""), "schema_ok": True, "anomalies": [],
        }
    else:
        stage4 = {"protocol": src_proto or "none", "kind": "response", "skipped": True, "schema_ok": True, "anomalies": []}

    anomalies: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    stages = {"client_req": stage1, "upstream_req": stage2, "upstream_res": stage3, "client_res": stage4}
    for st_name, st_obj in stages.items():
        for raw_a in st_obj.get("anomalies") or ():
            if not isinstance(raw_a, Mapping):
                continue
            item = {
                "stage": st_name,
                "code": str(raw_a.get("code") or "anomaly"),
                "detail": str(raw_a.get("detail") or ""),
                "healed": bool(raw_a.get("healed", False)),
            }
            key = (item["stage"], item["code"], item["detail"])
            if key not in seen:
                seen.add(key)
                anomalies.append(item)

    healed_frames = int((stream_wire_trace or {}).get("healed_frames") or 0) if isinstance(stream_wire_trace, Mapping) else 0
    error_stage = classify_error_stage(outcome_category=outcome_category, status_code=st_code, error_class=error_class,
                                       attempts=attempts, stream_started=stream_started)
    if st_code == 502 and error_stage['code'] == 'upstream_http_5xx' and not stream_started and up_stream is None:
        original = _att_attr(_att_attr(last_up, 'error_wire_shape'), 'http_status')
        if isinstance(original, int) and 500 <= original < 600 and original == _att_attr(last_up, 'status_code'):
            stage3['status_code'] = original
            error_stage['label'] = f'Upstream HTTP {original}'
    payload = {
        "mode": "stream_sse" if is_stream else "json",
        "src_proto": str(src_proto or ""), "dst_proto": eff_dst,
        "error_stage": error_stage, "stages": stages,
        "anomalies": anomalies, "healed_frames": healed_frames, "ok": len(anomalies) == 0 and healed_frames == 0,
    }
    return cast(dict[str, Any], redact_nested_secrets(payload, known_secrets))


def record_wire_trace_event(
    *,
    src_proto: str = "", dst_proto: str = "", is_stream: bool = False, stream_started: bool = False,
    client_req_payload: Mapping[str, Any] | None = None, upstream_req_payload: Mapping[str, Any] | None = None,
    upstream_res_payload: Mapping[str, Any] | None = None, client_res_payload: Mapping[str, Any] | None = None,
    error_wire_shape: Any = None, stream_wire_trace: Mapping[str, Any] | None = None,
    outcome_category: str = "success", status_code: int = 200, error_class: str = "",
    attempts: Sequence[Any] = (), leg_id: str = "", provider_id: str = "", known_secrets: Iterable[str] = (),
) -> dict[str, Any]:
    trace_obj = build_wire_trace_payload(
        src_proto=src_proto, dst_proto=dst_proto, is_stream=is_stream, stream_started=stream_started,
        client_req_payload=client_req_payload, upstream_req_payload=upstream_req_payload,
        upstream_res_payload=upstream_res_payload, client_res_payload=client_res_payload,
        error_wire_shape=error_wire_shape, stream_wire_trace=stream_wire_trace,
        outcome_category=outcome_category, status_code=status_code, error_class=error_class,
        attempts=attempts, known_secrets=known_secrets,
    )
    has_anom = bool(trace_obj["anomalies"] or trace_obj["healed_frames"] > 0)
    ev_code = "NH_WIRE_ANOMALY" if has_anom else "NH_WIRE_TRACE"
    err_lbl = trace_obj["error_stage"]["label"]
    msg = (
        f"Wire anomalies ({len(trace_obj['anomalies'])}, healed={trace_obj['healed_frames']}) [{err_lbl}]"
        if has_anom
        else f"4-stage wire trace ({trace_obj['src_proto']}->{trace_obj['dst_proto'] or 'none'}) [{err_lbl}]"
    )
    record_context_event({
        "severity": "WARNING" if has_anom else "INFO", "category": "wire_trace", "event_code": ev_code,
        "source": "wire_trace_recorder", "leg_id": leg_id, "provider_id": provider_id,
        "field": trace_obj["error_stage"]["code"], "message_redacted": msg, "wire_shape": trace_obj,
    })
    return trace_obj
