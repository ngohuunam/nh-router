"""Unit tests for L3_protocol_bridge/cloudcode_proxy_upstream."""
from __future__ import annotations

import base64
import json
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
