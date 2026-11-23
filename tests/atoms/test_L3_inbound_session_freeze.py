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
    assert extract_user_prompt_preview(payload) == "hello world"
