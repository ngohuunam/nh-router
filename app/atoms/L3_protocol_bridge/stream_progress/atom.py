"""[ATOM] L3_protocol_bridge/stream_progress — Classify semantic SSE progress
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: translated SSE lines -> Outputs: semantic kinds
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import suppress
from math import inf
from typing import Any

from app.atoms.L2_domain.session_continuity import RequestBudget


def _payload(lines: Iterable[str]) -> tuple[str, Mapping[str, Any]]:
    event = ""
    data: list[str] = []
    for line in lines:
        clean = line.rstrip("\r\n")
        if clean.startswith("event:"):
            event = clean[6:].strip()
        elif clean.startswith("data:"):
            data.append(clean[5:].lstrip())
    raw = "\n".join(data)
    if raw == "[DONE]":
        return "[DONE]", {}
    with suppress(ValueError, RecursionError):
        obj = json.loads(raw)
        if isinstance(obj, Mapping):
            return event, obj
    return "", {}


def _frames(lines: Iterable[str]) -> list[list[str]]:
    frames: list[list[str]] = []
    current: list[str] = []
    for line in (part for chunk in lines for part in chunk.splitlines()):
        if not line or line.startswith("event:"):
            if current:
                frames.append(current)
                current = []
        if line:
            current.append(line)
    if current:
        frames.append(current)
    return frames


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def event_kinds(event: str, obj: Mapping[str, Any]) -> Iterable[str]:
    """Classify a decoded downstream event for the shield and deadline tracker."""
    kind = str(obj.get("type") or event)
    if kind in ("heartbeat", "keepalive", "ping") or event in ("heartbeat", "keepalive", "ping"):
        return
    if kind in ("response.completed", "response.incomplete", "message_stop", "[DONE]"):
        yield "completion"
    elif kind in ("response.reasoning_summary_text.delta", "response.reasoning_text.delta",
                  "response.reasoning_summary_text.done", "response.reasoning_text.done"):
        if _nonblank(obj.get("text" if kind.endswith('.done') else "delta")):
            yield "reasoning"
    elif kind in ("response.output_text.delta", "response.refusal.delta"):
        if _nonblank(obj.get("delta")):
            yield "text"
    elif kind == "content_block_delta":
        delta = obj.get("delta")
        if isinstance(delta, Mapping):
            if delta.get("type") == "thinking_delta" and _nonblank(delta.get("thinking")):
                yield "reasoning"
            if delta.get("type") == "text_delta" and _nonblank(delta.get("text")):
                yield "text"
            if delta.get("type") == "input_json_delta" and _nonblank(delta.get("partial_json")):
                yield "tool"
    elif kind in ("response.function_call_arguments.delta", "response.function_call_arguments.done"):
        if _nonblank(obj.get("delta")) or _nonblank(obj.get("arguments")):
            yield "tool"
    elif kind == "content_block_start":
        block = obj.get("content_block")
        if isinstance(block, Mapping):
            if block.get("type") in ("tool_use", "server_tool_use"):
                yield "tool"
            elif _nonblank(block.get("text")):
                yield "text"
            elif _nonblank(block.get("thinking")):
                yield "reasoning"
    elif kind in ("response.output_item.added", "response.output_item.done"):
        item = obj.get("item")
        if isinstance(item, Mapping) and item.get("type") in ("function_call", "computer_call", "custom_tool_call"):
            yield "tool"
    elif isinstance(choices := obj.get("choices"), list):
        for choice in choices:
            if not isinstance(choice, Mapping):
                continue
            if isinstance(delta := choice.get("delta"), Mapping):
                if delta.get("tool_calls") or delta.get("function_call"):
                    yield "tool"
                if _nonblank(delta.get("reasoning_content")) or _nonblank(delta.get("reasoning")):
                    yield "reasoning"
                if _nonblank(delta.get("content")) or _nonblank(delta.get("refusal")):
                    yield "text"
            if _nonblank(choice.get("finish_reason")):
                yield "completion"
    elif isinstance(candidates := obj.get("candidates"), list):
        for candidate in candidates:
            content = candidate.get("content") if isinstance(candidate, Mapping) else None
            parts = content.get("parts") if isinstance(content, Mapping) else None
            for part in parts if isinstance(parts, list) else ():
                if not isinstance(part, Mapping):
                    continue
                if part.get("functionCall"):
                    yield "tool"
                if _nonblank(part.get("text")):
                    yield "reasoning" if part.get("thought") is True else "text"
            if isinstance(candidate, Mapping) and _nonblank(candidate.get("finishReason")):
                yield "completion"


def semantic_kinds(lines: Iterable[str]) -> tuple[str, ...]:
    """Return semantic progress kinds present in an SSE frame without rewriting it."""
    kinds: list[str] = []
    for frame in _frames(lines):
        event, obj = _payload(frame)
        kinds.extend(event_kinds(event, obj))
    return tuple(kinds)


def observe_semantic(budget, lines):
    """A held frame can have semantic content without consuming the client's first-content deadline."""
    if isinstance(budget, RequestBudget) and budget.observed_semantic is None and semantic_kinds(lines):
        budget.observed_semantic = budget.clock() - budget.started


class LiveProgress:
    """Bound upstream reads after commit. Never hold a cancellation scope across yield."""

    def __init__(self, budget: RequestBudget | None):
        self.budget = budget
        self.committed = False
        self.expired = False
        self._buffer = ""

    def _expire(self) -> None:
        self.expired = True
        raise TimeoutError("Router request deadline exceeded")

    def _check(self) -> float:
        if self.budget is None:
            return inf
        left = self.budget.remaining() if self.committed else self.budget.attempt_remaining()
        if left <= 0:
            self._expire()
        return left

    async def chunks(self, source: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
        first = True
        while True:
            left = self._check()
            if not self.committed or left == inf:
                chunk = await anext(source, None)
            else:
                timer = asyncio.timeout(left)
                try:
                    async with timer:
                        chunk = await anext(source, None)
                except TimeoutError:
                    if timer.expired():
                        self._expire()
                    raise
            if first and chunk and self.budget is not None:
                self.budget.upstream_byte()
                first = False
            self._check()
            if chunk is None:
                return
            yield chunk

    def observe(self, chunk: bytes) -> None:
        if self.budget is not None:
            # Chunk boundaries may split one SSE frame; classify only whole frames plus a trailing complete frame.
            text = (self._buffer + chunk.decode('utf-8', errors='replace')).replace('\r\n', '\n')
            *frames, self._buffer = text.split('\n\n')
            kinds = semantic_kinds([frame for frame in frames if frame.strip()])
            if self._buffer.strip():
                kinds += semantic_kinds((self._buffer,))
            self._check()
            if isinstance(self.budget, RequestBudget) and self.budget.commit_at is None:
                self.budget.commit_at = self.budget.clock() - self.budget.started
            for kind in kinds:
                self.budget.semantic(kind)
        self.committed = True
