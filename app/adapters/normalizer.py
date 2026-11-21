"""Facade mỏng (<= 70 dòng) cho Protocol Normalization & SSE Stream Translators."""

from __future__ import annotations

from typing import Any

from app.adapters.norm_atoms import (
    AnthropicToOpenAIStreamTranslator,
    OpenAIToAnthropicStreamTranslator,
    ResponsesToOpenAIStreamTranslator,
    anthropic_to_openai_request,
    anthropic_to_openai_response,
    anthropic_to_responses_request,
    normalize_openai_payload,
    openai_to_anthropic_request,
    openai_to_anthropic_response,
    openai_to_responses_request,
    responses_to_openai_response,
)


def translate_request(
    client_protocol: str,
    upstream_protocol: str,
    payload: dict[str, Any],
    target_model: str,
    max_output_limit: int = 64000,
) -> dict[str, Any]:
    """Chuẩn hoá request từ client_protocol sang upstream_protocol."""
    if client_protocol == upstream_protocol:
        if upstream_protocol == "openai":
            return normalize_openai_payload(payload, target_model, max_output_limit)
        out = dict(payload)
        out["model"] = target_model
        return out
    if client_protocol == "openai" and upstream_protocol == "anthropic":
        return openai_to_anthropic_request(payload, target_model, max_output_limit)
    if client_protocol == "anthropic" and upstream_protocol == "openai":
        return anthropic_to_openai_request(payload, target_model, max_output_limit)
    if upstream_protocol == "openai_responses":
        if client_protocol == "anthropic":
            return anthropic_to_responses_request(payload, target_model, max_output_limit)
        return openai_to_responses_request(payload, target_model, max_output_limit)
    return normalize_openai_payload(payload, target_model, max_output_limit)


def translate_response(
    client_protocol: str,
    upstream_protocol: str,
    resp: dict[str, Any],
    model_id: str,
) -> dict[str, Any]:
    """Chuyển đổi non-stream response từ upstream_protocol về client_protocol."""
    if client_protocol == upstream_protocol:
        return resp
    oai = responses_to_openai_response(resp, model_id) if upstream_protocol == "openai_responses" else (
        anthropic_to_openai_response(resp, model_id) if upstream_protocol == "anthropic" else resp
    )
    if client_protocol == "anthropic":
        return openai_to_anthropic_response(oai, model_id)
    return oai
