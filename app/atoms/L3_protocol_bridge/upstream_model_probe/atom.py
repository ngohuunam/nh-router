"""[ATOM] L3_protocol_bridge/upstream_model_probe — Gọi thật một model bằng lượt tối thiểu để xác nhận hoạt động
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: Mapping provider/leg/cred + secret -> Outputs: dict kết quả
"""
from __future__ import annotations

import json
import time
from collections.abc import Mapping
from functools import partial
from typing import Any

import anyio
import httpx

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.ssrf_net_guard import SAFE_HTTP_FOLLOW_REDIRECTS, SsrfBlockedError
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import normalize_provider_protocol
from app.atoms.L3_protocol_bridge.bridge_client_pool import get_async_http_client
from app.atoms.L3_protocol_bridge.codex_token_refresh import adapt_codex_responses_wire, is_codex_upstream
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import (
    MAX_PROBE_BYTES,
    build_pinned_request_args,
    build_probe_request,
    prepare_pinned_target,
    validate_probe_timeout,
)
from app.atoms.L3_protocol_bridge.outbound_wire_headers import OutboundClientError, build_upstream_url
from app.atoms.L3_protocol_bridge.upstream_http_probe import read_bounded_bytes

MODEL_CHECK_PROMPT = "Reply with the single word: OK"


def build_model_check_payload(proto: str, model: str, prompt: str = MODEL_CHECK_PROMPT) -> dict[str, Any]:
    if proto == "openai":
        return {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}
    if proto == "openai_responses":
        return {"model": model, "input": prompt, "stream": False}
    if proto == "anthropic":
        return {"model": model, "max_tokens": 16, "messages": [{"role": "user", "content": prompt}]}
    if proto == "gemini_v1beta":
        return {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
    raise ValueError(f"Protocol {proto!r} không hỗ trợ kiểm tra model")


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, Mapping) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def _responses_text(body: Mapping[str, Any]) -> str:
    direct = body.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    output = body.get("output")
    parts: list[str] = []
    if isinstance(output, list):
        for item in output:
            if isinstance(item, Mapping):
                parts.append(_text_from_content(item.get("content")))
    return "".join(parts)


def extract_model_reply(body: Any, proto: str) -> str:
    if not isinstance(body, Mapping):
        return ""
    if proto == "openai":
        choices = body.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], Mapping):
            first = choices[0]
            msg = first.get("message")
            text = _text_from_content(msg.get("content")) if isinstance(msg, Mapping) else ""
            if not text and isinstance(first.get("text"), str):
                text = first["text"]
            return text
        return ""
    if proto == "openai_responses":
        return _responses_text(body)
    if proto == "anthropic":
        content = body.get("content")
        if isinstance(content, list):
            return "".join(
                item.get("text", "")
                for item in content
                if isinstance(item, Mapping) and isinstance(item.get("text"), str)
            )
        return ""
    if proto == "gemini_v1beta":
        cands = body.get("candidates")
        if isinstance(cands, list) and cands and isinstance(cands[0], Mapping):
            content = cands[0].get("content")
            if isinstance(content, Mapping):
                return _text_from_content(content.get("parts"))
        return ""
    return ""


def extract_model_sse_text(raw: str) -> str:
    parts: list[str] = []
    completed = ""
    for line in raw.splitlines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        if not isinstance(obj, Mapping):
            continue
        if obj.get("type") == "response.output_text.delta" and isinstance(obj.get("delta"), str):
            parts.append(obj["delta"])
        resp = obj.get("response")
        if isinstance(resp, Mapping):
            completed = _responses_text(resp) or completed
    return "".join(parts) or completed


def _fail(proto: str, model: str, ms: float, error: str) -> dict[str, Any]:
    return {"ok": False, "protocol": proto, "model": model, "latency_ms": ms, "reply": "", "error": error}


async def check_model_http(
    prov: Mapping[str, Any],
    leg: Mapping[str, Any],
    cred: Mapping[str, Any],
    secret: str,
    timeout_s: float = 30.0,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    proto = ""
    model = str(leg.get("model_id") or "")
    secrets = (secret,) if secret else ()
    try:
        if not model.strip():
            raise ValueError("Leg chưa khai báo model_id")
        eff_t = validate_probe_timeout(timeout_s)
        base_url = str(prov.get("base_url") or "")
        cred_type = str(cred.get("cred_type") or "api_key")
        codex = is_codex_upstream(base_url, cred_type, cred.get("oauth_meta"))
        proto = normalize_provider_protocol(str(prov.get("protocol") or ""), prov.get("protocol_capabilities"))
        _, hdrs = build_probe_request(prov, secret, cred_type, require_secret=bool(secret))
        if codex:
            proto = "openai_responses"
        url = build_upstream_url(base_url, proto, model)
        payload = build_model_check_payload(proto, model)
        if codex:
            oauth_meta = cred.get("oauth_meta") if isinstance(cred.get("oauth_meta"), Mapping) else {}
            payload, extra_hdrs = adapt_codex_responses_wire(
                payload,
                session_id="nh-model-check",
                account_id=str(oauth_meta.get("account_id") or ""),
                access_token=secret,
            )
            hdrs.update(extra_hdrs)
        pinned = await anyio.to_thread.run_sync(
            partial(prepare_pinned_target, url, resolve_dns=True), abandon_on_cancel=True
        )
        client = get_async_http_client()
        s_url, s_hdrs, ext = build_pinned_request_args(pinned, hdrs, http_client=client)
        async with client.stream(
            "POST", s_url, headers=s_hdrs, json=payload, timeout=eff_t, extensions=ext,
            follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
        ) as resp:
            raw_b = await read_bounded_bytes(resp, max_bytes=MAX_PROBE_BYTES + 1)
            status = resp.status_code
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if len(raw_b) > MAX_PROBE_BYTES:
            raise ValueError(f"Phản hồi vượt giới hạn {MAX_PROBE_BYTES} byte")
        raw = raw_b.decode("utf-8", errors="replace")
        if status >= 300:
            scrubbed = redact_secrets(raw, known_secrets=secrets)
            return _fail(proto, model, ms, f"HTTP {status}: {scrubbed[:300]}")
        if codex or raw.lstrip().startswith("data:"):
            reply = extract_model_sse_text(raw)
        else:
            try:
                body = json.loads(raw) if raw else {}
            except ValueError:
                raise ValueError("Upstream trả về không phải JSON hợp lệ") from None
            reply = extract_model_reply(body, proto)
        if not reply.strip():
            return _fail(proto, model, ms, "Upstream trả về không có nội dung văn bản cho model này")
        return {"ok": True, "protocol": proto, "model": model, "latency_ms": ms, "reply": reply.strip()[:200]}
    except (httpx.HTTPError, SsrfBlockedError, OutboundClientError, ValueError, KeyError) as exc:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _fail(proto, model, ms, redact_secrets(str(exc), known_secrets=secrets))
