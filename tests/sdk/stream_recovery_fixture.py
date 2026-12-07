"""Synthetic, content-free acceptance fixtures shared by router and SDK tests."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import httpx
from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from tests.atoms.test_L3_stream_and_response_bridge import _make_open_stream


def response_frames(*, marker="FAILED_ONLY", error=None, success=False, tools=False, terminal_event="response.failed"):
    """Reasoning + 120 deltas, with deliberately regressed failed sequence."""
    frames = []
    def emit(kind, **data):
        body = {"type": kind, "sequence_number": len(frames), **data}
        frames.append(f"event: {kind}\ndata: {json.dumps(body, separators=(',', ':'))}\n\n".encode())
    emit("response.created", response={"id": "resp_" + marker, "model": "gpt-5", "status": "in_progress"})
    emit("response.in_progress", response={"id": "resp_" + marker, "status": "in_progress"})
    reasoning = {"id": "rs_" + marker, "type": "reasoning", "summary": []}
    emit("response.output_item.added", output_index=0, item=reasoning)
    emit("response.reasoning_summary_part.added", item_id=reasoning["id"], output_index=0, summary_index=0,
         part={"type": "summary_text", "text": ""})
    emit("response.reasoning_summary_text.delta", item_id=reasoning["id"], output_index=0, summary_index=0, delta=marker + " reasoning")
    emit("response.reasoning_summary_text.done", item_id=reasoning["id"], output_index=0, summary_index=0, text=marker + " reasoning")
    emit("response.reasoning_summary_part.done", item_id=reasoning["id"], output_index=0, summary_index=0,
         part={"type": "summary_text", "text": marker + " reasoning"})
    reasoning = {**reasoning, "encrypted_content": "ENC_" + marker,
                 "summary": [{"type": "summary_text", "text": marker + " reasoning"}]}
    emit("response.output_item.done", output_index=0, item=reasoning)
    msg = {"id": "msg_" + marker, "type": "message", "role": "assistant", "content": [], "status": "in_progress"}
    emit("response.output_item.added", output_index=1, item=msg)
    emit("response.content_part.added", item_id=msg["id"], output_index=1, content_index=0,
         part={"type": "output_text", "text": "", "annotations": []})
    for _ in range(120):
        emit("response.output_text.delta", item_id=msg["id"], output_index=1, content_index=0, delta=marker + ".")
    if tools:
        tool = {"id": "fc_" + marker, "type": "function_call", "call_id": "call_" + marker,
                "name": "synthetic_tool", "arguments": ""}
        emit("response.output_item.added", output_index=2, item=tool)
        emit("response.function_call_arguments.delta", item_id=tool["id"], output_index=2, delta='{"synthetic":true}')
        emit("response.function_call_arguments.done", item_id=tool["id"], output_index=2, arguments='{"synthetic":true}')
        emit("response.output_item.done", output_index=2, item={**tool, "arguments": '{"synthetic":true}'})
    if success:
        text = (marker + ".") * 120
        emit("response.output_text.done", item_id=msg["id"], output_index=1, content_index=0, text=text)
        emit("response.content_part.done", item_id=msg["id"], output_index=1, content_index=0,
             part={"type": "output_text", "text": text, "annotations": []})
        emit("response.output_item.done", output_index=1, item={**msg, "status": "completed",
             "content": [{"type": "output_text", "text": text, "annotations": []}]})
        emit("response.completed", response={"id": "resp_" + marker, "model": "gpt-5", "status": "completed",
             "usage": {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
                       "input_tokens_details": {"cached_tokens": 80}}})
    else:
        error = error or {"code": "upstream_error", "message": "Upstream request failed"}
        if terminal_event == "error":
            body = {"type": "error", "sequence_number": 0, **error, "param": None}
        else:
            assert terminal_event == "response.failed"
            body = {"type": "response.failed", "sequence_number": 0, "response": {"id": "resp_" + marker,
                    "status": "failed", "error": error}}
        frames.append(f"event: {terminal_event}\ndata: {json.dumps(body)}\n\n".encode())
    return frames


class RecordingSidecar(InMemoryLRUSidecar):
    """Record writes through the public store seam, including staging regressions."""
    def __init__(self):
        super().__init__()
        self.writes = []
    def set_bytes(self, key, data, ttl_s=None):
        self.writes.append((key, bytes(data)))
        super().set_bytes(key, data, ttl_s)


class TrackedStream(httpx.AsyncByteStream):
    def __init__(self, frames, *, delay=0, pause=None):
        self.frames, self.delay, self.pause = frames, delay, pause
        self.closed = 0
    async def __aiter__(self):
        for frame in self.frames:
            if self.pause is not None:
                self.pause[0].set()
                await self.pause[1].wait()
            if self.delay:
                await asyncio.sleep(self.delay)
            yield frame
    async def aclose(self):
        self.closed += 1


async def live_wire(*, tap, error=None, terminal_event="response.failed"):
    payload = {"model": "gpt-5", "input": "synthetic", "stream": True}
    os_obj, released, _ = _make_open_stream(
        chunks=response_frames(error=error, terminal_event=terminal_event), up_proto="openai_responses",
        src_proto="openai_responses", payload=payload)
    if not tap:
        os_obj.effective_tx = replace(os_obj.effective_tx, tool_alias_map={"pb_unused": "unused"})
    inbound = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=payload,
        client_id="cli-sdk", request_id="req-sdk-synthetic")
    sc = InMemoryLRUSidecar()
    wire = b"".join([chunk async for chunk in iter_live_sse_stream(os_obj, inbound=inbound, selection=None,
        client_caps=resolve_client_capabilities("openai_responses"), sidecar=sc)])
    assert released["n"] == 1
    assert len(sc) == 0
    return wire


def installed_sdk_probe(cases):
    executable = os.environ.get("DSH_NODE_EXECUTABLE")
    assert executable, "Offline installed-SDK acceptance requires DSH_NODE_EXECUTABLE (Electron for ASAR)"
    assert os.environ.get("DSH_INSTALL_DIR") or os.environ.get("NH_SDK_NODE_MODULES")
    env = {**os.environ, "ELECTRON_RUN_AS_NODE": "1"}
    result = subprocess.run([executable, str(Path(__file__).with_name("installed_pi_ai_probe.cjs"))],
        input=json.dumps({"cases": cases}), text=True, encoding="utf-8", capture_output=True, env=env, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)
