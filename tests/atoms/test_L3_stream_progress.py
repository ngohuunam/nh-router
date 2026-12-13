"""Unit tests for semantic stream progress classification."""
from __future__ import annotations

from app.atoms.L3_protocol_bridge.stream_progress import semantic_kinds


def test_lifecycle_heartbeat_and_empty_deltas_are_not_progress() -> None:
    lines = (
        'event: response.created\n',
        'data: {"type":"response.created"}\n',
        'event: keepalive\n',
        'data: {}\n',
        'event: response.output_text.delta\n',
        'data: {"type":"response.output_text.delta","delta":""}\n',
    )
    assert semantic_kinds(lines) == ()


def test_text_reasoning_tool_and_completion_are_classified() -> None:
    lines = (
        'event: response.reasoning_summary_text.delta\n',
        'data: {"type":"response.reasoning_summary_text.delta","delta":"think"}\n',
        'event: response.function_call_arguments.delta\n',
        'data: {"type":"response.function_call_arguments.delta","delta":"{}"}\n',
        'event: response.output_text.delta\n',
        'data: {"type":"response.output_text.delta","delta":"hello"}\n',
        'event: response.completed\n',
        'data: {"type":"response.completed"}\n',
    )
    assert semantic_kinds(lines) == ("reasoning", "tool", "text", "completion")


def test_other_protocol_tool_and_completion_frames_are_classified() -> None:
    lines = (
        'event: content_block_start\n',
        'data: {"type":"content_block_start","content_block":{"type":"tool_use"}}\n',
        'event: message_stop\n',
        'data: {"type":"message_stop"}\n',
    )
    assert semantic_kinds(lines) == ("tool", "completion")


def test_gemini_same_frame_parts_and_finish_are_all_observed():
    frame = ('data: {"candidates":[{"content":{"parts":[{"text":"result"},{"functionCall":{"name":"run"}}]},'
             '"finishReason":"STOP"}]}\r\n\r\n')
    assert semantic_kinds([frame]) == ('text', 'tool', 'completion')


def test_whitespace_and_malformed_frames_do_not_renew_deadline():
    assert semantic_kinds(['data: {"type":"response.output_text.delta","delta":"   "}\n\n']) == ()
    assert semantic_kinds(['event: message_stop\ndata: {\n\n']) == ()
    assert semantic_kinds(['data: {"choices":[{"delta":{"content":"   "}}]}\n\n']) == ()
    assert semantic_kinds(['data: {"type":"heartbeat","choices":[{"delta":{"content":"hello"}}]}\n\n']) == ()
