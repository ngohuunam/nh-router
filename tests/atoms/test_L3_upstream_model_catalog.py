"""Tests for read-only, bounded L3 upstream model listing."""
from __future__ import annotations

import importlib
from typing import Any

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
