"""[ATOM] L3_protocol_bridge/upstream_model_probe — Gọi thật một model bằng lượt tối thiểu để xác nhận hoạt động
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: Mapping provider/leg/cred + secret -> Outputs: dict kết quả
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Mapping
from contextlib import asynccontextmanager
from functools import partial
from typing import Any
from weakref import WeakKeyDictionary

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
from app.atoms.L3_protocol_bridge.model_check_wire import (
    MODEL_CHECK_INSTRUCTIONS,
    MODEL_CHECK_PROMPT,
    build_model_check_payload,
    extract_model_reply,
    extract_model_sse_text,
    requires_stream,
)
_LOOP_LIMITS: WeakKeyDictionary[Any, tuple[asyncio.Semaphore, dict[str, asyncio.Lock]]] = WeakKeyDictionary()


@asynccontextmanager
async def _probe_slot(provider_id: str):
    loop = asyncio.get_running_loop()
    limits = _LOOP_LIMITS.get(loop)
    if limits is None:
        limits = (asyncio.Semaphore(2), {})
        _LOOP_LIMITS[loop] = limits
    global_limit, providers = limits
    provider_limit = providers.setdefault(provider_id, asyncio.Lock())
    async with global_limit, provider_limit:
        yield


def _fail(proto: str, model: str, ms: float, error: str) -> dict[str, Any]:
    return {"ok": False, "protocol": proto, "model": model, "latency_ms": ms, "reply": "", "error": error}


async def check_model_http(
    prov: Mapping[str, Any],
    leg: Mapping[str, Any],
    cred: Mapping[str, Any],
    secret: str,
    timeout_s: float = 30.0,
    *,
    batch_safe: bool = False,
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
            cap = payload.get("max_output_tokens", payload.get("max_completion_tokens"))
            if batch_safe and (isinstance(cap, bool) or not isinstance(cap, int) or not 1 <= cap <= 64):
                return _fail(proto, model, round((time.perf_counter() - t0) * 1000.0, 2),
                             "unsupported_probe: Codex wire has no verified finite output cap")
        with anyio.fail_after(eff_t):
            pinned = await anyio.to_thread.run_sync(
                partial(prepare_pinned_target, url, resolve_dns=True), abandon_on_cancel=True
            )
        client = get_async_http_client()
        s_url, s_hdrs, ext = build_pinned_request_args(pinned, hdrs, http_client=client)
        with anyio.fail_after(eff_t):
            async with _probe_slot(str(prov.get("id") or "")):
                async with client.stream(
                    "POST", s_url, headers=s_hdrs, json=payload, timeout=eff_t, extensions=ext,
                    follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
                ) as resp:
                    raw_b = await read_bounded_bytes(resp, max_bytes=MAX_PROBE_BYTES + 1)
                    status = resp.status_code
        raw = raw_b.decode("utf-8", errors="replace")
        if status == 400 and proto in ("openai", "openai_responses") and requires_stream(raw):
            if batch_safe:
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                return _fail(proto, model, ms, "unsupported_probe: upstream requires stream=true")
            payload["stream"] = True
            with anyio.fail_after(max(0.001, eff_t - (time.perf_counter() - t0))):
                async with _probe_slot(str(prov.get("id") or "")):
                    async with client.stream(
                        "POST", s_url, headers=s_hdrs, json=payload, timeout=eff_t, extensions=ext,
                        follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
                    ) as resp:
                        raw_b = await read_bounded_bytes(resp, max_bytes=MAX_PROBE_BYTES + 1)
                        status = resp.status_code
            raw = raw_b.decode("utf-8", errors="replace")
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if len(raw_b) > MAX_PROBE_BYTES:
            raise ValueError(f"Phản hồi vượt giới hạn {MAX_PROBE_BYTES} byte")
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
        safe_reply = redact_secrets(reply.strip(), known_secrets=secrets)
        return {"ok": True, "protocol": proto, "model": model, "latency_ms": ms, "reply": safe_reply[:200]}
    except TimeoutError:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _fail(proto, model, ms, "upstream request timed out")
    except (httpx.HTTPError, SsrfBlockedError, OutboundClientError, ValueError, KeyError) as exc:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return _fail(proto, model, ms, redact_secrets(str(exc), known_secrets=secrets))
