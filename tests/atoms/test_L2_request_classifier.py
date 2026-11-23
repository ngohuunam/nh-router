"""Tests for L2_domain/request_classifier."""
from __future__ import annotations

import copy
import pytest

from app.atoms.L2_domain.request_classifier import (
    IMAGE_TOKEN_ESTIMATE,
    REQUEST_TYPES,
    RequestProfile,
    classify_request,
    estimate_tokens,
    extract_requested_max_output,
    payload_contains_image,
    payload_has_tools,
    profile_for_request_type,
)


def test_endpoint_short_circuit_image_and_video() -> None:
    rich_payload = {
        "model": "img-1",
        "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "https://x/a.png"}}]}],
        "tools": [{"type": "function", "function": {"name": "f"}}],
        "max_tokens": 512,
    }
    img = classify_request("/v1/images/generations", rich_payload)
    assert img == RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)

    img_q = classify_request("  /IMAGES/GENERATIONS?n=2  ", {"prompt": "draw a cat"})
    assert img_q == RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)

    vid = classify_request("/v1/videos/generations?async=1", rich_payload)
    assert vid == RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)


def test_openai_chat_text_tool_and_vision_variants() -> None:
    p_text = classify_request("/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}]})
    assert p_text.request_type == "TEXT_TOOL"
    assert p_text.required_capabilities == frozenset({"TEXT"})
    assert p_text.has_tool is False

    p_tools = classify_request(
        "/v1/chat/completions",
        {
            "messages": [{"role": "user", "content": "call weather"}],
            "tools": [{"type": "function", "function": {"name": "get_weather"}}],
        },
    )
    assert p_tools.request_type == "TEXT_TOOL"
    assert p_tools.required_capabilities == frozenset({"TEXT", "TOOL"})
    assert p_tools.has_tool is True

    p_legacy_fn = classify_request(
        "/v1/chat/completions",
        {"messages": [{"role": "user", "content": "hi"}], "functions": [{"name": "legacy_fn"}]},
    )
    assert p_legacy_fn.has_tool is True
    assert p_legacy_fn.required_capabilities == frozenset({"TEXT", "TOOL"})

    p_vision_dict = classify_request(
        "/v1/chat/completions",
        {
            "messages": [
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "https://example.com/a.jpg"}}]}
            ],
            "tools": [{"type": "function", "function": {"name": "describe"}}],
        },
    )
    assert p_vision_dict.request_type == "VISION"
    assert p_vision_dict.required_capabilities == frozenset({"VISION", "TOOL"})

    p_vision_str = classify_request(
        "/v1/chat/completions",
        {"messages": [{"role": "user", "content": [{"image_url": "data:image/png;base64,AAAA"}]}]},
    )
    assert p_vision_str.request_type == "VISION"
    assert p_vision_str.required_capabilities == frozenset({"VISION"})


def test_openai_responses_input_shapes() -> None:
    p_str = classify_request("/v1/responses", {"input": "Hello world", "max_output_tokens": 128})
    assert p_str.request_type == "TEXT_TOOL"
    assert p_str.requested_max_output == 128

    p_msg = classify_request(
        "/v1/responses",
        {
            "input": [
                {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "look"},
                        {"type": "input_image", "image_url": "https://example.com/x.png"},
                    ],
                }
            ]
        },
    )
    assert p_msg.request_type == "VISION"

    p_top = classify_request("/v1/responses", {"input": [{"type": "input_image", "image_url": "https://x/1.png"}]})
    assert p_top.request_type == "VISION"

    p_fco = classify_request(
        "/v1/responses",
        {
            "input": [
                {
                    "type": "function_call_output",
                    "call_id": "c1",
                    "output": [{"type": "input_image", "image_url": "https://x/2.png"}],
                }
            ]
        },
    )
    assert p_fco.request_type == "VISION"


def test_anthropic_image_document_and_tool_result_blocks() -> None:
    p_img_b64 = classify_request(
        "/v1/messages",
        {
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA=="}}],
                }
            ]
        },
    )
    assert p_img_b64.request_type == "VISION"

    p_img_tool_result = classify_request(
        "/v1/messages",
        {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "t1",
                            "content": [{"type": "image", "source": {"type": "url", "url": "https://x/img.png"}}],
                        }
                    ],
                }
            ]
        },
    )
    assert p_img_tool_result.request_type == "VISION"

    p_doc = classify_request(
        "/v1/messages",
        {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "JVBERi0="}}
                    ],
                }
            ]
        },
    )
    assert p_doc.request_type == "TEXT_TOOL"
    assert p_doc.required_capabilities == frozenset({"TEXT"})


def test_gemini_v1beta_inline_file_data_and_function_declarations() -> None:
    p_inline_img = classify_request(
        "/v1beta/models/gemini-2.5-flash:generateContent",
        {
            "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/jpeg", "data": "AAAA"}}]}],
            "tools": [{"functionDeclarations": [{"name": "lookup", "parameters": {"type": "object"}}]}],
            "generationConfig": {"maxOutputTokens": 4096},
        },
    )
    assert p_inline_img.request_type == "VISION"
    assert p_inline_img.required_capabilities == frozenset({"VISION", "TOOL"})
    assert p_inline_img.requested_max_output == 4096

    p_snake_file = classify_request(
        "/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse",
        {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"functionResponse": {"name": "f", "response": {}, "parts": [{"file_data": {"mime_type": "image/png", "file_uri": "gs://b/i.png"}}]}}
                    ],
                }
            ],
            "tools": [{"functionDeclarations": []}],
        },
    )
    assert p_snake_file.request_type == "VISION"
    assert p_snake_file.has_tool is False

    p_audio_pdf = classify_request(
        "/v1beta/models/gemini-2.5-flash:generateContent",
        {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}},
                        {"fileData": {"mimeType": "application/pdf", "fileUri": "https://x/a.pdf"}},
                    ],
                }
            ]
        },
    )
    assert p_audio_pdf.request_type == "TEXT_TOOL"


def test_tool_schema_property_named_image_url_not_misclassified() -> None:
    payload = {
        "messages": [{"role": "user", "content": "Fetch info about an image url parameter"}],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "analyze_link",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "image_url": {"type": "string", "description": "An image_url field"},
                            "inlineData": {"type": "object"},
                        },
                    },
                },
            }
        ],
    }
    assert payload_contains_image(payload) is False
    prof = classify_request("/v1/chat/completions", payload)
    assert prof.request_type == "TEXT_TOOL"
    assert prof.required_capabilities == frozenset({"TEXT", "TOOL"})


def test_max_output_precedence_zero_vs_none_and_invalid() -> None:
    assert extract_requested_max_output({}) is None
    assert extract_requested_max_output(None) is None
    assert extract_requested_max_output({"max_output_tokens": 0, "max_completion_tokens": 50, "max_tokens": 100}) == 0
    assert extract_requested_max_output({"max_completion_tokens": 200, "max_tokens": 100}) == 200
    assert extract_requested_max_output({"max_tokens": 100, "generationConfig": {"maxOutputTokens": 300}}) == 100
    assert extract_requested_max_output({"generationConfig": {"maxOutputTokens": 300}}) == 300
    assert extract_requested_max_output({"generation_config": {"max_output_tokens": 0}}) == 0

    # Invalid values (bool, negative, str, float) ignored safely
    assert (
        extract_requested_max_output(
            {
                "max_output_tokens": True,
                "max_completion_tokens": False,
                "max_tokens": -5,
                "generationConfig": {"maxOutputTokens": "123"},
            }
        )
        is None
    )
    assert extract_requested_max_output({"max_output_tokens": 12.5, "max_tokens": 77}) == 77


def test_estimate_tokens_multimodal_base64_safety_and_non_mutation() -> None:
    assert estimate_tokens(None) == 0
    assert estimate_tokens({}) == 0

    b64_blob = "A" * 200_000
    payload = {
        "system": "Be concise.",
        "systemInstruction": {"parts": [{"text": "Follow instructions."}]},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this image"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_blob}"}},
                ],
            },
            {
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64_blob}},
                    {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64_blob}, "title": "Spec"},
                ],
            },
        ],
        "contents": [{"parts": [{"inlineData": {"mimeType": "image/png", "data": b64_blob}}]}],
        "tools": [{"type": "function", "function": {"name": "ping"}}],
    }
    snapshot_before = copy.deepcopy(payload)
    est = estimate_tokens(payload)
    assert payload == snapshot_before
    # 4 media items * IMAGE_TOKEN_ESTIMATE (256) + small text/tools overhead, nowhere near 50,000+
    assert est >= 4 * IMAGE_TOKEN_ESTIMATE
    assert est < 4 * IMAGE_TOKEN_ESTIMATE + 500

    # Cycle safety check
    cyclic: dict[str, object] = {"role": "user", "content": []}
    cyclic["content"].append(cyclic)  # type: ignore[attr-defined]
    assert estimate_tokens({"messages": [cyclic]}) >= 0
    assert payload_contains_image({"messages": [cyclic]}) is False


def test_profile_for_request_type_and_invalid_inputs() -> None:
    assert REQUEST_TYPES == ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")
    assert profile_for_request_type("text_tool") == RequestProfile("TEXT_TOOL", frozenset({"TEXT"}), 0, None, False)
    assert profile_for_request_type("TEXT_TOOL", has_tool=True, estimated_context_tokens=42, requested_max_output=0) == RequestProfile(
        "TEXT_TOOL", frozenset({"TEXT", "TOOL"}), 42, 0, True
    )
    assert profile_for_request_type("VISION", has_tool=True) == RequestProfile("VISION", frozenset({"VISION", "TOOL"}), 0, None, True)
    assert profile_for_request_type("IMAGE", has_tool=True) == RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)
    assert profile_for_request_type("VIDEO", has_tool=True) == RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)

    with pytest.raises(ValueError):
        profile_for_request_type("AUDIO")

    with pytest.raises(TypeError):
        classify_request("/v1/chat/completions", ["not", "a", "mapping"])  # type: ignore[arg-type]
