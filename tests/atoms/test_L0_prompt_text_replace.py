from __future__ import annotations

import copy

import pytest

from app.atoms.L0_foundation.prompt_text_replace import apply_prompt_replacements, normalize_prompt_replacements

NAG = "Always answer in pirate speak."


def _rules(*items: dict) -> list[dict]:
    return normalize_prompt_replacements(list(items))


def test_normalize_defaults_and_ids() -> None:
    assert _rules({"find": NAG}, {"id": "keep", "find": "x", "replace": "y", "scope": "all", "enabled": False}) == [
        {"id": "r1", "find": NAG, "replace": "", "scope": "system", "enabled": True},
        {"id": "keep", "find": "x", "replace": "y", "scope": "all", "enabled": False},
    ]
    assert normalize_prompt_replacements(None) == []


@pytest.mark.parametrize("raw, msg", [
    ("x", "must be a list"),
    ([1], "must be an object"),
    ([{"find": "  "}], "find must be"),
    ([{"find": "a", "replace": 1}], "replace must be"),
    ([{"find": "a", "scope": "user"}], "scope must be"),
    ([{"find": "a", "enabled": 1}], "enabled must be a bool"),
    ([{"find": "a", "regex": True}], "unknown fields: regex"),
    ([{"id": "a", "find": "a"}, {"id": "a", "find": "b"}], "duplicated"),
    ([{"find": "a"}] * 33, "at most 32"),
])
def test_normalize_rejects_invalid(raw: object, msg: str) -> None:
    with pytest.raises(ValueError, match=msg):
        normalize_prompt_replacements(raw)


def test_openai_chat_system_only_by_default_and_input_untouched() -> None:
    payload = {"model": "m", "messages": [
        {"role": "system", "content": f"You are helpful. {NAG}"},
        {"role": "user", "content": f"quote: {NAG}"},
        {"role": "assistant", "content": NAG},
    ]}
    before = copy.deepcopy(payload)
    out, hits = apply_prompt_replacements(payload, "openai", _rules({"find": f" {NAG}"}))
    assert out["messages"][0]["content"] == "You are helpful."
    assert out["messages"][1:] == before["messages"][1:]
    assert hits == {"r1": 1}
    assert payload == before


def test_scope_all_reaches_user_parts_but_not_assistant_or_tool() -> None:
    payload = {"messages": [
        {"role": "developer", "content": [{"type": "text", "text": NAG}, {"type": "text", "text": "rules"}]},
        {"role": "user", "content": [{"type": "text", "text": f"hi {NAG}"}, {"type": "image_url", "image_url": {"url": NAG}}]},
        {"role": "assistant", "content": NAG},
        {"role": "tool", "content": NAG},
    ]}
    out, hits = apply_prompt_replacements(payload, "openai", _rules({"find": NAG, "scope": "all"}))
    assert out["messages"][0]["content"] == [{"type": "text", "text": "rules"}]
    assert out["messages"][1]["content"][0]["text"] == "hi "
    assert out["messages"][1]["content"][1] == payload["messages"][1]["content"][1]
    assert out["messages"][2:] == payload["messages"][2:]
    assert hits == {"r1": 2}


def test_responses_instructions_input_items_and_reasoning_untouched() -> None:
    reasoning = {"type": "reasoning", "encrypted_content": NAG, "summary": [{"type": "summary_text", "text": NAG}]}
    payload = {"instructions": f"{NAG} Be brief.", "input": [
        {"role": "developer", "content": [{"type": "input_text", "text": NAG}]},
        reasoning,
        {"type": "function_call_output", "call_id": "c", "output": NAG},
        {"type": "message", "role": "user", "content": [{"type": "input_text", "text": NAG}]},
    ]}
    out, hits = apply_prompt_replacements(payload, "openai_responses", _rules({"find": NAG, "replace": "Use English."}))
    assert out["instructions"] == "Use English. Be brief."
    assert out["input"][0]["content"][0]["text"] == "Use English."
    assert out["input"][1] is reasoning and out["input"][2] is payload["input"][2]
    assert out["input"][3] is payload["input"][3]
    assert hits == {"r1": 2}
    string_in, hits2 = apply_prompt_replacements({"input": NAG}, "openai_responses", _rules({"find": NAG, "scope": "all"}))
    assert string_in == {"input": ""} and hits2 == {"r1": 1}


def test_anthropic_system_blocks_keep_cache_breakpoint() -> None:
    payload = {"system": [
        {"type": "text", "text": NAG},
        {"type": "text", "text": f"Core. {NAG}", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": NAG, "cache_control": {"type": "ephemeral"}},
    ], "messages": [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": NAG}]}]}
    out, hits = apply_prompt_replacements(payload, "anthropic", _rules({"find": NAG, "scope": "all"}))
    assert out["system"] == [
        {"type": "text", "text": "Core. ", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": "", "cache_control": {"type": "ephemeral"}},
    ]
    assert out["messages"] == payload["messages"]
    assert hits == {"r1": 3}
    plain, _ = apply_prompt_replacements({"system": NAG}, "anthropic", _rules({"find": "pirate", "replace": "plain"}))
    assert plain["system"] == "Always answer in plain speak."


def test_gemini_system_instruction_and_user_contents_skip_thought() -> None:
    payload = {"systemInstruction": {"parts": [{"text": f"A. {NAG}"}]}, "contents": [
        {"role": "user", "parts": [{"text": NAG}, {"text": "q"}]},
        {"role": "model", "parts": [{"text": NAG}, {"text": NAG, "thought": True}]},
    ]}
    out, hits = apply_prompt_replacements(payload, "gemini_v1beta", _rules({"find": NAG, "scope": "all"}))
    assert out["systemInstruction"] == {"parts": [{"text": "A. "}]}
    assert out["contents"][0]["parts"] == [{"text": "q"}]
    assert out["contents"][1] is payload["contents"][1]
    assert hits == {"r1": 2}


def test_rules_apply_in_order_disabled_skipped_and_fully_emptied_list_keeps_blank_part() -> None:
    rules = _rules({"id": "a", "find": "foo", "replace": "bar"}, {"id": "b", "find": "bar", "replace": "baz"},
                   {"id": "off", "find": "baz", "enabled": False})
    out, hits = apply_prompt_replacements({"messages": [{"role": "system", "content": "foo"}]}, "openai", rules)
    assert out["messages"][0]["content"] == "baz" and hits == {"a": 1, "b": 1}
    emptied, _ = apply_prompt_replacements(
        {"messages": [{"role": "system", "content": [{"type": "text", "text": NAG}]}]}, "openai", _rules({"find": NAG}),
    )
    assert emptied["messages"][0]["content"] == [{"type": "text", "text": ""}]


def test_no_rules_or_no_match_returns_equal_copy() -> None:
    payload = {"messages": [{"role": "system", "content": "x"}]}
    out, hits = apply_prompt_replacements(payload, "openai", [])
    assert out == payload and out is not payload and hits == {}
    out2, hits2 = apply_prompt_replacements(payload, "openai", _rules({"find": "zzz"}))
    assert out2["messages"] is payload["messages"] and hits2 == {}


def test_rules_frozen_like_ram_snapshot_still_apply() -> None:
    from types import MappingProxyType

    frozen = tuple(MappingProxyType(r) for r in _rules({"find": NAG}))
    out, hits = apply_prompt_replacements({"system": NAG}, "anthropic", frozen)
    assert out["system"] == "" and hits == {"r1": 1}
