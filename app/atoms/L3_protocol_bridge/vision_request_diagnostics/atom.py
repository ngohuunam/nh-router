"""[ATOM] L3_protocol_bridge/vision_request_diagnostics — Bounded zero-content VISION request snapshots
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: payload, stage, protocol, leg, profile -> Outputs: bool recorded in request collector
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.log_correlation import get_event_collector, get_log_context, record_context_event
from app.atoms.L0_foundation.vision_payload_metrics import summarize_vision_payload
from app.atoms.L2_domain.request_classifier import IMAGE_TOKEN_ESTIMATE, extract_requested_max_output
from app.atoms.L3_protocol_bridge.log_event_codec import cap_json_bytes

_STAGES = frozenset({"inbound", "client_req", "upstream_req"})
_PROTOCOLS = frozenset({"openai", "openai_responses", "anthropic", "gemini_v1beta"})


def _value(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def _number(obj: Any, key: str) -> int | None:
    value = _value(obj, key)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def record_vision_request(
    payload: Mapping[str, Any], *, stage: str, protocol: str, leg: Any = None, profile: Any = None,
) -> bool:
    """Snapshot preparation, never infer actual model usage or alter routing from reference estimates."""
    if get_event_collector() is None:
        return False
    if profile is not None and _value(profile, "request_type") != "VISION":
        return False
    phase = stage if stage in _STAGES else "unknown"
    ctx = get_log_context()
    attempt_no = ctx.attempt_no if ctx else None
    try:
        metrics = summarize_vision_payload(payload)
        if not metrics["image_count"] and profile is None and not metrics["scan_truncated"]:
            return False
        budget = {
            "max_context": _number(leg, "max_context"),
            "allow_context_up_to": _number(leg, "allow_context_up_to"),
            "allow_output_up_to": _number(leg, "allow_output_up_to"),
            "requested_max_output": extract_requested_max_output(payload),
            "routing_estimated_context_tokens": _number(profile, "estimated_context_tokens"),
            "routing_image_tokens_each": IMAGE_TOKEN_ESTIMATE,
            "input_tokens": None,
            "limits_source": "catalog_not_vendor_verified",
        }
        context = {
            "schema_version": 1, "stage": phase,
            "protocol": protocol if protocol in _PROTOCOLS else "unknown",
            "estimate_method": "legacy_openai_85_170_downscale_reference_only",
            "actual_usage_source": "request_attempt_upstream_usage_when_present",
            "budget": budget, **metrics,
        }
        return record_context_event({
            "severity": "INFO", "category": "vision_request", "event_code": "NH_VISION_REQUEST_METADATA",
            "source": "vision_request_diagnostics", "field": phase,
            "message_redacted": "VISION request metadata; size and reference estimates are not actual usage",
            "context_json": cap_json_bytes(context),
        }, dedupe_key=("vision_request_diagnostics", "NH_VISION_REQUEST_METADATA", phase, attempt_no))
    except Exception:
        # Diagnostic extraction must not change a request outcome; never serialize the exception or its input.
        return record_context_event({
            "severity": "WARNING", "category": "vision_request", "event_code": "NH_VISION_METADATA_UNAVAILABLE",
            "source": "vision_request_diagnostics", "field": phase,
            "message_redacted": "VISION metadata extraction unavailable; request processing continues",
        }, dedupe_key=("vision_request_diagnostics", "NH_VISION_METADATA_UNAVAILABLE", phase, attempt_no))
