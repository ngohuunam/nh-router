"""[ATOM] L3_protocol_bridge/history_turn_diagnostics — Request-local Responses history observations
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: Responses payload, stage, optional baseline -> Outputs: HistoryMeasurement or None
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from app.atoms.L0_foundation.log_correlation import get_event_collector, get_log_context, record_context_event
from app.atoms.L3_protocol_bridge.inbound_history_turns import classify_responses_item, count_history_model_turns

_CATEGORIES = {"boundary": 0, "assistant_msg": 1, "assistant_other": 2}
_BOUNDARIES = frozenset({
    "function_call_output", "custom_tool_call_output", "computer_call_output", "shell_call_output",
    "local_shell_call_output", "apply_patch_call_output", "tool_search_output", "mcp_approval_response",
    "configuration_update", "additional_tools",
})


@dataclass(frozen=True, slots=True)
class HistoryMeasurement:
    turns: int | None
    confidence: str
    reason: str
    # Only the three categories consumed by the counter. Never attach this sequence to diagnostics.
    shape: bytes = field(repr=False)


def _structure(payload: Mapping[str, Any]) -> tuple[bytes | None, str]:
    if any(payload.get(key) is not None for key in ("previous_response_id", "conversation")):
        return None, "external_state"
    items = payload.get("input")
    if isinstance(items, str):
        return b"", ""
    if not isinstance(items, list):
        return None, "missing_input"
    shape = bytearray()
    reason = ""
    seen_message = False
    for item in items:
        if not isinstance(item, Mapping):
            return None, "invalid_item"
        kind = item.get("type", "message")
        if not isinstance(kind, str):
            return None, "invalid_item"
        kind = kind.strip().lower()
        if kind == "item_reference":
            return None, "item_reference"
        category = classify_responses_item(item)
        shape.append(_CATEGORIES[category])
        if category == "assistant_msg":
            if seen_message:
                reason = reason or "multiple_messages"
            seen_message = True
        elif category == "boundary":
            seen_message = False
            if kind == "compaction":
                reason = "compaction"
            elif kind == "message" and item.get("role") in ("user", "system", "developer"):
                continue
            elif kind not in _BOUNDARIES:
                reason = reason or "unrecognized_item"
    if shape and shape[-1] == _CATEGORIES["assistant_msg"] and (len(shape) == 1 or shape[-2] == _CATEGORIES["boundary"]):
        reason = reason or "possible_prefill"
    return bytes(shape), reason


def record_history_turns(
    payload: Mapping[str, Any], *, stage: Literal["inbound", "upstream_req"],
    baseline: HistoryMeasurement | None = None, known_turns: int | None = None,
) -> HistoryMeasurement | None:
    """Observe the actual history without changing legacy turn/session accounting."""
    if get_event_collector() is None or stage not in ("inbound", "upstream_req"):
        return None
    ctx = get_log_context()
    attempt = ctx.attempt_no if ctx else None
    reused = False
    try:
        shape, reason = _structure(payload)
        if shape is None:
            result = HistoryMeasurement(None, "unknown", reason, b"")
        else:
            turns = known_turns
            if baseline is not None and baseline.turns is not None and baseline.shape == shape:
                turns, reused = baseline.turns, True
            if turns is None:
                turns = count_history_model_turns("openai_responses", payload)
            result = HistoryMeasurement(turns, "estimated" if reason else "observed", reason or "visible_history", shape)
    except Exception:
        # Never propagate payload data through exception text or alter request handling.
        result = HistoryMeasurement(None, "unknown", "measurement_failed", b"")
    record_context_event({
        "severity": "INFO", "category": "history_turns", "event_code": "NH_HISTORY_TURNS",
        "source": "history_turn_diagnostics", "field": stage,
        "message_redacted": "Responses history observation",
        "context": {"rule_version": 1, "stage": stage, "history_model_turns": result.turns,
                    "confidence": result.confidence, "reason": result.reason, "reused": reused},
    }, dedupe_key=("history_turn_diagnostics", "NH_HISTORY_TURNS", stage, attempt))
    return None if result.reason == "measurement_failed" else result
