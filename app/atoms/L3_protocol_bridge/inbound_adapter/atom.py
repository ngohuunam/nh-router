"""[ATOM] L3_protocol_bridge/inbound_adapter — Inbound route/protocol mapping, RC06 guard, and InboundContext assembly
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: endpoint_path: str, headers: Mapping[str, str] | None, payload: Mapping[str, Any] -> Outputs: InboundContext
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlsplit

from protocol_bridge import InvalidProtocolPayloadError, StatelessGuardError
from protocol_bridge.types import ProtocolName

from app.atoms.L0_foundation.log_correlation import bind_log_context
from app.atoms.L2_domain.request_classifier import RequestProfile, classify_request
from app.atoms.L3_protocol_bridge.vision_request_diagnostics import record_vision_request
from app.atoms.L3_protocol_bridge.gemini_replay_cache import split_model_effort
from app.atoms.L3_protocol_bridge.inbound_history_turns import count_history_model_turns
from app.atoms.L3_protocol_bridge.history_turn_diagnostics import HistoryMeasurement, record_history_turns
from app.atoms.L3_protocol_bridge.inbound_session_freeze import (
    SESSION_HEADER_PRIORITY,
    TURN_HEADER_PRIORITY,
    extract_user_prompt_preview,
    freeze_payload,
    resolve_session_id,
    resolve_turn_id,
)

_GEMINI_ROUTE_RE = re.compile(r"^/v1beta/models/(.+):(generateContent|streamGenerateContent)$")
_STATIC_ROUTES: dict[str, tuple[ProtocolName, str]] = {
    "/v1/chat/completions": ("openai", "chat_completions"),
    "/v1/messages": ("anthropic", "messages"),
    "/v1/responses": ("openai_responses", "responses"),
}
_STATELESS_SPEC_REF = "docs/vendor-official/openai/conversation-state.md"


@dataclass(frozen=True, slots=True)
class InboundRouteSpec:
    src_proto: ProtocolName
    route_kind: str
    route_model: str
    client_stream: bool
    route_stream_flag: bool | None
    reasoning_effort_override: str = ""


@dataclass(frozen=True, slots=True)
class InboundContext:
    request_id: str
    client_id: str
    endpoint_path: str
    src_proto: ProtocolName
    route_kind: str
    model: str
    client_stream: bool
    route_stream_flag: bool | None
    original_payload: Mapping[str, Any]
    session_id: str
    session_source: str
    prefix_hash: str
    turn_id: str
    turn_source: str
    user_prompt: str
    profile: RequestProfile
    history_model_turns: int = 0
    reasoning_effort_override: str = ""
    responses_history: HistoryMeasurement | None = None


def parse_inbound_route(endpoint_path: str, payload: Mapping[str, Any] | None = None) -> InboundRouteSpec:
    if payload is not None and not isinstance(payload, Mapping):
        raise InvalidProtocolPayloadError(
            "Payload must be a JSON object.",
            code="invalid_protocol_payload",
            http_status=400,
        )
    path = urlsplit(str(endpoint_path or "").strip()).path.rstrip("/") or "/"
    if (static := _STATIC_ROUTES.get(path)) is not None:
        src_proto, route_kind = static
        raw_stream = payload.get("stream") if payload is not None else None
        if raw_stream is not None and not isinstance(raw_stream, bool):
            raise InvalidProtocolPayloadError("'stream' must be a boolean.", code="invalid_stream_flag", http_status=400)
        client_stream = raw_stream is True
        return InboundRouteSpec(
            src_proto=src_proto,
            route_kind=route_kind,
            route_model="",
            client_stream=client_stream,
            route_stream_flag=True if client_stream else None,
        )
    if (gm := _GEMINI_ROUTE_RE.match(path)) is not None:
        raw_rm = unquote(gm.group(1)).strip().removeprefix("models/").strip()
        route_model, effort_override = split_model_effort(raw_rm)
        if not route_model:
            raise InvalidProtocolPayloadError(
                "Gemini route model is empty.",
                code="invalid_gemini_model",
                http_status=400,
            )
        raw_stream = payload.get("stream") if payload is not None else None
        if raw_stream is not None and not isinstance(raw_stream, bool):
            raise InvalidProtocolPayloadError("'stream' must be a boolean.", code="invalid_stream_flag", http_status=400)
        if gm.group(2) == "streamGenerateContent":
            return InboundRouteSpec(
                src_proto="gemini_v1beta",
                route_kind="gemini_stream",
                route_model=route_model,
                client_stream=True,
                route_stream_flag=True,
                reasoning_effort_override=effort_override,
            )
        return InboundRouteSpec(
            src_proto="gemini_v1beta",
            route_kind="gemini_generate",
            route_model=route_model,
            client_stream=False,
            route_stream_flag=False if raw_stream is True else None,
            reasoning_effort_override=effort_override,
        )
    raise InvalidProtocolPayloadError(
        f"Unsupported inbound route: {path!r}",
        code="unsupported_inbound_route",
        http_status=400,
    )


def enforce_stateless_responses_guard(payload: Mapping[str, Any]) -> None:
    for bad_key in ("previous_response_id", "conversation"):
        if payload.get(bad_key) is not None:
            raise StatelessGuardError(
                f"Stateful parameter {bad_key!r} is forbidden in stateless mode.",
                code=f"stateless_{bad_key}_forbidden",
                spec_ref=_STATELESS_SPEC_REF,
            )
    if payload.get("background") is True:
        raise StatelessGuardError(
            "Stateful 'background: true' is forbidden in stateless mode.",
            code="stateless_background_forbidden",
            spec_ref=_STATELESS_SPEC_REF,
        )
    if payload.get("store") is True:
        raise StatelessGuardError(
            "Stateful 'store: true' is forbidden in stateless mode.",
            code="stateless_store_forbidden",
            spec_ref=_STATELESS_SPEC_REF,
        )
    raw_input = payload.get("input")
    if isinstance(raw_input, list) and any(
        isinstance(item, Mapping) and item.get("type") == "item_reference" for item in raw_input
    ):
        raise StatelessGuardError(
            "Stateful input 'item_reference' is forbidden in stateless mode.",
            code="stateless_item_reference_forbidden",
            spec_ref=_STATELESS_SPEC_REF,
        )


def adapt_inbound_request(
    *,
    endpoint_path: str,
    headers: Mapping[str, str] | None,
    payload: Mapping[str, Any],
    client_id: str,
    request_id: str,
) -> InboundContext:
    req_id = str(request_id or "").strip()
    if not req_id:
        raise InvalidProtocolPayloadError("request_id must be non-empty.", code="invalid_request_id", http_status=400)
    cid = str(client_id or "")
    frozen = freeze_payload(payload)
    route = parse_inbound_route(endpoint_path, frozen)
    if route.src_proto == "openai_responses":
        try:
            enforce_stateless_responses_guard(frozen)
        except StatelessGuardError:
            with bind_log_context(request_id=req_id, client_id=cid):
                record_history_turns(frozen, stage="inbound")
            raise
    session_id, session_source, prefix_hash = resolve_session_id(headers, frozen, client_id=cid)
    turn_id, turn_source = resolve_turn_id(headers, frozen, request_id=req_id)
    profile = classify_request(endpoint_path, frozen)
    raw_model = frozen.get("model")
    if raw_model is not None and not isinstance(raw_model, str):
        raise InvalidProtocolPayloadError("'model' must be a string.", code="invalid_model", http_status=400)
    model = (raw_model.strip() if isinstance(raw_model, str) else "") or route.route_model
    turns = count_history_model_turns(route.src_proto, frozen)
    measurement = None
    with bind_log_context(request_id=req_id, client_id=cid, session_id=session_id, turn_id=turn_id):
        record_vision_request(frozen, stage="inbound", protocol=route.src_proto, profile=profile)
        if route.src_proto == "openai_responses":
            measurement = record_history_turns(frozen, stage="inbound", known_turns=turns)
    return InboundContext(
        request_id=req_id,
        client_id=cid,
        endpoint_path=str(endpoint_path),
        src_proto=route.src_proto,
        route_kind=route.route_kind,
        model=model,
        client_stream=route.client_stream,
        route_stream_flag=route.route_stream_flag,
        original_payload=frozen,
        session_id=session_id,
        session_source=session_source,
        prefix_hash=prefix_hash,
        turn_id=turn_id,
        turn_source=turn_source,
        user_prompt=extract_user_prompt_preview(frozen),
        profile=profile,
        history_model_turns=turns,
        responses_history=measurement,
        reasoning_effort_override=route.reasoning_effort_override,
    )
