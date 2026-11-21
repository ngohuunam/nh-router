"""[ATOM] Thực thi non-stream & stream helper cho upstream giao thức OpenAI /v1/responses.
CLI: N/A | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: httpx.Response / SSE line, translator -> Outputs: OpenAI JSON or SSE line
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.adapters.norm_atoms.norm_responses_request_resp import responses_to_openai_response
from app.adapters.norm_atoms.norm_responses_stream import ResponsesToOpenAIStreamTranslator
from app.adapters.norm_atoms.norm_stream_oai_to_anth import OpenAIToAnthropicStreamTranslator


async def collect_responses_as_openai_dict(resp: httpx.Response, model_id: str) -> dict[str, Any]:
    """Đọc response từ /v1/responses (JSON hoặc SSE fallback) thành OpenAI chat.completion dict."""
    ctype = str(resp.headers.get("content-type") or "").lower()
    if "text/event-stream" not in ctype:
        return responses_to_openai_response(resp.json(), model_id)

    text_acc: list[str] = []
    usage_obj: dict[str, Any] = {}
    async for line in resp.aiter_lines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if raw == "[DONE]":
            break
        try:
            ev = json.loads(raw)
        except Exception:
            continue
        if ev.get("type") == "response.output_text.delta":
            text_acc.append(str(ev.get("delta") or ""))
        elif ev.get("type") == "response.completed":
            usage_obj = (ev.get("response") or {}).get("usage") or {}
    return responses_to_openai_response({"output_text": "".join(text_acc), "usage": usage_obj}, model_id)


def translate_responses_sse_line(
    line: str,
    resp_translator: ResponsesToOpenAIStreamTranslator,
    client_protocol: str,
    oai_to_anth: OpenAIToAnthropicStreamTranslator | None = None,
) -> str | None:
    """Dịch 1 dòng SSE của /v1/responses sang client_protocol (openai hoặc anthropic)."""
    oai_sse = resp_translator.process_sse_line(line)
    if not oai_sse:
        return None
    if client_protocol != "anthropic" or oai_to_anth is None:
        return oai_sse
    chunks: list[str] = []
    for sub in oai_sse.splitlines():
        if sub.strip():
            anth_chunk = oai_to_anth.process_sse_line(sub)
            if anth_chunk:
                chunks.append(anth_chunk)
    return "".join(chunks) or None
