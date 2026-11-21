"""[ATOM] B94/B73 SSE Stream Heartbeat Keep-Alive và format SSE error event chuẩn giao thức.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: httpx.Response stream, heartbeat_sec -> Outputs: async SSE lines
"""

from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

import httpx


async def iter_sse_lines_with_heartbeat(
    resp: httpx.Response,
    heartbeat_sec: float = 10.0,
) -> AsyncIterator[str]:
    """Đọc từng dòng SSE từ upstream; phát `: keep-alive` nếu upstream im lặng quá heartbeat_sec."""
    line_iter = resp.aiter_lines()
    while True:
        try:
            line = await asyncio.wait_for(line_iter.__anext__(), timeout=heartbeat_sec)
            yield line
        except asyncio.TimeoutError:
            yield ": keep-alive"
        except StopAsyncIteration:
            break


def format_sse_error_event(message: str, client_protocol: str = "openai", status_code: int = 502) -> str:
    """Tạo SSE error event tương thích với client OpenAI hoặc Anthropic."""
    if client_protocol == "anthropic":
        payload = {"type": "error", "error": {"type": "api_error", "message": message}}
        return f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    payload = {"error": {"message": message, "type": "router_error", "code": status_code}}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\ndata: [DONE]\n\n"
