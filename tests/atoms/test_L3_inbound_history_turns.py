"""Unit tests for L3_protocol_bridge/inbound_history_turns (Atom #128)."""
from __future__ import annotations

import pytest

from app.atoms.L3_protocol_bridge.inbound_history_turns import count_history_model_turns
from app.atoms.L3_protocol_bridge.inbound_session_freeze import freeze_payload


def test_responses_structural_categories() -> None:
    from app.atoms.L3_protocol_bridge.inbound_history_turns import classify_responses_item

    assert classify_responses_item({'role': 'assistant'}) == 'assistant_msg'
    assert classify_responses_item({'type': 'reasoning'}) == 'assistant_other'
    assert classify_responses_item({'type': 'function_call_output'}) == 'boundary'


def test_openai_chat_counts_assistant_turns_and_excludes_bare_prefill() -> None:
    # 1 user prompt + 15 assistant/tool steps (some parallel) + 1 final assistant + next user = 16
    msgs: list[dict[str, object]] = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "Do work"},
    ]
    for i in range(15):
        msgs.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": f"c{i}_a", "type": "function", "function": {"name": "Read", "arguments": "{}"}},
                    {"id": f"c{i}_b", "type": "function", "function": {"name": "Grep", "arguments": "{}"}},
                ],
            }
        )
        msgs.append({"role": "tool", "tool_call_id": f"c{i}_a", "content": "ok1"})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}_b", "content": "ok2"})
    msgs.append({"role": "assistant", "content": "All done"})
    msgs.append({"role": "user", "content": "Next question"})
    assert count_history_model_turns("openai", {"messages": msgs}) == 16

    # Trailing bare assistant prefill is excluded
    prefill = {"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Sure:"}]}
    assert count_history_model_turns("openai", prefill) == 0

    # Trailing assistant with tool_calls or legacy function_call is NOT bare prefill
    tc_tail = {
        "messages": [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function"}]},
        ]
    }
    fc_tail = {
        "messages": [
            {"role": "user", "content": "hi"},
            {"role": "assistant", "content": None, "function_call": {"name": "f", "arguments": "{}"}},
        ]
    }
    assert count_history_model_turns("openai", tc_tail) == 1
    assert count_history_model_turns("openai", fc_tail) == 1


def test_anthropic_messages_counts_assistant_turns_and_excludes_bare_prefill() -> None:
    payload = {
        "system": "sys",
        "messages": [
            {"role": "user", "content": "Fix bug"},
            {
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "plan"},
                    {"type": "tool_use", "id": "tu1", "name": "Read", "input": {}},
                    {"type": "tool_use", "id": "tu2", "name": "Search", "input": {}},
                ],
            },
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": "tu1", "content": "a"},
                    {"type": "tool_result", "tool_use_id": "tu2", "content": "b"},
                ],
            },
            {"role": "assistant", "content": [{"type": "text", "text": "Fixed."}]},
            {"role": "user", "content": "Verify"},
        ],
    }
    assert count_history_model_turns("anthropic", payload) == 2

    # Trailing bare assistant prefill excluded
    prefill = {
        "messages": [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": [{"type": "text", "text": "Hi!"}]},
            {"role": "user", "content": "Continue"},
            {"role": "assistant", "content": "Prefix"},
        ]
    }
    assert count_history_model_turns("anthropic", prefill) == 1

    # Trailing assistant containing tool_use is NOT bare prefill
    tu_tail = {
        "messages": [
            {"role": "user", "content": "Run"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]},
        ]
    }
    assert count_history_model_turns("anthropic", tu_tail) == 1


def test_gemini_v1beta_counts_model_turns_and_excludes_bare_prefill() -> None:
    payload = {
        "systemInstruction": {"parts": [{"text": "sys"}]},
        "contents": [
            {"role": "user", "parts": [{"text": "Check"}]},
            {
                "role": "model",
                "parts": [
                    {"thought": True, "text": "hmm"},
                    {"functionCall": {"name": "Read", "args": {}}},
                    {"functionCall": {"name": "List", "args": {}}},
                ],
            },
            {
                "role": "user",
                "parts": [
                    {"functionResponse": {"name": "Read", "response": {"ok": True}}},
                    {"functionResponse": {"name": "List", "response": {"ok": True}}},
                ],
            },
            {"role": "model", "parts": [{"text": "Checked."}]},
            {"parts": [{"text": "Follow up without explicit role"}]},
        ],
    }
    assert count_history_model_turns("gemini_v1beta", payload) == 2

    # Trailing bare model prefill excluded; functionCall / function_call tail kept
    prefill = {"contents": [{"role": "user", "parts": [{"text": "hi"}]}, {"role": "model", "parts": [{"text": "{"}]}]}
    assert count_history_model_turns("gemini_v1beta", prefill) == 0

    fc_snake = {
        "contents": [
            {"role": "user", "parts": [{"text": "hi"}]},
            {"role": "model", "parts": [{"function_call": {"name": "Read", "args": {}}}]},
        ]
    }
    assert count_history_model_turns("gemini_v1beta", fc_snake) == 1


def test_openai_responses_contiguous_runs_parallel_multi_reasoning_and_boundaries() -> None:
    # String input -> 0
    assert count_history_model_turns("openai_responses", {"input": "hello"}) == 0

    inp = [
        {"type": "message", "role": "developer", "content": "sys"},
        {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Start"}]},
        # Turn 1: multi-reasoning + commentary assistant msg + 3 parallel function_calls -> 1 run
        {"type": "reasoning", "id": "rs_1", "encrypted_content": "enc1", "summary": []},
        {"type": "reasoning", "id": "rs_2", "encrypted_content": "enc2", "summary": []},
        {"type": "message", "role": "assistant", "phase": "commentary", "content": [{"type": "output_text", "text": "Checking"}]},
        {"type": "function_call", "call_id": "c1", "name": "Read", "arguments": "{}"},
        {"type": "function_call", "call_id": "c2", "name": "Grep", "arguments": "{}"},
        {"type": "function_call", "call_id": "c3", "name": "List", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "c1", "output": "o1"},
        {"type": "function_call_output", "call_id": "c2", "output": "o2"},
        {"type": "function_call_output", "call_id": "c3", "output": "o3"},
        {"type": "message", "role": "developer", "content": "injected reminder"},
        # Turn 2: built-in shell_call + shell_call_output -> 1 run
        {"type": "shell_call", "call_id": "s1", "action": {}},
        {"type": "shell_call_output", "call_id": "s1", "output": "ok"},
        # Turn 3: omitted type assistant message -> 1 run
        {"role": "assistant", "content": "Done step 2"},
        {"type": "compaction", "encrypted_content": "cmp1"},
        # Turn 4: web_search_call + mcp_approval_request -> 1 run
        {"type": "web_search_call", "id": "ws1"},
        {"type": "mcp_approval_request", "id": "ma1"},
        {"type": "mcp_approval_response", "approval_request_id": "ma1", "approve": True},
        {"type": "message", "role": "user", "content": "Final question"},
    ]
    assert count_history_model_turns("openai_responses", {"input": inp}) == 4

    # Trailing single bare assistant message excluded (prefill)
    prefill = {
        "input": [
            {"type": "message", "role": "user", "content": "hi"},
            {"type": "message", "role": "assistant", "content": "prefill"},
        ]
    }
    assert count_history_model_turns("openai_responses", prefill) == 0

    # Trailing reasoning + assistant message (len=2) is NOT bare prefill
    non_prefill = {
        "input": [
            {"type": "message", "role": "user", "content": "hi"},
            {"type": "reasoning", "id": "r1"},
            {"type": "message", "role": "assistant", "content": "answer"},
        ]
    }
    assert count_history_model_turns("openai_responses", non_prefill) == 1


@pytest.mark.parametrize(
    ("proto", "payload"),
    [
        ("openai", None),
        ("openai", {}),
        ("openai", {"messages": []}),
        ("openai", {"messages": [{"role": "system", "content": "only sys"}, {"role": "developer", "content": "dev"}]}),
        ("anthropic", {"messages": []}),
        ("gemini_v1beta", {"contents": []}),
        ("openai_responses", {"input": []}),
        ("openai_responses", {"input": [{"role": "developer", "content": "only dev"}]}),
        ("unknown_proto", {"messages": [{"role": "assistant", "content": "x"}]}),
        ("openai", {"prompt": "draw a cat"}),
    ],
)
def test_empty_system_only_unknown_and_media_payloads_return_zero(proto: str, payload: dict[str, object] | None) -> None:
    assert count_history_model_turns(proto, payload) == 0


def test_frozen_readonly_payload_zero_mutation_and_cache_safe() -> None:
    raw = {
        "model": "gpt-5",
        "input": [
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hi"}]},
            {"type": "reasoning", "id": "r1", "encrypted_content": "opaque_sig"},
            {"type": "function_call", "call_id": "c1", "name": "Read", "arguments": "{}"},
            {"type": "function_call_output", "call_id": "c1", "output": "ok"},
            {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Next"}]},
        ],
        "tools": [{"type": "function", "name": "z_tool"}, {"type": "function", "name": "a_tool"}],
    }
    frozen = freeze_payload(raw)
    assert count_history_model_turns("openai_responses", frozen) == 1
    assert [t["name"] for t in frozen["tools"]] == ["z_tool", "a_tool"]
    assert frozen["input"][1]["encrypted_content"] == "opaque_sig"
