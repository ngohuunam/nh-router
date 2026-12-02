"""Unit tests for L3_protocol_bridge/cloudcode_proxy_upstream."""
from __future__ import annotations

import asyncio
import base64
import gzip
import json
import zlib
from types import MappingProxyType

import httpx
import pytest

from app.atoms.L1_persistence.snapshot_records import (
    RoutingSnapshot,
    SnapshotAntigravitySettings,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
)
from app.atoms.L3_protocol_bridge.cloudcode_proxy_upstream import (
    AICODE_DEFAULT_UPSTREAM,
    CLOUDCODE_DAILY_UPSTREAM,
    CLOUDCODE_PROD_UPSTREAM,
    CloudCodeUpstreamClient,
)
from app.atoms.L3_protocol_bridge.gemini_replay_cache import PLACEHOLDER_THOUGHT_SIGNATURE


def _snap() -> RoutingSnapshot:
    prov = SnapshotProvider("p1", "OpenAI", "O", "https://api.openai.com/v1", "openai", "api_key", "topup", "active", "", 300, None, "tokens", 0.0, 1, 0.0, MappingProxyType({}), MappingProxyType({}))
    cred = SnapshotCredential("c1", "L1", "api_key", "K", "enc", "sk-1", "fp", 1, "", "", 0.0, "active", 0.0, 0)
    leg = SnapshotLeg(
        "L1", "p1", "Q", "qwen4", True, 1, 1, MappingProxyType({}), MappingProxyType({}), MappingProxyType({}),
        128000, 128000, 8192, 8192, (), "standard", MappingProxyType({}), MappingProxyType({}), (cred,),
        antigravity_config=MappingProxyType({"enabled": True, "alias": "qwen4", "roles": ("orchestrator", "executor")}),
    )
    return RoutingSnapshot(
        1, 1, 10.0, MappingProxyType({"p1": prov}), MappingProxyType({"L1": leg}), MappingProxyType({"c1": cred}),
        (), MappingProxyType({}), MappingProxyType({}), MappingProxyType({}), MappingProxyType({}), MappingProxyType({}),
        antigravity_settings=SnapshotAntigravitySettings(enabled=True),
    )


@pytest.mark.asyncio
async def test_cloudcode_upstream_allowlist_mutate_and_passthrough_sanitizer() -> None:
    seen: list[tuple[str, str, bytes]] = []
    syn = base64.b64encode(b"agy-raw-sig-v1:legacy").decode("ascii")
    native = base64.b64encode(b"google-native-sig").decode("ascii")

    def _handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, str(req.url), req.content))
        if req.url.path == "/v1internal:fetchAvailableModels":
            return httpx.Response(200, json={"models": {}, "groupedModels": {"g": {}}})
        if req.url.path == "/v1alpha:fetchConfig":
            return httpx.Response(200, json={"experimentConfig": {"experimentFlags": []}})
        return httpx.Response(200, content=b"data: ok\n\n", headers={"content-type": "text/event-stream"})

    cc = CloudCodeUpstreamClient(cloudcode_override="https://cc.test", aicode_override="https://ai.test")
    assert CloudCodeUpstreamClient().cloudcode_upstreams() == (CLOUDCODE_DAILY_UPSTREAM, CLOUDCODE_PROD_UPSTREAM)
    assert CloudCodeUpstreamClient().aicode_upstreams() == (AICODE_DEFAULT_UPSTREAM,)

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        r1 = await cc.handle_cloudcode_request(
            method="POST", path="/v1internal:fetchAvailableModels", request_uri="/v1internal:fetchAvailableModels",
            headers={"authorization": "Bearer goog-tok"}, body=b"{}", snapshot=_snap(), http_client=client,
        )
        assert r1.status_code == 200
        doc1 = json.loads((r1.body or b"{}").decode("utf-8"))
        assert "byom/qwen4" in doc1["models"]

        r2 = await cc.handle_cloudcode_request(
            method="GET", path="/v1alpha:fetchConfig", request_uri="/v1alpha:fetchConfig",
            headers={"authorization": "Bearer goog-tok"}, body=b"", snapshot=_snap(), is_aicode=True, http_client=client,
        )
        doc2 = json.loads((r2.body or b"{}").decode("utf-8"))
        assert doc2["experimentConfig"]["experimentFlags"][0]["name"] == "orchestrator-model-roles"

        gen_body = json.dumps({"contents": [{"role": "model", "parts": [{"functionCall": {"name": "a"}, "thoughtSignature": syn}, {"text": "x", "thoughtSignature": native}]}]}).encode("utf-8")
        r3 = await cc.handle_cloudcode_request(
            method="POST", path="/v1internal:streamGenerateContent", request_uri="/v1internal:streamGenerateContent?alt=sse",
            headers={"content-type": "application/json", "authorization": "Bearer goog-tok"}, body=gen_body, snapshot=_snap(), http_client=client,
        )
        assert r3.stream_iter is not None
        chunks = [c async for c in r3.stream_iter]
        assert b"".join(chunks) == b"data: ok\n\n"
        fwd_gen = json.loads(seen[2][2].decode("utf-8"))
        assert fwd_gen["contents"][0]["parts"][0]["thoughtSignature"] == PLACEHOLDER_THOUGHT_SIGNATURE
        assert fwd_gen["contents"][0]["parts"][1]["thoughtSignature"] == native


class _TrackedWireStream(httpx.AsyncByteStream):
    """Supply actual wire bytes so HTTPX, rather than a fake response, decodes them."""

    def __init__(self, chunks: list[bytes], *, fail: bool = False) -> None:
        self.chunks = chunks
        self.fail = fail
        self.closed = False
        self.yielded = 0

    async def __aiter__(self):
        for chunk in self.chunks:
            self.yielded += 1
            yield chunk
        if self.fail:
            raise httpx.ReadError("synthetic upstream disconnect")

    async def aclose(self) -> None:
        self.closed = True


def _wire_response(status: int, stream: _TrackedWireStream, content_type: str, encoding: str = "gzip") -> httpx.Response:
    headers = {"content-type": content_type, "content-length": str(sum(map(len, stream.chunks))), "x-upstream": "kept"}
    if encoding:
        headers["content-encoding"] = encoding
    return httpx.Response(status, headers=headers, stream=stream)


def _gzip_chunks(parts: list[bytes]) -> list[bytes]:
    compressor = zlib.compressobj(wbits=31)
    chunks = [compressor.compress(part) + compressor.flush(zlib.Z_SYNC_FLUSH) for part in parts]
    return [*chunks, compressor.flush(zlib.Z_FINISH)]


_METADATA_CASES = [
    pytest.param("POST", "/v1internal:fetchAvailableModels", False, "models", id="fetchAvailableModels"),
    pytest.param("POST", "/v1internal:listExperiments", False, "flags", id="listExperiments"),
    pytest.param("GET", "/v1alpha:fetchConfig", True, "experimentConfig", id="fetchConfig"),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,is_aicode,field", _METADATA_CASES)
async def test_agy_aud_03_metadata_gzip_transport_injects_once(method, path, is_aicode, field) -> None:
    wire = gzip.compress(b'{"untouched":true}')
    stream = _TrackedWireStream([wire[:7], wire[7:]])
    cc = CloudCodeUpstreamClient(cloudcode_override="https://cc.test", aicode_override="https://ai.test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: _wire_response(200, stream, "application/json"))) as client:
        result = await cc.handle_cloudcode_request(
            method=method, path=path, request_uri=path, headers={}, body=b"", snapshot=_snap(),
            is_aicode=is_aicode, http_client=client,
        )
    assert stream.closed and stream.yielded == 2
    assert result.status_code == 200 and result.stream_iter is None
    doc = json.loads(result.body)
    assert doc["untouched"] is True
    if field == "models":
        assert "byom/qwen4" in doc[field]
    else:
        flags = doc[field] if field == "flags" else doc[field]["experimentFlags"]
        roles = json.loads(next(flag["stringValue"] for flag in flags if flag["name"] == "orchestrator-model-roles"))
        assert "byom/qwen4" in roles["orchestrators"]
    assert "content-encoding" not in result.headers
    assert "content-length" not in result.headers
    assert result.headers["x-upstream"] == "kept"


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [b"not json", b"[1,2]", b"null"], ids=["invalid-json", "array", "null"])
async def test_agy_aud_03_metadata_gzip_non_object_passthrough(payload) -> None:
    stream = _TrackedWireStream([gzip.compress(payload)])
    path = "/v1internal:fetchAvailableModels"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: _wire_response(200, stream, "application/json"))) as client:
        result = await CloudCodeUpstreamClient(cloudcode_override="https://cc.test").handle_cloudcode_request(
            method="POST", path=path, request_uri=path, headers={}, body=b"{}", snapshot=_snap(), http_client=client,
        )
    assert result.body == payload and stream.closed
    assert "content-encoding" not in result.headers
    assert "content-length" not in result.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,is_aicode,field", _METADATA_CASES)
async def test_agy_aud_04_metadata_gzip_error_decoded_headers(method, path, is_aicode, field) -> None:
    payload = b'{"error":"synthetic denied"}'
    stream = _TrackedWireStream([gzip.compress(payload)])
    cc = CloudCodeUpstreamClient(cloudcode_override="https://cc.test", aicode_override="https://ai.test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: _wire_response(403, stream, "application/json"))) as client:
        result = await cc.handle_cloudcode_request(
            method=method, path=path, request_uri=path, headers={}, body=b"", snapshot=_snap(),
            is_aicode=is_aicode, http_client=client,
        )
    assert result.status_code == 403 and result.body == payload and stream.closed
    assert field not in json.loads(result.body)
    assert "content-encoding" not in result.headers
    assert "content-length" not in result.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("encoding", ["gzip", "deflate", ""], ids=["gzip", "deflate", "plain"])
@pytest.mark.parametrize("parts,content_type", [
    pytest.param([b"data: first\n\n", b"data: second\n\n"], "text/event-stream", id="sse-chunks"),
    pytest.param([b'{"ok":', b"true}"], "application/json", id="body-chunks"),
])
async def test_agy_aud_04_passthrough_transport_decoded_chunks(encoding, parts, content_type) -> None:
    chunks = _gzip_chunks(parts) if encoding == "gzip" else [zlib.compress(b"".join(parts))] if encoding else parts
    stream = _TrackedWireStream(chunks)
    path = "/v1internal:streamGenerateContent"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: _wire_response(200, stream, content_type, encoding))) as client:
        result = await CloudCodeUpstreamClient(cloudcode_override="https://cc.test").handle_cloudcode_request(
            method="POST", path=path, request_uri=path, headers={}, body=b"{}", snapshot=_snap(), http_client=client,
        )
        assert result.stream_iter is not None
        received = [chunk async for chunk in result.stream_iter]
    assert b"".join(received) == b"".join(parts)
    assert stream.closed and stream.yielded == len(chunks)
    if encoding in ("gzip", ""):
        assert len(received) >= 2
    assert "content-encoding" not in result.headers
    assert "content-length" not in result.headers
    assert result.headers["content-type"] == content_type


@pytest.mark.asyncio
@pytest.mark.parametrize("termination", ["early-close", "cancel", "read-error"])
async def test_agy_aud_04_passthrough_stream_cleanup(termination) -> None:
    stream = _TrackedWireStream(_gzip_chunks([b"data: first\n\n", b"data: second\n\n"]), fail=termination == "read-error")
    path = "/v1internal:streamGenerateContent"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: _wire_response(200, stream, "text/event-stream"))) as client:
        result = await CloudCodeUpstreamClient(cloudcode_override="https://cc.test").handle_cloudcode_request(
            method="POST", path=path, request_uri=path, headers={}, body=b"{}", snapshot=_snap(), http_client=client,
        )
        iterator = result.stream_iter
        assert iterator is not None
        assert await anext(iterator) == b"data: first\n\n"
        assert not stream.closed
        if termination == "early-close":
            await iterator.aclose()
        elif termination == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await iterator.athrow(asyncio.CancelledError())
        else:
            with pytest.raises(httpx.ReadError, match="synthetic upstream disconnect"):
                _ = [chunk async for chunk in iterator]
        assert stream.closed


@pytest.mark.asyncio
@pytest.mark.parametrize("encoding", ["br", "br, gzip"], ids=["unsupported-brotli", "stacked-encoding"])
@pytest.mark.parametrize("decoder_available", [False, True], ids=["decoder-absent", "decoder-available"])
async def test_agy_aud_16_passthrough_preserves_unsupported_encoded_wire_bytes(
    encoding, decoder_available, monkeypatch,
) -> None:
    if decoder_available:
        class _IdentityDecoder:
            def decode(self, data: bytes) -> bytes:
                return data

            def flush(self) -> bytes:
                return b""

        monkeypatch.setitem(httpx._decoders.SUPPORTED_DECODERS, "br", _IdentityDecoder)
    wire = bytes.fromhex("0b0680646174613a2066697273740a0a03")
    stream = _TrackedWireStream([wire])
    path = "/v1internal:streamGenerateContent"
    async with httpx.AsyncClient(transport=httpx.MockTransport(
        lambda req: _wire_response(200, stream, "text/event-stream", encoding),
    )) as client:
        result = await CloudCodeUpstreamClient(cloudcode_override="https://cc.test").handle_cloudcode_request(
            method="POST", path=path, request_uri=path, headers={}, body=b"{}", snapshot=_snap(), http_client=client,
        )
        assert result.stream_iter is not None
        received = [chunk async for chunk in result.stream_iter]
    assert b"".join(received) == wire
    assert stream.closed and stream.yielded == 1
    assert result.headers["content-encoding"] == encoding
    assert result.headers["content-length"] == str(len(wire))
    assert result.headers["content-type"] == "text/event-stream"


@pytest.mark.asyncio
async def test_agy_aud_16_metadata_with_unsupported_encoding_stays_raw() -> None:
    wire = bytes.fromhex("0b0680646174613a2066697273740a0a03")
    stream = _TrackedWireStream([wire])
    seen_accept_encoding: list[str] = []
    path = "/v1internal:fetchAvailableModels"

    def _handler(req: httpx.Request) -> httpx.Response:
        seen_accept_encoding.append(req.headers["accept-encoding"])
        return _wire_response(200, stream, "application/json", "br")

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        result = await CloudCodeUpstreamClient(cloudcode_override="https://cc.test").handle_cloudcode_request(
            method="POST", path=path, request_uri=path, headers={}, body=b"{}", snapshot=_snap(), http_client=client,
        )
    assert seen_accept_encoding == ["gzip, deflate"]
    assert result.body == wire and stream.closed
    assert result.headers["content-encoding"] == "br"
    assert result.headers["content-length"] == str(len(wire))
    assert result.headers["content-type"] == "application/json"
