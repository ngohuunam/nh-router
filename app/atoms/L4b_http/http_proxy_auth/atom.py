"""[ATOM] L4b_http/http_proxy_auth — Data-plane proxy token authentication, headers, and closing SSE response
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, RoutingSnapshot -> Outputs: SnapshotClient, JSONResponse, ClosingStreamingResponse
"""
from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from typing import Any

import anyio
from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.types import Send

from app.atoms.L0_foundation.crypto_aead import hash_token, redact_secrets
from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotClient

_AUTH_HDRS = frozenset({"authorization", "x-api-key", "x-goog-api-key"})
_AUTH_HDRS_BYTES = frozenset(h.encode("ascii") for h in _AUTH_HDRS)
_HOP_HDRS = frozenset({
    "content-type", "content-length", "transfer-encoding", "connection", "content-encoding", "keep-alive",
    "proxy-authenticate", "proxy-authorization", "te", "trailers", "upgrade", "set-cookie", "set-cookie2",
    "www-authenticate", "clear-site-data", "alt-svc", "location", "authorization", "x-api-key", "x-goog-api-key", "x-auth-token",
})


class ProxyAuthError(PermissionError):
    def __init__(self, message: str, *, status_code: int = 401, code: str = "invalid_api_key") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


def err_json_response(status_code: int, message: str, code: str, *, headers: Mapping[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"message": redact_secrets(message), "code": code}},
        status_code=status_code, headers=dict(headers or {}),
    )


def extract_proxy_token(request: Request) -> str:
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer ") and (tok := auth[7:].strip()):
        return tok
    for hk in ("x-api-key", "x-goog-api-key"):
        if (tok := request.headers.get(hk, "").strip()):
            return tok
    return request.query_params.get("key", "").strip()


def authenticate_proxy_client(request: Request, snap: RoutingSnapshot, *, require_enabled: bool = True) -> SnapshotClient:
    if not (tok := extract_proxy_token(request)):
        raise ProxyAuthError("Missing client API key", status_code=401, code="missing_api_key")
    if (cli := snap.get_client_by_token_hash(hash_token(tok))) is None:
        raise ProxyAuthError("Invalid client API key", status_code=401, code="invalid_api_key")
    principal = "internal_assistant" if cli.is_internal else "proxy_client"
    ctx = InvocationContext(principal, f"client:{cli.id}", csrf_verified=True)
    require_permission(ctx, Permission.PROXY_INVOKE_INTERNAL if cli.is_internal else Permission.PROXY_INVOKE)
    if require_enabled and not cli.enabled:
        raise ProxyAuthError("Client is disabled", status_code=403, code="client_disabled")
    return cli


def reject_json_const(c: str) -> Any:
    raise ValueError(f"Non-standard JSON constant: {c}")


def _ok_resp_hdr(k: str, v: str) -> bool:
    lk = k.lower()
    if lk in _HOP_HDRS or lk == "x-request-id" or lk.startswith("access-control-"):
        return False
    return not (any(ord(c) < 32 or ord(c) >= 127 for c in k) or any(ord(c) < 32 or ord(c) >= 127 for c in v))


def build_proxy_resp_headers(raw_hdrs: Mapping[str, str] | None, req_id: str, *, sse: bool = False) -> dict[str, str]:
    out = {str(k): str(v) for k, v in (raw_hdrs or {}).items() if _ok_resp_hdr(str(k), str(v))}
    out["x-request-id"] = req_id
    if sse:
        out.setdefault("cache-control", "no-cache")
        out.setdefault("x-accel-buffering", "no")
    return out


class ClosingStreamingResponse(StreamingResponse):
    def __init__(self, content: Any, *args: Any, **kwargs: Any) -> None:
        self._raw_content = content
        super().__init__(content, *args, **kwargs)

    async def stream_response(self, send: Send) -> None:
        try:
            await send({"type": "http.response.start", "status": self.status_code, "headers": self.raw_headers})
            async for chunk in self.body_iterator:
                if not isinstance(chunk, bytes | memoryview):
                    chunk = chunk.encode(self.charset)
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})
        finally:
            with anyio.CancelScope(shield=True):
                if callable(aclose := getattr(self.body_iterator, "aclose", None)):
                    await aclose()
                elif callable(close := getattr(self.body_iterator, "close", None)):
                    close()
                if self._raw_content is not self.body_iterator and callable(rc := getattr(self._raw_content, "close", None)):
                    rc()


async def iter_proxy_sse(stream_iter: AsyncIterator[bytes] | None, chunks: tuple[bytes, ...]) -> AsyncIterator[bytes]:
    if stream_iter is not None:
        try:
            async for chunk in stream_iter:
                yield chunk
        finally:
            if callable(fn := getattr(stream_iter, "aclose", None)):
                with anyio.CancelScope(shield=True):
                    await fn()
        return
    for chunk in chunks:
        yield chunk
