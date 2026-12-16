"""Cross-issuer candidate validation against the installed Responses translator."""
import copy

import pytest
from protocol_bridge import translate_request

from app.atoms.L3_protocol_bridge.inbound_session_freeze import freeze_payload
from app.atoms.L3_protocol_bridge.issuer_fence import IssuerFence
from app.atoms.L3_protocol_bridge.responses_replay import compatible_payload


USER = {"role": "user", "content": "run tools"}
REASONING = {"type": "reasoning", "id": "rs_old", "encrypted_content": "ENC_OLD", "summary": []}
CALL = {"type": "function_call", "id": "fc_old", "call_id": "call_1", "name": "web_search", "arguments": '{"q":"abc"}'}
RESULT = {"type": "function_call_output", "id": "fco_old", "call_id": "call_1", "output": "result"}


def test_replay_retains_complete_history_aliases_cache_and_parallel_tool_relationships():
    picture = {"type": "input_image", "image_url": "data:image/png;base64,AAAA"}
    payload = {
        "model": "test", "instructions": "follow", "stream": True, "previous_response_id": None,
        "include": ["reasoning.encrypted_content"], "prompt_cache_key": "client-cache",
        "reasoning": {"effort": "medium", "summary": "auto"},
        "tools": [{"type": "function", "name": name, "parameters": {"type": "object"}} for name in ("web_search", "read")],
        "input": [
            {"role": "developer", "content": "system instructions"},
            USER, {"type": "message", "role": "assistant", "id": "msg_old", "content": "hello", "phase": "commentary"},
            REASONING, CALL, dict(CALL, name="read", call_id="call_2", id="fc_other"),
            dict(RESULT, call_id="call_2", id="fco_other", output=[{"type": "input_text", "text": "file"}, picture]), RESULT,
        ],
    }
    original = copy.deepcopy(payload)
    frozen = freeze_payload(payload)
    replay, reason = compatible_payload(frozen)
    assert reason == "compatible" and replay is not None
    expected = [{k: v for k, v in item.items() if k != "id"} for item in payload["input"] if item != REASONING]
    assert replay["input"] == expected and "previous_response_id" not in replay
    assert not IssuerFence(replay).restricted
    tx = translate_request(replay, "openai_responses", "openai_responses", issuer_id="new", sidecar=None)
    wire = tx.payload
    assert [x["call_id"] for x in wire["input"] if "call_id" in x] == ["call_1", "call_2", "call_2", "call_1"]
    assert wire["input"][2]["phase"] == "commentary"
    assert wire["input"][3]["arguments"] == CALL["arguments"] and wire["input"][3]["name"] == "pb_alias_web_search"
    assert wire["input"][-2]["output"] == expected[-2]["output"] and wire["input"][-1]["output"] == RESULT["output"]
    assert [tool["name"] for tool in wire["tools"]] == ["pb_alias_web_search", "read"]
    assert tx.tool_alias_map["pb_alias_web_search"] == "web_search"
    assert all(wire[key] == payload[key] for key in ("instructions", "include", "stream", "prompt_cache_key", "reasoning"))
    assert all("id" not in item and "encrypted_content" not in item for item in wire["input"])
    assert "ENC_OLD" not in repr(tx) and "fc_old" not in repr(tx)
    replay["input"][-2]["output"].clear()
    replay["tools"][0]["name"] = "changed"
    assert original == frozen == payload


def test_empty_reasoning_can_be_removed_without_changing_the_same_issuer_request():
    payload = {"input": [REASONING, USER], "store": False, "include": ["reasoning.encrypted_content"]}
    before = translate_request(payload, "openai_responses", "openai_responses", issuer_id="original").payload
    replay, reason = compatible_payload(payload)
    assert replay == {**payload, "input": [USER]} and reason == "compatible"
    after = translate_request(payload, "openai_responses", "openai_responses", issuer_id="original").payload
    assert after == before and before["input"][0] == REASONING


@pytest.mark.parametrize("items", [
    [CALL], [RESULT], [RESULT, CALL], [CALL, CALL, RESULT], [CALL, RESULT, RESULT], [CALL, RESULT, CALL, RESULT],
    [CALL, USER, RESULT], [CALL, dict(RESULT, call_id="unmatched")], [dict(CALL, call_id=""), RESULT],
    [dict(CALL, name=" "), RESULT], [dict(CALL, arguments=None), RESULT], [CALL, dict(RESULT, output=None)],
    [dict(CALL, status="in_progress"), RESULT], [CALL, dict(RESULT, status="incomplete")],
    [dict(CALL, call_id=[]), RESULT], [CALL, dict(RESULT, call_id={})],
])
def test_refuses_incomplete_or_ambiguous_tool_history(items):
    payload = {"input": [USER, REASONING, *items]}
    before = copy.deepcopy(payload)
    assert compatible_payload(payload) == (None, "invalid_tool_history")
    assert payload == before


@pytest.mark.parametrize("extra", [
    {"previous_response_id": "resp_secret"}, {"conversation": "conv_secret"}, {"store": True}, {"background": True},
    {"prompt": {"id": "pmpt_secret"}}, {"input": [USER, {"type": "item_reference", "id": "msg_secret"}]},
    {"input": [{"role": "user", "content": [{"type": "input_file", "file_id": "file_secret"}]}]},
    {"input": [USER, CALL, dict(RESULT, output=[{"type": "input_image", "file_id": "file_secret"}])]},
])
def test_refuses_remote_state_even_alongside_local_history(extra):
    payload = {"input": [USER, REASONING], **extra}
    assert compatible_payload(payload) == (None, "stateful_reference")


@pytest.mark.parametrize("item", [
    {"type": "compaction", "encrypted_content": "opaque"}, {"type": "custom_tool_call", "call_id": "call_unknown"},
    {"type": "unknown"}, {"type": "configuration_update"}, {"type": "mcp_call"},
    {"role": "assistant", "content": [{"type": "refusal", "refusal": "denied"}]},
    {"role": "user", "content": [{"type": "input_text", "text": "text", "encrypted_content": "opaque"}]},
    {"role": "assistant", "content": "visible", "extra": {"encrypted_content": "opaque"}},
    dict(REASONING, content=[{"type": "reasoning_text", "text": "text"}]),
])
def test_refuses_unknown_or_lossy_items(item):
    assert compatible_payload({"input": [USER, item]}) == (None, "opaque_history")


@pytest.mark.parametrize("response", [[CALL, RESULT], [{"role": "assistant", "content": "done"}, USER]])
def test_signal_summary_omission_only_with_complete_history(response):
    reason = dict(REASONING, summary=[{"type": "summary_text", "text": "preserve"}])
    payload = {"input": [USER, reason, *response]}
    replay, code = compatible_payload(payload)
    assert code == "compatible_without_summary" and replay
    assert replay["input"] == [USER, *[{k: v for k, v in part.items() if k != "id"} for part in response]]
    assert "preserve" not in repr(replay) and "preserve" in repr(payload)
    assert compatible_payload({"input": [USER, reason]}) == (None, "unsupported_summary")
    assert compatible_payload({"input": [USER, reason, USER]}) == (None, "unsupported_summary")
    assert compatible_payload({"input": [USER, CALL, RESULT, USER, reason]}) == (None, "unsupported_summary")
    tx = translate_request({"input": [USER, {"type": "reasoning", "summary": reason["summary"]}, CALL, RESULT]},
                           "openai_responses", "openai_responses", issuer_id="new", sidecar=None)
    assert not any(item["type"] == "reasoning" for item in tx.payload["input"])


@pytest.mark.parametrize("extra", [
    {"metadata": {"encrypted_content": "opaque"}}, {"reasoning": {"context": {"encrypted_content": "opaque"}}},
    {"tool_choice": {"type": "item_reference", "id": "resp_old"}}, {"response_id": "resp_old"},
    {"tools": [{"type": "file_search", "vector_store_ids": ["vs_1"]}]},
])
def test_refuses_opaque_extras(extra):
    assert compatible_payload({"input": [USER, REASONING], **extra}) == (None, "opaque_history")


@pytest.mark.parametrize("extra", [
    {"metadata": {"parameters": {"encrypted_content": "opaque"}}},
    {"metadata": {"schema": {"file_id": "file_old"}}},
    {"tools": [{"type": "function", "name": "lookup", "parameters": {"encrypted_content": "opaque"}}]},
])
def test_does_not_treat_every_field_named_schema_as_a_schema(extra):
    assert compatible_payload({"input": [USER, REASONING], **extra}) == (None, "opaque_history")


def test_tool_schema_properties_named_like_issuer_fields_are_plain_data():
    properties = {key: {"type": "string"} for key in ("file_id", "response_id", "encrypted_content")}
    tool = {"type": "function", "name": "web_search", "parameters": {"type": "object", "properties": properties}}
    payload = {"input": [USER, REASONING, CALL, RESULT], "tools": [tool]}
    replay, code = compatible_payload(payload)
    assert code == "compatible" and replay["tools"] == [tool]
    assert translate_request(replay, "openai_responses", "openai_responses").payload["tools"][0]["parameters"] == tool["parameters"]


def test_no_opaque_item_id_can_double_as_a_call_id():
    payload = {"input": [USER, REASONING, dict(CALL, call_id="fc_old"), dict(RESULT, call_id="fc_old")]}
    assert compatible_payload(payload) == (None, "invalid_tool_history")


def test_only_full_stateless_native_input_is_eligible():
    for data in [None, "partial", {"role": "user", "content": "hi"}]:
        assert compatible_payload({"input": data}) == (None, "invalid_history")
    assert compatible_payload({"input": [CALL, RESULT, USER]}) == (None, "missing_history")


@pytest.mark.parametrize("items", [[], [REASONING], [{"role": "developer", "content": "instructions"}, REASONING]])
def test_refuses_when_no_user_context_survives(items):
    assert compatible_payload({"input": items}) == (None, "missing_history")


@pytest.mark.parametrize("item", [None, [], "", {"role": "user"}, {"role": "user", "content": []}, {"type": "message"}])
def test_refuses_malformed_history(item):
    assert compatible_payload({"input": [USER, item]}) == (None, "invalid_history")


MISSING_CIPHER = {"type": "reasoning", "id": "rs_missing",
                  "summary": [{"type": "summary_text", "text": "keep"}]}


def test_drop_ciphertext_never_invents_reasoning():
    assistant = {"role": "assistant", "content": "done"}
    payload = {"input": [USER, REASONING, MISSING_CIPHER, assistant]}
    assert compatible_payload(payload) == (None, "invalid_history")
    replay, reason = compatible_payload(payload, drop_ciphertext=True)
    assert reason == "cold_resume" and replay is not None
    assert replay["input"] == [USER, assistant]
    assert "keep" not in repr(replay) and "ENC_OLD" not in repr(replay)
    bare = {"type": "reasoning", "id": "rs_bare"}
    replay, reason = compatible_payload({"input": [USER, bare, assistant]}, drop_ciphertext=True)
    assert reason == "cold_resume" and replay["input"] == [USER, assistant]
    replay, reason = compatible_payload({"input": [USER, REASONING]}, drop_ciphertext=True)
    assert reason == "compatible" and replay["input"] == [USER]
    encrypted_summary = dict(REASONING, summary=MISSING_CIPHER["summary"])
    replay, reason = compatible_payload({"input": [USER, encrypted_summary, assistant]}, drop_ciphertext=True)
    assert reason == "compatible_without_summary" and replay["input"] == [USER, assistant]


@pytest.mark.parametrize("items,code", [
    ([USER, dict(MISSING_CIPHER, status="in_progress"), {"role": "assistant", "content": "done"}], "invalid_history"),
    ([USER, dict(MISSING_CIPHER, extra="x"), {"role": "assistant", "content": "done"}], "opaque_history"),
    ([USER, dict(MISSING_CIPHER, summary=[{"type": "summary_text", "text": "x", "file_id": "f"}]),
      {"role": "assistant", "content": "done"}], "unsupported_summary"),
    ([USER, MISSING_CIPHER, CALL], "invalid_tool_history"),
    ([USER, MISSING_CIPHER, USER], "unsupported_summary"),
])
def test_drop_ciphertext_still_refuses_unsafe_history(items, code):
    assert compatible_payload({"input": items}, drop_ciphertext=True) == (None, code)
