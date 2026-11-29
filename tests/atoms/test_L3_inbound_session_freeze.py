"""Unit tests for L3_protocol_bridge/inbound_session_freeze."""
from __future__ import annotations

import copy

import pytest
from protocol_bridge import InvalidProtocolPayloadError

from app.atoms.L3_protocol_bridge.inbound_session_freeze import (
    extract_user_prompt_preview,
    freeze_payload,
    resolve_session_id,
    resolve_turn_id,
)


def test_freeze_payload_is_deep_readonly_and_deepcopyable() -> None:
    src = {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]}
    frozen = freeze_payload(src)
    src["messages"][0]["content"] = "mutated"
    assert frozen["messages"][0]["content"] == "hi"

    with pytest.raises(TypeError):
        frozen["model"] = "other"  # type: ignore[index]
    with pytest.raises(TypeError):
        frozen["messages"].append({})

    cloned = copy.deepcopy(frozen)
    assert type(cloned) is dict
    assert type(cloned["messages"]) is list

    with pytest.raises(InvalidProtocolPayloadError):
        freeze_payload(["not-an-object"])  # type: ignore[arg-type]


def test_resolve_session_turn_and_prompt_preview() -> None:
    payload = {
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "hello   world"}]},
        ],
        "metadata": {"turn_id": "turn-42"},
    }
    sid, ssrc, pfx = resolve_session_id({"X-Claude-Session-Id": "sess-9"}, payload, client_id="cli-1")
    assert sid == "sess-9"
    assert ssrc == "header:x-claude-session-id"
    assert len(pfx) > 0

    tid, tsrc = resolve_turn_id(None, payload, request_id="req-1")
    assert tid == "turn-42"
    assert tsrc == "payload:metadata.turn_id"
    assert extract_user_prompt_preview(payload) == ""


def test_resolve_turn_id_groups_tool_loops_across_all_4_protocols() -> None:
    # 1. OpenAI Chat tool loop + repeated second user prompt
    oai_step1 = {"model": "gpt-5", "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "Analyze repo"}]}
    oai_step2 = {
        "model": "gpt-5",
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "Analyze repo"},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "Read", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "file body"},
        ],
    }
    oai_turn2 = {
        "messages": [*oai_step2["messages"], {"role": "assistant", "content": "Done."}, {"role": "user", "content": "Analyze repo"}],
    }
    t1_s1, src1 = resolve_turn_id(None, oai_step1, request_id="r1")
    t1_s2, src2 = resolve_turn_id({}, oai_step2, request_id="r2")
    t2, src3 = resolve_turn_id({}, oai_turn2, request_id="r3")
    assert src1 == src2 == src3 == "payload:user_turn"
    assert t1_s1.startswith("turn_1_") and t1_s1 == t1_s2
    assert t2.startswith("turn_2_") and t2 != t1_s1

    # 2. OpenAI Responses tool loop (list input & string input) matches Chat hash
    resp_s1 = {
        "model": "gpt-5",
        "input": [
            {"type": "message", "role": "developer", "content": "sys"},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Analyze repo"}]},
        ],
    }
    resp_s2 = {
        "model": "gpt-5",
        "input": [
            *resp_s1["input"],
            {"type": "function_call", "call_id": "c1", "name": "Read", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c1", "output": "ok"},
        ],
    }
    resp_t2 = {"input": [*resp_s2["input"], {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Next step"}]}]}
    rt1, rsrc1 = resolve_turn_id(None, resp_s1, request_id="rr1")
    rt1_b, rsrc2 = resolve_turn_id(None, resp_s2, request_id="rr2")
    rt_str, rsrc_s = resolve_turn_id(None, {"input": "Analyze repo"}, request_id="rr_s")
    rt2, _ = resolve_turn_id(None, resp_t2, request_id="rr3")
    assert rsrc1 == rsrc2 == rsrc_s == "payload:user_turn"
    assert rt1 == rt1_b == rt_str == t1_s1
    assert rt2.startswith("turn_2_") and rt2 != rt1

    # 3. Anthropic Messages tool_result + cache_control movement still stays in turn 1
    anth_s1 = {"messages": [{"role": "user", "content": [{"type": "text", "text": "Fix bug", "cache_control": {"type": "ephemeral"}}]}]}
    anth_s2 = {
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "Fix bug"}]},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "tu1", "name": "Read", "input": {}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu1", "content": "ok"}, {"type": "text", "text": "<system-reminder>ok</system-reminder>"}]},
        ]
    }
    at1, asrc1 = resolve_turn_id(None, anth_s1, request_id="ra1")
    at2, asrc2 = resolve_turn_id(None, anth_s2, request_id="ra2")
    assert asrc1 == asrc2 == "payload:user_turn"
    assert at1.startswith("turn_1_") and at1 == at2

    # 4. Gemini v1beta contents tool loop stays in turn 1 and matches canonical hash
    gem_s1 = {"contents": [{"role": "user", "parts": [{"text": "Analyze repo"}]}]}
    gem_s2 = {
        "contents": [
            *gem_s1["contents"],
            {"role": "model", "parts": [{"functionCall": {"name": "Read", "args": {}}}]},
            {"role": "user", "parts": [{"functionResponse": {"name": "Read", "response": {"ok": True}}}]},
        ]
    }
    gt1, gsrc1 = resolve_turn_id(None, gem_s1, request_id="rg1")
    gt2, gsrc2 = resolve_turn_id(None, gem_s2, request_id="rg2")
    assert gsrc1 == gsrc2 == "payload:user_turn"
    assert gt1 == gt2 == t1_s1

    # 5. Header/metadata override, empty/non-chat fallback, and Zero-Content G01 check
    assert resolve_turn_id({"x-turn-id": "hdr-9"}, oai_step1, request_id="rx") == ("hdr-9", "header:x-turn-id")
    assert resolve_turn_id({}, {**oai_step1, "metadata": {"turn_id": "meta-7"}}, request_id="rx") == ("meta-7", "payload:metadata.turn_id")
    assert resolve_turn_id(None, {}, request_id="req-empty") == ("single_req-empty", "fallback")
    assert resolve_turn_id(None, {"prompt": "draw a cat"}, request_id="req-img") == ("single_req-img", "fallback")
    secret_prompt = "SuperSecretPromptTokenXYZ"
    sec_tid, sec_src = resolve_turn_id(None, {"messages": [{"role": "user", "content": secret_prompt}]}, request_id="req-sec")
    assert sec_src == "payload:user_turn" and sec_tid.startswith("turn_1_")
    assert secret_prompt not in sec_tid and "SuperSecret" not in sec_tid


def test_resolve_turn_id_ignores_dsh_synthetic_user_injections() -> None:
    s1 = {
        "model": "gpt-6.1-sol",
        "input": [
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Fix logs"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<system-reminder>ctx</system-reminder>"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Time sampled while preparing turn 1, step 1: 2026-11-29"}]},
        ],
    }
    s2 = {
        "model": "gpt-6.1-sol",
        "input": [
            *s1["input"],
            {"type": "function_call", "call_id": "c1", "name": "Read", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c1", "output": "ok"},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<system-reminder>step 2</system-reminder>"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Background subagent rev finished"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Agent lead sent a message: check"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "background job pwsh-1 finished"}]},
        ],
    }
    s3 = {
        "model": "gpt-6.1-sol",
        "input": [
            *s2["input"],
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "commit + push"}]},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Time sampled while preparing turn 2, step 1: 2026-11-29"}]},
        ],
    }
    t1_a, src_a = resolve_turn_id(None, s1, request_id="d1")
    t1_b, src_b = resolve_turn_id(None, s2, request_id="d2")
    t2, src_c = resolve_turn_id(None, s3, request_id="d3")
    assert src_a == src_b == src_c == "payload:user_turn"
    assert t1_a.startswith("turn_1_") and t1_a == t1_b
    assert t2.startswith("turn_2_") and t2 != t1_a
