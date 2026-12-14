"""Unit tests for L3_protocol_bridge/inbound_adapter (Atom #24)."""
from __future__ import annotations

import copy, json
import pytest
from protocol_bridge import InvalidProtocolPayloadError, StatelessGuardError, compute_prefix_fingerprint, translate_request

from app.atoms.L3_protocol_bridge.inbound_adapter import (
    SESSION_HEADER_PRIORITY,
    TURN_HEADER_PRIORITY,
    InboundContext,
    InboundRouteSpec,
    adapt_inbound_request,
    enforce_stateless_responses_guard,
    extract_user_prompt_preview,
    freeze_payload,
    parse_inbound_route,
    resolve_session_id,
    resolve_turn_id,
)


def test_history_diagnostics_keep_stateless_rejection() -> None:
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context

    collector = RequestEventCollector()
    with bind_log_context(collector=collector), pytest.raises(StatelessGuardError):
        adapt_inbound_request(endpoint_path='/v1/responses', headers={}, payload={'previous_response_id': 'private'},
                              client_id='cli', request_id='req-test')
    event, = collector.snapshot()
    assert event['context']['history_model_turns'] is None and event['context']['confidence'] == 'unknown'
    assert 'private' not in str(event)


def test_route_mapping_all_4_protocols_and_stream_flags() -> None:
    r1 = parse_inbound_route("/v1/chat/completions", {"model": "gpt-4o", "messages": []})
    assert isinstance(r1, InboundRouteSpec)
    assert (r1.src_proto, r1.route_kind, r1.client_stream, r1.route_stream_flag) == ("openai", "chat_completions", False, None)

    r2 = parse_inbound_route("/v1/messages", {"model": "claude-3-5-sonnet", "stream": True})
    assert (r2.src_proto, r2.route_kind, r2.client_stream, r2.route_stream_flag) == ("anthropic", "messages", True, True)

    r3 = parse_inbound_route("/v1/responses", {"model": "gpt-5", "stream": False})
    assert (r3.src_proto, r3.route_kind, r3.client_stream, r3.route_stream_flag) == ("openai_responses", "responses", False, None)

    r4 = parse_inbound_route("/v1beta/models/gemini-2.5-pro:generateContent", {"contents": []})
    assert (r4.src_proto, r4.route_kind, r4.route_model, r4.client_stream, r4.route_stream_flag) == (
        "gemini_v1beta", "gemini_generate", "gemini-2.5-pro", False, None
    )

    r4_accidental = parse_inbound_route("/v1beta/models/gemini-2.5-pro:generateContent", {"stream": True})
    assert (r4_accidental.client_stream, r4_accidental.route_stream_flag) == (False, False)

    r5 = parse_inbound_route("/v1beta/models/gemini-2.5%2Dflash:streamGenerateContent?alt=sse", {})
    assert (r5.src_proto, r5.route_kind, r5.route_model, r5.client_stream, r5.route_stream_flag) == (
        "gemini_v1beta", "gemini_stream", "gemini-2.5-flash", True, True
    )

    with pytest.raises(InvalidProtocolPayloadError) as exc_bad_route:
        parse_inbound_route("/v1/images/generations", {})
    assert exc_bad_route.value.code == "unsupported_inbound_route"

    with pytest.raises(InvalidProtocolPayloadError) as exc_bad_stream:
        parse_inbound_route("/v1/chat/completions", {"stream": "yes"})
    assert exc_bad_stream.value.code == "invalid_stream_flag"


def test_rc03_original_payload_immutable_and_tools_order_preserved() -> None:
    caller_payload = {
        "model": "gpt-4o",
        "messages": [{"role": "user", "content": "Call tools in order"}],
        "tools": [
            {"type": "function", "function": {"name": "zebra_tool", "parameters": {"type": "object"}}},
            {"type": "function", "function": {"name": "alpha_tool", "parameters": {"type": "object"}}},
        ],
    }
    ctx = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload=caller_payload,
        client_id="cli_1",
        request_id="req_1",
    )
    assert isinstance(ctx, InboundContext)
    with pytest.raises(TypeError):
        ctx.original_payload["model"] = "mutated"  # type: ignore[index]

    caller_payload["model"] = "tampered"
    caller_payload["messages"][0]["content"] = "tampered"  # type: ignore[index]
    caller_payload["tools"].reverse()  # type: ignore[attr-defined]

    assert ctx.original_payload["model"] == "gpt-4o"
    assert ctx.original_payload["messages"][0]["content"] == "Call tools in order"
    assert [t["function"]["name"] for t in ctx.original_payload["tools"]] == ["zebra_tool", "alpha_tool"]

    tx = translate_request(
        ctx.original_payload,
        ctx.src_proto,
        "openai",
        target_model="gpt-4o",
        issuer_id="leg_1:cred_1",
        session_id=ctx.session_id,
        stream=ctx.route_stream_flag,
    )
    assert tx.zero_copy is True


def test_rc01_session_id_priority_and_cross_protocol_fingerprint() -> None:
    assert SESSION_HEADER_PRIORITY == ("x-session-id", "x-conversation-id", "x-claude-session-id")
    base_payload = {
        "model": "gpt-4o",
        "prompt_cache_key": "pck_1",
        "safety_identifier": "safe_1",
        "metadata": {"session_id": "meta_sess", "user_id": "meta_user"},
        "messages": [{"role": "user", "content": "hi"}],
    }
    sid, src, phash = resolve_session_id(
        {"x-session-id": "   ", "X-Conversation-Id": "conv_1", "X-Claude-Session-Id": "cl_1"},
        base_payload,
        client_id="cli_a",
    )
    assert (sid, src) == ("conv_1", "header:x-conversation-id")
    assert len(phash) == 32

    sid2, src2, _ = resolve_session_id(None, base_payload, client_id="cli_a")
    assert (sid2, src2) == ("pck_1", "payload:prompt_cache_key")

    sid3, src3, _ = resolve_session_id(
        None,
        {"metadata": {"user_id": "u_99"}, "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli_a",
    )
    assert (sid3, src3) == ("u_99", "payload:metadata.user_id")

    # Cross-protocol prefix fingerprint must match between /v1/chat/completions and /v1/responses
    turn1 = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "Hello cross-proto"}]},
        client_id="cli_x",
        request_id="req_t1",
    )
    turn2 = adapt_inbound_request(
        endpoint_path="/v1/responses",
        headers={},
        payload={"model": "gpt-5", "input": [{"role": "user", "content": "Hello cross-proto"}]},
        client_id="cli_x",
        request_id="req_t2",
    )
    assert turn1.session_source == "prefix_fingerprint"
    assert turn1.session_id == turn2.session_id
    assert turn1.prefix_hash == turn2.prefix_hash

    turn_other = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "Hello cross-proto"}]},
        client_id="cli_y",
        request_id="req_t3",
    )
    assert turn_other.prefix_hash != turn1.prefix_hash


def test_turn_id_header_payload_and_single_fallback() -> None:
    assert TURN_HEADER_PRIORITY == ("x-turn-id", "x-claude-turn-id")
    assert resolve_turn_id({"X-Claude-Turn-Id": "turn_c"}, {"metadata": {"turn_id": "turn_m"}}, request_id="r1") == (
        "turn_c",
        "header:x-claude-turn-id",
    )
    assert resolve_turn_id({"x-turn-id": "turn_h"}, {"metadata": {"turn_id": "turn_m"}}, request_id="r1") == (
        "turn_h",
        "header:x-turn-id",
    )
    assert resolve_turn_id({}, {"metadata": {"turn_id": "turn_m"}}, request_id="r1") == (
        "turn_m",
        "payload:metadata.turn_id",
    )
    assert resolve_turn_id(None, {}, request_id="r99") == ("single_r99", "fallback")


@pytest.mark.parametrize(
    ("bad_payload", "expected_code"),
    [
        ({"model": "gpt-5", "previous_response_id": "resp_1", "input": "hi"}, "stateless_previous_response_id_forbidden"),
        ({"model": "gpt-5", "conversation": "conv_1", "input": "hi"}, "stateless_conversation_forbidden"),
        ({"model": "gpt-5", "background": True, "input": "hi"}, "stateless_background_forbidden"),
        ({"model": "gpt-5", "store": True, "input": "hi"}, "stateless_store_forbidden"),
        ({"model": "gpt-5", "input": [{"type": "item_reference", "id": "rs_1"}]}, "stateless_item_reference_forbidden"),
    ],
)
def test_rc06_stateless_responses_guard_blocks_all_5_stateful_fields(bad_payload: dict[str, object], expected_code: str) -> None:
    with pytest.raises(StatelessGuardError) as exc_info:
        adapt_inbound_request(
            endpoint_path="/v1/responses",
            headers={},
            payload=bad_payload,
            client_id="cli_1",
            request_id="req_1",
        )
    assert exc_info.value.http_status == 400
    assert exc_info.value.to_error_dict()["error"]["code"] == expected_code

    # Valid stateless variants pass
    enforce_stateless_responses_guard({"model": "gpt-5", "store": False, "background": False, "input": "hello"})


def test_adapt_inbound_request_profile_model_and_user_prompt() -> None:
    ctx_vision = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={"X-Session-Id": "sess_v"},
        payload={
            "model": "claude-sonnet-4-5",
            "max_tokens": 512,
            "tools": [{"name": "lookup", "input_schema": {"type": "object"}}],
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}},
                        {"type": "text", "text": "  Describe   this image  "},
                    ],
                }
            ],
        },
        client_id="cli_1",
        request_id="req_v",
    )
    assert ctx_vision.profile.request_type == "VISION"
    assert ctx_vision.profile.has_tool is True
    assert ctx_vision.model == "claude-sonnet-4-5"
    assert ctx_vision.user_prompt == ""

    ctx_gem = adapt_inbound_request(
        endpoint_path="/v1beta/models/gemini-2.5-pro:generateContent",
        headers={},
        payload={"contents": [{"role": "user", "parts": [{"text": "Explain Gemini"}]}]},
        client_id="cli_1",
        request_id="req_g",
    )
    assert ctx_gem.model == "gemini-2.5-pro"
    assert ctx_gem.profile.request_type == "TEXT_TOOL"
    assert extract_user_prompt_preview(ctx_gem.original_payload) == ""

    with pytest.raises(InvalidProtocolPayloadError):
        freeze_payload(["not", "a", "dict"])  # type: ignore[arg-type]


def test_rc03_deep_immutability_and_gemini_model_stream_validation() -> None:
    ctx = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={
            "model": "gpt-4o",
            "messages": [{"role": "user", "content": "hi"}],
            "tools": [{"type": "function", "function": {"name": "alpha", "parameters": {"type": "object"}}}],
        },
        client_id="cli_deep",
        request_id="req_deep",
    )
    assert isinstance(ctx.original_payload, dict)
    assert isinstance(ctx.original_payload["tools"], list)

    with pytest.raises(TypeError, match="read-only"):
        ctx.original_payload["tools"][0]["function"]["name"] = "evil"  # type: ignore[index]
    with pytest.raises(TypeError, match="read-only"):
        ctx.original_payload["tools"].append({"type": "function"})  # type: ignore[attr-defined]
    with pytest.raises(TypeError, match="read-only"):
        ctx.original_payload.pop("model")  # type: ignore[attr-defined]
    with pytest.raises(TypeError, match="read-only"):
        ctx.original_payload.update({"x": 1})  # type: ignore[attr-defined]

    # Must remain compatible with json.dumps, deepcopy, prefix fingerprint, and zero_copy translate_request
    assert json.loads(json.dumps(ctx.original_payload))["tools"][0]["function"]["name"] == "alpha"
    cloned = copy.deepcopy(ctx.original_payload)
    assert type(cloned) is dict and type(cloned["tools"]) is list
    cloned["tools"][0]["function"]["name"] = "mutated_copy"
    assert ctx.original_payload["tools"][0]["function"]["name"] == "alpha"
    assert compute_prefix_fingerprint("cli_deep", ctx.original_payload) == ctx.prefix_hash

    tx = translate_request(
        ctx.original_payload,
        "openai",
        "openai",
        target_model="gpt-4o",
        issuer_id="leg_1:cred_1",
        session_id=ctx.session_id,
        stream=ctx.route_stream_flag,
    )
    assert tx.zero_copy is True and type(tx.payload) is dict

    # Whitespace model in Gemini body must fall back to URL route_model
    ctx_gem_ws = adapt_inbound_request(
        endpoint_path="/v1beta/models/gemini-2.5-pro:generateContent",
        headers={},
        payload={"model": "   ", "contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
        client_id="cli_gem",
        request_id="req_gem_ws",
    )
    assert ctx_gem_ws.model == "gemini-2.5-pro"

    # Non-boolean stream on Gemini routes must raise InvalidProtocolPayloadError(invalid_stream_flag)
    for bad_stream in ("true", 1, 0):
        for ep in (
            "/v1beta/models/gemini-2.5-pro:generateContent",
            "/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse",
        ):
            with pytest.raises(InvalidProtocolPayloadError) as exc_gem_stream:
                parse_inbound_route(ep, {"stream": bad_stream, "contents": []})
            assert exc_gem_stream.value.code == "invalid_stream_flag"
            assert exc_gem_stream.value.http_status == 400


def test_gemini_route_urlencoded_colon_and_models_prefix() -> None:
    r_colon = parse_inbound_route("/v1beta/models/gpt-4o%3Alatest:generateContent", {"contents": []})
    assert (r_colon.src_proto, r_colon.route_kind, r_colon.route_model, r_colon.client_stream) == (
        "gemini_v1beta", "gemini_generate", "gpt-4o:latest", False
    )

    r_decoded_colon = parse_inbound_route("/v1beta/models/gpt-4o:latest:streamGenerateContent?alt=sse", {})
    assert (r_decoded_colon.src_proto, r_decoded_colon.route_kind, r_decoded_colon.route_model, r_decoded_colon.client_stream) == (
        "gemini_v1beta", "gemini_stream", "gpt-4o:latest", True
    )

    r_prefixed = parse_inbound_route("/v1beta/models/models%2Fgpt-4o:generateContent", {})
    assert (r_prefixed.src_proto, r_prefixed.route_kind, r_prefixed.route_model) == (
        "gemini_v1beta", "gemini_generate", "gpt-4o"
    )

    with pytest.raises(InvalidProtocolPayloadError) as exc_empty:
        parse_inbound_route("/v1beta/models/models%2F:generateContent", {})
    assert exc_empty.value.code == "invalid_gemini_model"
    assert exc_empty.value.http_status == 400


def test_rc01_cross_protocol_content_block_normalization_preserves_rc03() -> None:
    chat_ctx = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={
            "model": "gpt-5",
            "messages": [
                {"role": "system", "content": "RC01 fixed sys"},
                {"role": "user", "content": "First user prompt"},
            ],
        },
        client_id="cli_rc01",
        request_id="req_c",
    )
    resp_ctx = adapt_inbound_request(
        endpoint_path="/v1/responses",
        headers={},
        payload={
            "model": "gpt-5",
            "store": False,
            "input": [
                {"type": "message", "role": "system", "content": [{"type": "input_text", "text": "RC01 fixed sys"}]},
                {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "First user prompt"}]},
                {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "ok"}]},
            ],
        },
        client_id="cli_rc01",
        request_id="req_r",
    )
    anth_ctx = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 128,
            "messages": [
                {"role": "system", "content": [{"type": "text", "text": "RC01 fixed sys"}]},
                {"role": "user", "content": [{"type": "text", "text": "First user prompt"}]},
            ],
        },
        client_id="cli_rc01",
        request_id="req_a",
    )
    gem_ctx = adapt_inbound_request(
        endpoint_path="/v1beta/models/gemini-2.5-pro:generateContent",
        headers={},
        payload={
            "contents": [
                {"role": "system", "parts": [{"text": "RC01 fixed sys"}]},
                {"role": "user", "parts": [{"text": "First user prompt"}]},
            ]
        },
        client_id="cli_rc01",
        request_id="req_g",
    )
    assert chat_ctx.prefix_hash == resp_ctx.prefix_hash == anth_ctx.prefix_hash == gem_ctx.prefix_hash
    assert chat_ctx.session_id == resp_ctx.session_id == anth_ctx.session_id == gem_ctx.session_id
    assert chat_ctx.turn_source == resp_ctx.turn_source == anth_ctx.turn_source == gem_ctx.turn_source == "payload:user_turn"
    assert chat_ctx.turn_id == resp_ctx.turn_id == anth_ctx.turn_id == gem_ctx.turn_id
    assert chat_ctx.turn_id.startswith("turn_1_")
    assert chat_ctx.history_model_turns == 0
    assert resp_ctx.history_model_turns == 0  # trailing bare assistant message excluded
    assert anth_ctx.history_model_turns == 0
    assert gem_ctx.history_model_turns == 0

    resumed_ctx = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={
            "model": "gpt-5",
            "messages": [
                {"role": "user", "content": "q1"},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function"}]},
                {"role": "tool", "tool_call_id": "c1", "content": "ok"},
                {"role": "assistant", "content": "a1"},
                {"role": "user", "content": "q2"},
            ],
        },
        client_id="cli_rc01",
        request_id="req_resumed",
    )
    assert resumed_ctx.history_model_turns == 2
    # RC03: original_payload remains untouched structured list & read-only
    assert isinstance(resp_ctx.original_payload["input"][0]["content"], list)
    with pytest.raises(TypeError, match="read-only"):
        resp_ctx.original_payload["input"][0]["content"] = "mutated"  # type: ignore[index]

    # Mixed multimodal content (image + text) is NOT flattened into text-only
    vis_ctx = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 128,
            "messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AA=="}}, {"type": "text", "text": "First user prompt"}]}],
        },
        client_id="cli_rc01",
        request_id="req_v",
    )
    txt_ctx = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "First user prompt"}]},
        client_id="cli_rc01",
        request_id="req_t",
    )
    assert vis_ctx.prefix_hash != txt_ctx.prefix_hash


@pytest.mark.parametrize("bad_model", [123, ["gpt-4o"], {"id": "gpt-4o"}, True])
def test_m7_r1_non_string_model_rejected_with_400(bad_model: Any) -> None:
    from protocol_bridge import InvalidProtocolPayloadError

    with pytest.raises(InvalidProtocolPayloadError) as exc_info:
        adapt_inbound_request(
            endpoint_path="/v1/chat/completions",
            headers={},
            payload={"model": bad_model, "messages": [{"role": "user", "content": "hi"}]},
            client_id="cli_bad_model",
            request_id="req_bad_model",
        )
    assert exc_info.value.http_status == 400
    assert exc_info.value.code == "invalid_model"


def test_antigravity_effort_suffix_extracted_into_override() -> None:
    ctx = adapt_inbound_request(
        endpoint_path="/v1beta/models/gpt-5-codex@high:streamGenerateContent",
        headers={},
        payload={"contents": [{"role": "user", "parts": [{"text": "hello"}]}]},
        client_id="cli-antigravity-byom",
        request_id="req_eff",
    )
    assert ctx.model == "gpt-5-codex"
    assert ctx.reasoning_effort_override == "high"
