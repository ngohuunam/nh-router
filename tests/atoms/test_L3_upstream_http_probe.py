"""Unit tests for L3_protocol_bridge/upstream_http_probe."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
from app.atoms.L3_protocol_bridge.upstream_http_probe import (
    probe_http_get_json,
    probe_target_http,
    send_upstream_attempt,
)


def test_probe_http_get_json_and_probe_target_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
        if req.url.path.endswith("/balance"):
            return httpx.Response(200, json={"balance_vnd": 42000.0})
        return httpx.Response(404)

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(_handler), reset_sidecar=True)
    try:
        async def _run() -> tuple[dict[str, object], dict[str, object]]:
            body, ms = await probe_http_get_json("http://127.0.0.1:9999/v1/models", {}, 5.0, "sk-1")
            assert ms >= 0.0
            res = await probe_target_http(
                {"base_url": "http://127.0.0.1:9999/v1", "protocol": "openai", "balance_api_path": "/balance"},
                "sk-1",
                "api_key",
                5.0,
                check_balance=True,
            )
            return body, res

        body, res = asyncio.run(_run())
        assert body["data"][0]["id"] == "gpt-5"
        assert res["ok"] is True
        assert res["models"] == ["gpt-5"]
        assert res["balance_vnd"] == 42000.0
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_send_upstream_attempt_success_and_ssrf_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")

    async def _run() -> tuple[int, int]:
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"id": "ok"}))
        async with httpx.AsyncClient(transport=transport) as client:
            res_ok = await send_upstream_attempt(
                client,
                "http://127.0.0.1:9999/v1/chat/completions",
                {"Authorization": "Bearer k"},
                {"model": "gpt-5"},
                False,
                ExecutionOptions(ssrf_resolve_dns=False),
            )
            if res_ok[0] is not None:
                await res_ok[0].aclose()

            res_ssrf = await send_upstream_attempt(
                client,
                "http://169.254.169.254/latest/meta-data",
                {},
                {},
                False,
                ExecutionOptions(ssrf_resolve_dns=False),
            )
            return res_ok[1], res_ssrf[1]

    st_ok, st_ssrf = asyncio.run(_run())
    assert st_ok == 200
    assert st_ssrf == 0


def test_m7_r2_bug8_probe_http_get_json_redacts_before_slicing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    secret = "opaque-straddle-secret-999"
    body = ("z" * 290) + secret + ("w" * 50)
    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(lambda _r: httpx.Response(401, text=body)), reset_sidecar=True)
    try:
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            asyncio.run(probe_http_get_json("http://127.0.0.1:9999/v1/models", {}, 5.0, secret))
        assert secret not in str(exc_info.value)
    finally:
        reset_bridge_pool(reset_sidecar=True)
