"""[ATOM] L3_protocol_bridge/cloudcode_proxy_upstream — Allowlisted CloudCode/AICode upstream forwarding and streaming passthrough
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: HTTP method, path, query, headers, body, RoutingSnapshot -> Outputs: CloudCodeUpstreamResult
"""
from __future__ import annotations

import json
import threading
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from app.atoms.L1_persistence.snapshot_records import RoutingSnapshot
from app.atoms.L3_protocol_bridge.bridge_client_pool import get_async_http_client
from app.atoms.L3_protocol_bridge.cloudcode_catalog_injector import (
    inject_byom_models_into_catalog,
    inject_orchestrator_roles_into_aicode_config,
    inject_orchestrator_roles_into_experiments,
)
from app.atoms.L3_protocol_bridge.gemini_replay_cache import sanitize_cloudcode_request_body

CLOUDCODE_DAILY_UPSTREAM = "https://daily-cloudcode-pa.googleapis.com"
CLOUDCODE_PROD_UPSTREAM = "https://cloudcode-pa.googleapis.com"
AICODE_DEFAULT_UPSTREAM = "https://aicode.googleapis.com"
_RETRYABLE_STATUSES = frozenset({401, 403, 404})
_DROP_REQ_HDRS = frozenset({"host", "connection", "content-length", "transfer-encoding"})
_DROP_RESP_HDRS = frozenset({"connection", "transfer-encoding"})
_DECODED_ENCODINGS = frozenset({"gzip", "deflate"})


@dataclass(frozen=True, slots=True)
class CloudCodeProxyResponse:
    status_code: int
    headers: dict[str, str]
    body: bytes | None = None
    stream_iter: AsyncIterator[bytes] | None = None
    used_upstream: str = ""


def is_cloudcode_generation_request(method: str, path: str, content_type: str) -> bool:
    if method.upper() != "POST":
        return False
    if not path.startswith(("/v1internal:", "/v1internal/", "/v1alpha:", "/v1alpha/", "/v1beta:", "/v1main:", "/v1main/")):
        return False
    ct = content_type.split(";", 1)[0].strip().lower()
    if ct != "application/json":
        return False
    return path.endswith((":generateContent", ":streamGenerateContent", ":countTokens"))


def _build_fwd_headers(src: Mapping[str, str], *, preserve_encoding: bool) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in src.items():
        lk = k.lower()
        if lk in _DROP_REQ_HDRS or (not preserve_encoding and lk == "accept-encoding"):
            continue
        out[k] = v
    return out


def _build_resp_headers(
    src: httpx.Headers, *, strip_encoding: bool, preserve_length: bool = False,
) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in src.items():
        lk = k.lower()
        if lk in _DROP_RESP_HDRS or (lk == "content-length" and not preserve_length):
            continue
        if strip_encoding and lk == "content-encoding":
            continue
        out[k] = v
    return out


def _has_httpx_decoder(headers: httpx.Headers) -> bool:
    encoding = headers.get("content-encoding", "").strip().lower()
    return not encoding or encoding in _DECODED_ENCODINGS


class CloudCodeUpstreamClient:
    """Forwards CloudCode/AICode requests strictly to Google allowlisted origins."""

    def __init__(self, *, cloudcode_override: str = "", aicode_override: str = "") -> None:
        self._lock = threading.RLock()
        self._preferred = CLOUDCODE_DAILY_UPSTREAM
        self._cc_override = cloudcode_override.strip().rstrip("/")
        self._ai_override = aicode_override.strip().rstrip("/")

    def cloudcode_upstreams(self) -> tuple[str, ...]:
        with self._lock:
            if self._cc_override:
                return (self._cc_override,)
            if self._preferred == CLOUDCODE_PROD_UPSTREAM:
                return (CLOUDCODE_PROD_UPSTREAM, CLOUDCODE_DAILY_UPSTREAM)
            return (CLOUDCODE_DAILY_UPSTREAM, CLOUDCODE_PROD_UPSTREAM)

    def aicode_upstreams(self) -> tuple[str, ...]:
        with self._lock:
            return (self._ai_override,) if self._ai_override else (AICODE_DEFAULT_UPSTREAM,)

    def set_preferred(self, base_url: str) -> None:
        with self._lock:
            if not self._cc_override and base_url in (CLOUDCODE_DAILY_UPSTREAM, CLOUDCODE_PROD_UPSTREAM):
                self._preferred = base_url

    async def _send_with_fallback(
        self, client: httpx.AsyncClient, method: str, request_uri: str, upstreams: tuple[str, ...],
        headers: Mapping[str, str], body: bytes, *, preserve_encoding: bool, stream: bool,
    ) -> tuple[httpx.Response, str]:
        fwd_hdrs = _build_fwd_headers(headers, preserve_encoding=preserve_encoding)
        if not preserve_encoding:
            fwd_hdrs["accept-encoding"] = "gzip, deflate"
        last_resp: httpx.Response | None = None
        last_url = ""
        last_exc: Exception | None = None
        for idx, base in enumerate(upstreams):
            url = f"{base}{request_uri}"
            req = client.build_request(method, url, headers=fwd_hdrs, content=body if body else None)
            try:
                resp = await client.send(req, stream=stream)
            except httpx.HTTPError as exc:
                last_exc = exc
                continue
            retry = idx < len(upstreams) - 1 and (resp.status_code in _RETRYABLE_STATUSES or resp.status_code >= 500)
            if retry:
                if last_resp is not None:
                    await last_resp.aclose()
                last_resp, last_url = resp, base
                continue
            if last_resp is not None:
                await last_resp.aclose()
            return resp, base
        if last_resp is not None:
            return last_resp, last_url
        assert last_exc is not None
        raise last_exc

    async def handle_cloudcode_request(
        self, *, method: str, path: str, request_uri: str, headers: Mapping[str, str],
        body: bytes, snapshot: RoutingSnapshot, is_aicode: bool = False,
        http_client: httpx.AsyncClient | None = None,
    ) -> CloudCodeProxyResponse:
        client = http_client or get_async_http_client()
        upstreams = self.aicode_upstreams() if is_aicode else self.cloudcode_upstreams()
        mutator: Callable[[dict[str, Any], RoutingSnapshot], None] | None = None
        if not is_aicode and method.upper() == "POST":
            if path == "/v1internal:fetchAvailableModels":
                mutator = inject_byom_models_into_catalog
            elif path == "/v1internal:listExperiments":
                mutator = inject_orchestrator_roles_into_experiments
        elif is_aicode and method.upper() == "GET" and path.endswith(":fetchConfig"):
            mutator = inject_orchestrator_roles_into_aicode_config
        if mutator is not None:
            return await self._proxy_mutate(client, method, request_uri, upstreams, headers, body, snapshot, mutator, not is_aicode)
        eff_body, eff_hdrs = body, dict(headers)
        if is_cloudcode_generation_request(method, path, eff_hdrs.get("content-type", "")):
            eff_body, stripped_enc, _ = sanitize_cloudcode_request_body(body, eff_hdrs.get("content-encoding", ""))
            if stripped_enc:
                eff_hdrs = {k: v for k, v in eff_hdrs.items() if k.lower() != "content-encoding"}
        resp, used = await self._send_with_fallback(
            client, method, request_uri, upstreams, eff_hdrs, eff_body, preserve_encoding=True, stream=True,
        )
        if not is_aicode and resp.status_code < 400:
            self.set_preferred(used)

        raw_passthrough = not _has_httpx_decoder(resp.headers)

        async def _iter() -> AsyncIterator[bytes]:
            try:
                iterator = resp.aiter_raw() if raw_passthrough else resp.aiter_bytes()
                async for chunk in iterator:
                    if chunk:
                        yield chunk
            finally:
                await resp.aclose()

        return CloudCodeProxyResponse(
            status_code=resp.status_code,
            headers=_build_resp_headers(
                resp.headers, strip_encoding=not raw_passthrough, preserve_length=raw_passthrough,
            ),
            stream_iter=_iter(), used_upstream=used,
        )

    async def _proxy_mutate(
        self, client: httpx.AsyncClient, method: str, request_uri: str, upstreams: tuple[str, ...],
        headers: Mapping[str, str], body: bytes, snapshot: RoutingSnapshot,
        mutator: Callable[[dict[str, Any], RoutingSnapshot], None], track_preferred: bool,
    ) -> CloudCodeProxyResponse:
        resp, used = await self._send_with_fallback(
            client, method, request_uri, upstreams, headers, body, preserve_encoding=False, stream=True,
        )
        try:
            raw_passthrough = not _has_httpx_decoder(resp.headers)
            iterator = resp.aiter_raw() if raw_passthrough else resp.aiter_bytes()
            raw = b"".join([chunk async for chunk in iterator])
            if raw_passthrough:
                hdrs = _build_resp_headers(resp.headers, strip_encoding=False, preserve_length=True)
                return CloudCodeProxyResponse(resp.status_code, hdrs, raw, used_upstream=used)
            if resp.status_code != 200:
                hdrs = _build_resp_headers(resp.headers, strip_encoding=True)
                return CloudCodeProxyResponse(resp.status_code, hdrs, raw, used_upstream=used)
            if track_preferred:
                self.set_preferred(used)
            try:
                doc = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                hdrs = _build_resp_headers(resp.headers, strip_encoding=True)
                return CloudCodeProxyResponse(200, hdrs, raw, used_upstream=used)
            if isinstance(doc, dict):
                mutator(doc, snapshot)
                out = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            else:
                out = raw
            out_hdrs = _build_resp_headers(resp.headers, strip_encoding=True)
            out_hdrs["content-type"] = "application/json"
            return CloudCodeProxyResponse(200, out_hdrs, out, used_upstream=used)
        finally:
            await resp.aclose()


_DEFAULT_CLOUDCODE_CLIENT = CloudCodeUpstreamClient()


def get_cloudcode_upstream_client() -> CloudCodeUpstreamClient:
    return _DEFAULT_CLOUDCODE_CLIENT
