"""Unit tests for L4b_http/http_proxy_auth."""

import asyncio

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.crypto_aead import hash_token
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotClient
from app.atoms.L4b_http.http_proxy_auth import (
    ClosingStreamingResponse,
    ProxyAuthError,
    authenticate_proxy_client,
    build_proxy_resp_headers,
    err_json_response,
    iter_proxy_sse,
    reject_json_const,
)


def test_proxy_auth_headers_sse_and_json_const() -> None:
    hdrs = build_proxy_resp_headers({"Content-Length": "99", "X-Custom": "yes"}, "req-9", sse=True)
    assert "Content-Length" not in hdrs
    assert hdrs["x-request-id"] == "req-9"
    assert hdrs["cache-control"] == "no-cache"

    resp = err_json_response(401, "bad sk-1234567890abcdef1234567890", "invalid_api_key")
    assert resp.status_code == 401
    assert b"sk-1234567890abcdef1234567890" not in resp.body

    with pytest.raises(ValueError):
        reject_json_const("NaN")

    async def _collect() -> list[bytes]:
        return [c async for c in iter_proxy_sse(None, (b"a", b"b"))]

    assert asyncio.run(_collect()) == [b"a", b"b"]


def test_authenticate_proxy_client_tokens() -> None:
    cli = SnapshotClient(
        id="cli-1",
        name="Bot",
        token_ciphertext="",
        token_masked="sk-•••123",
        token_hash=hash_token("tok-123"),
        enabled=True,
        is_internal=False,
        assignments={},
    )
    snap = RoutingSnapshot(
        version=1,
        catalog_rev=1,
        built_at=1000.0,
        providers_by_id={},
        legs_by_id={},
        credentials_by_id={},
        templates=(),
        templates_by_id={},
        template_legs={},
        clients_by_id={"cli-1": cli},
        token_hash_map={cli.token_hash: cli.id},
        assignments={},
    )
    app = FastAPI()

    @app.get("/check")
    def _chk(request: Request) -> dict[str, str]:
        try:
            c = authenticate_proxy_client(request, snap)
            return {"id": c.id}
        except ProxyAuthError as exc:
            return {"err": exc.code, "status": str(exc.status_code)}

    client = TestClient(app)
    assert client.get("/check").json()["err"] == "missing_api_key"
    assert client.get("/check", headers={"Authorization": "Bearer wrong"}).json()["err"] == "invalid_api_key"
    assert client.get("/check", headers={"x-api-key": "tok-123"}).json()["id"] == "cli-1"


def test_m7_r2_build_proxy_resp_headers_strips_cookies_cors_auth_and_crlf() -> None:
    hdrs = build_proxy_resp_headers(
        {
            "Set-Cookie": "sid=bad",
            "Set-Cookie2": "sid=bad2",
            "WWW-Authenticate": "Bearer",
            "Clear-Site-Data": '"cookies"',
            "Alt-Svc": 'h3=":443"',
            "Location": "https://evil.example",
            "Access-Control-Allow-Origin": "*",
            "X-Api-Key": "secret",
            "X-Bad-Ctl": "bad\x00val",
            "X-Good": "ok",
        },
        "req-strip",
    )
    for forbidden in (
        "set-cookie",
        "set-cookie2",
        "www-authenticate",
        "clear-site-data",
        "alt-svc",
        "location",
        "access-control-allow-origin",
        "x-api-key",
        "x-bad-ctl",
    ):
        assert forbidden not in {k.lower() for k in hdrs}
    assert hdrs["X-Good"] == "ok"
    assert hdrs["x-request-id"] == "req-strip"


def test_closing_streaming_response_closes_async_iter_on_mid_send_cancel() -> None:
    import gc

    closed_async = False
    sent: list[dict[str, object]] = []

    async def _gen():
        nonlocal closed_async
        try:
            yield b"data: one\n\n"
            yield b"data: two\n\n"
        finally:
            await asyncio.sleep(0)
            closed_async = True

    async def _run_cancel() -> None:
        resp = ClosingStreamingResponse(_gen(), status_code=200, media_type="text/event-stream")

        async def _send(msg: dict[str, object]) -> None:
            sent.append(msg)
            if msg.get("type") == "http.response.body":
                raise asyncio.CancelledError

        gc_was_enabled = gc.isenabled()
        gc.disable()
        try:
            with pytest.raises(asyncio.CancelledError):
                await resp.stream_response(_send)
            assert closed_async is True, "body_iterator.aclose() must run immediately, not wait for GC"
        finally:
            if gc_was_enabled:
                gc.enable()

    asyncio.run(_run_cancel())
    assert sent[0]["type"] == "http.response.start" and sent[0]["status"] == 200
    assert sent[1] == {"type": "http.response.body", "body": b"data: one\n\n", "more_body": True}

    normal_msgs: list[dict[str, object]] = []

    async def _ok_gen():
        yield "hello"
        yield b"world"

    async def _run_normal() -> None:
        resp = ClosingStreamingResponse(_ok_gen(), status_code=201, headers={"X-Test": "1"})

        async def _send(msg: dict[str, object]) -> None:
            normal_msgs.append(msg)

        await resp.stream_response(_send)

    asyncio.run(_run_normal())
    assert normal_msgs[0]["type"] == "http.response.start" and normal_msgs[0]["status"] == 201
    assert normal_msgs[1:] == [
        {"type": "http.response.body", "body": b"hello", "more_body": True},
        {"type": "http.response.body", "body": b"world", "more_body": True},
        {"type": "http.response.body", "body": b"", "more_body": False},
    ]


def test_closing_streaming_response_closes_sync_iter_on_mid_send_cancel() -> None:
    import gc

    sync_gen_closed = False

    def _sync_gen():
        nonlocal sync_gen_closed
        try:
            yield "row1\n"
            yield "row2\n"
        finally:
            sync_gen_closed = True

    class _SyncCloseAsyncIter:
        def __init__(self) -> None:
            self.closed = False
            self._done = False

        def __aiter__(self):
            return self

        async def __anext__(self) -> bytes:
            if self._done:
                raise StopAsyncIteration
            self._done = True
            return b"chunk"

        def close(self) -> None:
            self.closed = True

    async def _run() -> None:
        gen = _sync_gen()
        resp = ClosingStreamingResponse(gen, status_code=200, media_type="text/plain")

        async def _cancel_on_body(msg: dict[str, object]) -> None:
            if msg.get("type") == "http.response.body":
                raise asyncio.CancelledError

        gc_was_enabled = gc.isenabled()
        gc.disable()
        try:
            with pytest.raises(asyncio.CancelledError):
                await resp.stream_response(_cancel_on_body)
            assert sync_gen_closed is True, "sync generator must be closed immediately on cancel"
        finally:
            if gc_was_enabled:
                gc.enable()

        custom_iter = _SyncCloseAsyncIter()
        resp2 = ClosingStreamingResponse(custom_iter, status_code=200)
        with pytest.raises(asyncio.CancelledError):
            await resp2.stream_response(_cancel_on_body)
        assert custom_iter.closed is True

    asyncio.run(_run())

