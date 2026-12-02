"""[ATOM] L4b_http/http_proxy_path_adapter — Adaptive inbound proxy path canonicalization and ASGI middleware
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: ASGI HTTP scope / path str -> Outputs: canonical proxy path, adapted ASGI scope
"""
from __future__ import annotations

import logging
import re
from urllib.parse import quote

from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOGGER = logging.getLogger(__name__)
_DUP_SLASH_RE = re.compile(r"/{2,}")
_V1_ENDPOINTS = frozenset({"responses", "chat/completions", "messages", "models", "images/generations", "videos/generations"})
_VENDOR_SINGLE = frozenset({"openai", "anthropic", "codex"})


def _match_gemini_tail(rest: list[str]) -> str | None:
    if len(rest) < 2 or rest[0].lower() != "models":
        return None
    tail = "/".join(rest[1:])
    for action in (":generateContent", ":streamGenerateContent", ":countTokens"):
        if tail.endswith(action) and (model := tail[: -len(action)]) and not model.startswith("/") and not model.endswith("/"):
            return f"/v1beta/models/{model}{action}"
    return None


def normalize_proxy_path(path: str) -> tuple[str, str | None]:
    if not path or not path.startswith("/"):
        return path, None
    collapsed = _DUP_SLASH_RE.sub("/", path)
    had_dup, had_trail = collapsed != path, len(collapsed) > 1 and collapsed.endswith("/")
    clean = collapsed.rstrip("/") if had_trail else collapsed
    low = clean.lower()
    if low in ("/", "/health", "/api") or low.startswith(("/api/", "/assets/", "/favicon")):
        return path, None
    segs = [s for s in clean.split("/") if s]
    if not segs or any(s in (".", "..") for s in segs):
        return path, None
    versions, vendors, idx = [], [], 0
    while idx < len(segs):
        tok = segs[idx].lower()
        if tok in ("v1", "v1beta"):
            versions.append(segs[idx])
            idx += 1
        elif tok in _VENDOR_SINGLE:
            vendors.append(tok)
            idx += 1
        elif idx + 1 < len(segs) and tok == "backend-api" and segs[idx + 1].lower() == "codex":
            vendors.append("backend-api/codex")
            idx += 2
        else:
            break
    rest = segs[idx:]
    rest_lower = "/".join(rest).lower()
    if rest_lower == "models" and versions and all(v.lower() == "v1beta" for v in versions) and not vendors:
        canonical, target = "/v1beta/models", "v1beta"
    elif rest_lower in _V1_ENDPOINTS:
        canonical, target = f"/v1/{rest_lower}", "v1"
    elif (gemini_path := _match_gemini_tail(rest)) is not None:
        canonical, target = gemini_path, "v1beta"
    else:
        return path, None
    if canonical == path:
        return path, None
    if vendors:
        return canonical, "vendor_compat_prefix"
    if len(versions) > 1:
        return canonical, "duplicate_version_prefix"
    if not versions or versions[0].lower() != target:
        return canonical, f"missing_{target}_prefix"
    if had_trail and not had_dup and clean == canonical:
        return canonical, "trailing_slash"
    return canonical, "normalized_slashes_or_case"


def _adapt_raw_path(raw_path: bytes, canonical: str) -> bytes:
    try:
        norm_raw, reason = normalize_proxy_path(raw_path.decode("ascii"))
        if reason is not None:
            return norm_raw.encode("ascii")
    except UnicodeDecodeError:
        pass
    return quote(canonical, safe="/:@!$&'()*+,;=-._~").encode("ascii")


class AdaptiveProxyPathMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        orig_path = str(scope.get("path") or "")
        canonical, reason = normalize_proxy_path(orig_path)
        if reason is None or canonical == orig_path:
            await self.app(scope, receive, send)
            return
        new_scope: Scope = {**scope, "path": canonical}
        if isinstance((raw_path := scope.get("raw_path")), bytes) and raw_path:
            new_scope["raw_path"] = _adapt_raw_path(raw_path, canonical)
        LOGGER.info("Adaptive proxy path rewrite: %s %s -> %s (%s)", scope.get("method", ""), orig_path, canonical, reason)
        hdr_val = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in f"{orig_path} -> {canonical}")[:512].encode("ascii")

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                if not any(k.lower() == b"x-nh-adapted-path" for k, _ in headers):
                    headers.append((b"x-nh-adapted-path", hdr_val))
                    message = {**message, "headers": headers}
            await send(message)

        await self.app(new_scope, receive, _send)
