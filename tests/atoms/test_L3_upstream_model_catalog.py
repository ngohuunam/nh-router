"""Tests for read-only, bounded L3 upstream model listing."""
from __future__ import annotations

import asyncio
import importlib
from typing import Any

import anyio
import httpx
import pytest

from app.atoms.L3_protocol_bridge.upstream_model_catalog import (
    MAX_LISTED_MODELS,
    ModelCatalogResult,
    list_upstream_models,
)


def _provider(protocol: str = "openai", **extra: Any) -> dict[str, Any]:
    return {
        "id": "p1", "protocol": protocol, "base_url": "http://127.0.0.1:9999/v1",
        "auth_mode": "api_key", "protocol_capabilities": {}, "extra": {}, **extra,
    }


def _leg(**extra: Any) -> dict[str, Any]:
    return {"id": "l1", "provider_id": "p1", **extra}


def _cred(**extra: Any) -> dict[str, Any]:
    return {"id": "c1", "leg_id": "l1", "cred_type": "api_key", **extra}


def _disable_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    module = importlib.import_module("app.atoms.L3_protocol_bridge.upstream_model_catalog.atom")
    actual = module.prepare_pinned_target
    monkeypatch.setattr(
        module, "prepare_pinned_target",
        lambda url, resolve_dns=True: actual(url, resolve_dns=False, allow_loopback=True),
    )


async def test_listing_uses_one_request_same_credential_and_exact_dedupe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_dns(monkeypatch)
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": [
            {"id": "Model-A"}, {"id": "Model-A"}, {"name": "models/Model-B"},
            {"id": "model-a"}, {"id": ""}, 7,
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await list_upstream_models(
            _provider(), _leg(), _cred(), "secret-one", http_client=client,
        )
    assert result == ModelCatalogResult(("Model-A", "Model-B", "model-a"))
    assert result.listing_complete == "unknown"
    assert len(seen) == 1 and seen[0].method == "GET"
    assert str(seen[0].url).endswith("/v1/models")
    assert seen[0].headers["authorization"] == "Bearer secret-one"
    assert "secret-one" not in repr(result)


async def test_listing_rejects_more_than_200_without_truncating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_dns(monkeypatch)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"data": [{"id": f"m{i}"} for i in range(MAX_LISTED_MODELS + 1)]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="exceeds 200"):
            await list_upstream_models(_provider(), _leg(), _cred(), "", http_client=client)
    assert calls == 1


async def test_listing_enforces_body_and_membership_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_dns(monkeypatch)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"x" * 32)),
    ) as client:
        module = importlib.import_module("app.atoms.L3_protocol_bridge.upstream_model_catalog.atom")
        monkeypatch.setattr(module, "MAX_PROBE_BYTES", 16)
        with pytest.raises(ValueError, match="byte limit"):
            await list_upstream_models(_provider(), _leg(), _cred(), "", http_client=client)
        with pytest.raises(ValueError, match="does not belong"):
            await list_upstream_models(_provider(), _leg(), _cred(leg_id="other"), "", http_client=client)
        with pytest.raises(ValueError, match="timeout"):
            await list_upstream_models(_provider(), _leg(), _cred(), "", 30.1, http_client=client)


class _HangingListingStream(httpx.AsyncByteStream):
    def __init__(self) -> None:
        self.started = anyio.Event()
        self.closed = False

    async def __aiter__(self):
        self.started.set()
        yield b'{"data":['
        await anyio.sleep_forever()

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("healthy_provider", ["p1", "p2"], ids=["same-provider", "other-provider"])
async def test_hanging_sources_cannot_starve_later_healthy_listing(
    monkeypatch: pytest.MonkeyPatch, healthy_provider: str,
) -> None:
    _disable_dns(monkeypatch)
    streams = {f"hanging-{i}": _HangingListingStream() for i in range(3)}
    responses: list[httpx.Response] = []
    finished: set[str] = set()
    healthy_done = anyio.Event()
    results: dict[str, ModelCatalogResult] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        secret = request.headers["authorization"].removeprefix("Bearer ")
        response = (httpx.Response(200, stream=streams[secret]) if secret in streams
                    else httpx.Response(200, json={"data": [{"id": "healthy-model"}]}))
        responses.append(response)
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        async def fetch(secret: str, provider_id: str) -> None:
            try:
                results[secret] = await list_upstream_models(
                    _provider(id=provider_id), _leg(provider_id=provider_id),
                    _cred(id=secret), secret, http_client=client,
                )
                healthy_done.set()
            finally:
                finished.add(secret)

        with anyio.fail_after(2):
            async with anyio.create_task_group() as group:
                group.start_soon(fetch, "hanging-0", "p1")
                await streams["hanging-0"].started.wait()
                for secret in ("hanging-1", "hanging-2", "healthy"):
                    group.start_soon(fetch, secret, healthy_provider if secret == "healthy" else "p1")
                await healthy_done.wait()
                for stream in streams.values():
                    await stream.started.wait()
                group.cancel_scope.cancel()
    assert results == {"healthy": ModelCatalogResult(("healthy-model",))}
    assert finished == {*streams, "healthy"}
    assert all(stream.closed for stream in streams.values())
    assert len(responses) == 4 and all(response.is_closed for response in responses)


async def test_external_cancellation_propagates_after_listing_tasks_and_streams_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_dns(monkeypatch)
    streams = {f"source-{i}": _HangingListingStream() for i in range(3)}
    finished: set[str] = set()
    cancelled: set[str] = set()
    responses: list[httpx.Response] = []

    def handler(request: httpx.Request) -> httpx.Response:
        secret = request.headers["authorization"].removeprefix("Bearer ")
        response = httpx.Response(200, stream=streams[secret])
        responses.append(response)
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        async def fetch(secret: str) -> None:
            try:
                await list_upstream_models(_provider(), _leg(), _cred(), secret, http_client=client)
            except asyncio.CancelledError:
                cancelled.add(secret)
                raise
            finally:
                finished.add(secret)

        async def fetch_all() -> None:
            async with anyio.create_task_group() as group:
                for secret in streams:
                    group.start_soon(fetch, secret)

        task = asyncio.create_task(fetch_all())
        try:
            with anyio.fail_after(2):
                for stream in streams.values():
                    await stream.started.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    assert task.done() and task.cancelled()
    assert finished == cancelled == set(streams)
    assert all(stream.closed for stream in streams.values())
    assert len(responses) == 3 and all(response.is_closed for response in responses)
