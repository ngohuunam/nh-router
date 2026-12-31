"""Tier 1 Opaque-Box E2E Tests: 4x4 Proxy Protocols, Media & Security (FA6 + FA3).

Covers:
- FA6: 4x4 Proxy Protocols (same-protocol non-stream & SSE, cross-protocol pairs,
  `/v1/models`, `/v1/images/generations`, `/v1/videos/generations`, `RC12` usage) (>=8 tests)
- FA3 Security: 4-Principal Auth (`proxy_client`, `ui_admin`, `external_agent`,
  unauthenticated/invalid), CSRF cross-origin guard, SSRF guard (>=6 tests)
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from tests.e2e.conftest import collect_sse_text, seed_proxy_route_http


def _protocol_model_and_endpoint(proto: str, *, stream: bool = False) -> tuple[str, str, dict[str, Any]]:
    if proto == "openai":
        return (
            "gpt-5",
            "/v1/chat/completions",
            {
                "model": "gpt-5",
                "messages": [{"role": "system", "content": "Sys"}, {"role": "user", "content": "Hi"}],
                "stream": stream,
                **({"stream_options": {"include_usage": True}} if stream else {}),
            },
        )
    if proto == "openai_responses":
        return (
            "gpt-5",
            "/v1/responses",
            {
                "model": "gpt-5",
                "store": False,
                "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hi"}]}],
                "stream": stream,
            },
        )
    if proto == "anthropic":
        return (
            "claude-sonnet-4",
            "/v1/messages",
            {
                "model": "claude-sonnet-4",
                "max_tokens": 512,
                "messages": [{"role": "user", "content": [{"type": "text", "text": "Hi"}]}],
                "stream": stream,
            },
        )
    if proto == "gemini_v1beta":
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return (
            "gemini-2.5-pro",
            f"/v1beta/models/gemini-2.5-pro:{action}",
            {
                "contents": [{"role": "user", "parts": [{"text": "Hi"}]}],
            },
        )
    raise ValueError(f"Unsupported protocol: {proto}")


def _client_headers_for_proto(proto: str, token: str) -> dict[str, str]:
    if proto == "anthropic":
        return {"x-api-key": token, "anthropic-version": "2023-06-01"}
    if proto == "gemini_v1beta":
        return {"x-goog-api-key": token}
    return {"Authorization": f"Bearer {token}"}


# ===========================================================================
# FA6 — 4x4 Proxy Protocols & Media (>=8 tests)
# ===========================================================================


@pytest.mark.parametrize("provider_protocol", ["openai", "gemini_v1beta"])
def test_fa6_proxy_models_with_client_bearer(app_client, mock_upstream, provider_protocol) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, provider_protocol=provider_protocol, client_name="ModelsClient", template_name="ModelsTpl")
    resp = app_client.get("/v1/models", headers={"Authorization": f"Bearer {seeded['client_token']}"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("object") == "list"
    assert isinstance(body.get("data"), list) and len(body["data"]) >= 1
    assert any(m.get("id") for m in body["data"])
    assert [m["id"] for m in body["data"]] == mock_upstream.models
    listing = mock_upstream.last_request("models")
    assert listing is not None and listing.method == "GET"
    assert listing.org_key == seeded["secret"]
    assert listing.org_key != seeded["client_token"]


@pytest.mark.parametrize("proto", ["openai", "openai_responses", "anthropic", "gemini_v1beta"])
def test_fa6_proxy_same_protocol_non_stream_all_4_protocols(app_client, mock_upstream, proto: str) -> None:
    model_id, endpoint, payload = _protocol_model_and_endpoint(proto, stream=False)
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol=proto,
        model_id=model_id,
        client_name=f"SameNS-{proto}",
        template_name=f"SameNS-{proto}",
    )
    mock_upstream.set_default(proto, text=f"hello-{proto}")

    resp = app_client.post(endpoint, headers=_client_headers_for_proto(proto, seeded["client_token"]), json=payload)
    assert resp.status_code == 200, f"{proto} non-stream failed: {resp.status_code} {resp.text}"
    data = resp.json()

    if proto == "openai":
        assert data["object"] == "chat.completion"
        assert data["choices"][0]["message"]["content"] == f"hello-{proto}"
    elif proto == "openai_responses":
        assert data["object"] == "response" and data["status"] == "completed"
        assert f"hello-{proto}" in json.dumps(data["output"])
    elif proto == "anthropic":
        assert data["type"] == "message"
        assert any(b.get("type") == "text" and b.get("text") == f"hello-{proto}" for b in data["content"])
    elif proto == "gemini_v1beta":
        assert data["candidates"][0]["finishReason"] == "STOP"
        assert any(p.get("text") == f"hello-{proto}" for p in data["candidates"][0]["content"]["parts"])

    up_req = mock_upstream.last_request(proto)
    assert up_req is not None
    assert up_req.headers_lower.get("authorization", "") != f"Bearer {seeded['client_token']}"


@pytest.mark.parametrize("proto", ["openai", "openai_responses", "anthropic", "gemini_v1beta"])
def test_fa6_proxy_same_protocol_sse_streaming_all_4_protocols(app_client, mock_upstream, proto: str) -> None:
    model_id, endpoint, payload = _protocol_model_and_endpoint(proto, stream=True)
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol=proto,
        model_id=model_id,
        client_name=f"SameSSE-{proto}",
        template_name=f"SameSSE-{proto}",
    )
    mock_upstream.set_default(proto, text=f"stream-{proto}")

    with app_client.stream(
        "POST",
        endpoint,
        headers=_client_headers_for_proto(proto, seeded["client_token"]),
        json=payload,
    ) as resp:
        assert resp.status_code == 200, f"{proto} stream failed: {resp.status_code}"
        assert "text/event-stream" in resp.headers.get("content-type", "")
        raw = "".join(resp.iter_text())

    assert f"stream-{proto}" in collect_sse_text(raw)
    if proto == "openai":
        assert "data: [DONE]" in raw
    elif proto == "openai_responses":
        assert "response.completed" in raw
    elif proto == "anthropic":
        assert "message_stop" in raw
    elif proto == "gemini_v1beta":
        assert '"STOP"' in raw

    logs = app_client.get("/api/logs/requests?page=1&page_size=25").json()
    assert logs["total"] >= 1 and logs["items"][0]["status_code"] == 200


def test_fa6_proxy_cross_openai_chat_to_anthropic_with_tools_and_usage(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="anthropic",
        model_id="claude-sonnet-4",
        client_name="CrossOaiToAnth",
        template_name="CrossOaiToAnth",
        protocol_capabilities={"origin_protocol": "anthropic"},
    )
    mock_upstream.enqueue(
        "anthropic",
        {
            "text": "",
            "tool_calls": [{"id": "toolu_wx_1", "name": "get_weather", "args": {"city": "Hanoi"}}],
            "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "cache_creation_input_tokens": 2, "output_tokens": 8},
        },
    )

    resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={
            "model": "gpt-5",
            "messages": [{"role": "user", "content": "Weather in Hanoi?"}],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "get_weather",
                        "description": "Get weather",
                        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
                    },
                }
            ],
            "stream": False,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    tcs = body["choices"][0]["message"]["tool_calls"]
    assert len(tcs) == 1
    assert tcs[0]["function"]["name"] == "get_weather"
    assert json.loads(tcs[0]["function"]["arguments"])["city"] == "Hanoi"

    # RC12: Anthropic additive input (10 + 5 + 2 = 17) normalized into inclusive prompt_tokens=17, total=25
    assert body["usage"]["prompt_tokens"] == 17
    assert body["usage"]["completion_tokens"] == 8
    assert body["usage"]["total_tokens"] == 25

    up = mock_upstream.last_request("anthropic")
    assert up is not None and up.json_body["tools"][0]["name"] == "get_weather"

    log_item = app_client.get("/api/logs/requests?page=1&page_size=25").json()["items"][0]
    assert log_item["input_tokens"] == 17
    assert log_item["cached_tokens"] == 5
    assert log_item["output_tokens"] == 8
    assert log_item["total_tokens"] == 25


def test_fa6_proxy_cross_anthropic_to_openai_responses_with_thinking(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai_responses",
        model_id="gpt-5",
        client_name="CrossAnthToResp",
        template_name="CrossAnthToResp",
        protocol_capabilities={"origin_protocol": "openai_responses", "thinking_api_style": "openai_responses"},
    )
    mock_upstream.enqueue(
        "openai_responses",
        {
            "thinking": "chain of thought summary",
            "text": "Responses answer",
            "usage": {"input_tokens": 20, "cached_tokens": 4, "output_tokens": 12, "reasoning_tokens": 6},
        },
    )

    resp = app_client.post(
        "/v1/messages",
        headers={"x-api-key": seeded["client_token"], "anthropic-version": "2023-06-01"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "thinking": {"type": "adaptive"},
            "messages": [{"role": "user", "content": [{"type": "text", "text": "Think and reply"}]}],
            "stream": False,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["type"] == "message"
    assert any(b.get("type") == "text" and "Responses answer" in b.get("text", "") for b in data["content"])
    assert data["usage"]["output_tokens"] == 12


def test_fa6_proxy_cross_gemini_to_openai_chat_streaming(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-5",
        client_name="CrossGemToOai",
        template_name="CrossGemToOai",
    )
    mock_upstream.enqueue(
        "openai",
        {
            "text": "Hello from OpenAI",
            "usage": {"prompt_tokens": 14, "cached_tokens": 0, "completion_tokens": 6},
        },
    )

    with app_client.stream(
        "POST",
        "/v1beta/models/gemini-2.5-pro:streamGenerateContent?alt=sse",
        headers={"x-goog-api-key": seeded["client_token"]},
        json={"contents": [{"role": "user", "parts": [{"text": "Say hello"}]}]},
    ) as resp:
        assert resp.status_code == 200, resp.text
        assert "text/event-stream" in resp.headers.get("content-type", "")
        raw = "".join(resp.iter_text())

    assert "Hello from OpenAI" in collect_sse_text(raw)
    assert '"STOP"' in raw
    up = mock_upstream.last_request("openai")
    assert up is not None
    assert up.json_body["stream"] is True
    assert up.json_body.get("stream_options", {}).get("include_usage") is True


def test_fa6_proxy_cross_openai_responses_to_gemini_v1beta(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="gemini_v1beta",
        model_id="gemini-2.5-pro",
        client_name="CrossRespToGem",
        template_name="CrossRespToGem",
        protocol_capabilities={"origin_protocol": "gemini_v1beta"},
    )
    mock_upstream.enqueue(
        "gemini_v1beta",
        {
            "text": "Hi from Gemini",
            "usage": {"promptTokenCount": 16, "cachedContentTokenCount": 4, "candidatesTokenCount": 10, "thoughtsTokenCount": 3},
        },
    )

    resp = app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={
            "model": "gpt-5",
            "store": False,
            "stream": False,
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hi Gemini"}]}],
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["object"] == "response" and data["status"] == "completed"
    assert "Hi from Gemini" in json.dumps(data["output"])
    assert data["usage"]["input_tokens"] == 16
    assert data["usage"]["output_tokens"] == 13
    assert data["usage"]["total_tokens"] == 29

    up = mock_upstream.last_request("gemini_v1beta")
    assert up is not None
    assert "stream" not in (up.json_body or {})


def test_fa6_proxy_media_images_and_videos_json_passthrough(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai",
        model_id="gpt-image-1",
        client_name="MediaClient",
        template_name="MediaTpl",
        leg_capabilities={
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": True, "mode": "allow"},
            "VIDEO": {"supported": True, "mode": "allow"},
        },
        assign_slots=("TEXT_TOOL", "IMAGE", "VIDEO"),
    )

    img_resp = app_client.post(
        "/v1/images/generations",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-image-1", "prompt": "a cobalt network router", "n": 1},
    )
    assert img_resp.status_code == 200, img_resp.text
    assert img_resp.json()["data"][0]["url"] == "https://example.com/mock-image.png"
    assert mock_upstream.last_request("images") is not None

    vid_resp = app_client.post(
        "/v1/videos/generations",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "sora-2", "prompt": "packets flowing smoothly"},
    )
    assert vid_resp.status_code == 200, vid_resp.text
    assert vid_resp.json()["data"][0]["url"] == "https://example.com/mock-video.mp4"
    assert mock_upstream.last_request("videos") is not None


# ===========================================================================
# FA3 Security — 4-Principal Auth, CSRF & SSRF Guard (>=6 tests)
# ===========================================================================


def test_fa3_security_proxy_client_3_header_styles_and_control_plane_denied(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="AuthClient", template_name="AuthTpl")
    tok = seeded["client_token"]

    # 3 supported client auth header styles on data plane
    assert app_client.get("/v1/models", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    assert app_client.get("/v1/models", headers={"x-api-key": tok}).status_code == 200
    assert app_client.get("/v1/models", headers={"x-goog-api-key": tok}).status_code == 200
    assert app_client.get("/v1/models", params={"key": tok}).status_code == 200
    listings = [request for request in mock_upstream.requests if request.route_key == "models"]
    assert len(listings) == 4
    assert all(request.org_key == seeded["secret"] for request in listings)

    # proxy_client token must be denied on control-plane endpoints
    for method, path, body in (
        ("GET", "/api/clients", None),
        ("POST", "/api/routing/drafts", {"base_version": 1}),
        ("POST", f"/api/keys/{seeded['cred_id']}/reveal", {"confirmed": True}),
    ):
        hdrs = {"Authorization": f"Bearer {tok}"}
        r = app_client.get(path, headers=hdrs) if method == "GET" else app_client.post(path, headers=hdrs, json=body)
        assert r.status_code in (401, 403), f"proxy_client must be denied on {method} {path}, got {r.status_code}"


def test_fa3_security_ui_admin_control_plane_ok_data_plane_denied(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="AdminCheck", template_name="AdminCheck")

    assert app_client.get("/api/clients").status_code == 200
    assert app_client.get("/api/routing/state").status_code == 200
    assert app_client.post(f"/api/keys/{seeded['cred_id']}/reveal", json={"confirmed": True}).status_code == 200

    # Local ui_admin without a proxy_client bearer must be denied on data plane
    assert app_client.get("/v1/models").status_code in (401, 403)
    assert app_client.post(
        "/v1/chat/completions",
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]},
    ).status_code in (401, 403)


def test_fa3_security_external_agent_allowed_agent_tool_denied_key_reveal(
    app_client, run_nhctl, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="ExtAgent",
        template_name="ExtAgentTpl",
        secret="sk-top-secret-agent-deny-9999",
    )

    agent_headers = {"X-Agent-Id": "agent:e2e-ext"}
    saved_origin = app_client.headers.pop("Origin", None)
    try:
        ok_tool = app_client.post(
            "/api/agent/tool",
            headers=agent_headers,
            json={"tool": "get_route_state", "args": {}},
        )
        assert ok_tool.status_code == 200, ok_tool.text

        deny_http = app_client.post(
            "/api/agent/tool",
            headers=agent_headers,
            json={"tool": "reveal_key", "args": {"cred_id": seeded["cred_id"]}},
        )
        assert deny_http.status_code in (400, 403, 404)
        assert seeded["secret"] not in deny_http.text
    finally:
        if saved_origin is not None:
            app_client.headers["Origin"] = saved_origin

    # CLI with external_agent principal must be denied (exit 5) on key reveal
    code, payload, out, _err = run_nhctl(
        ["key", "reveal", seeded["cred_id"], "--confirmed", "--json"],
        env_overrides={"NH_CLI_DEFAULT_PRINCIPAL": "external_agent"},
    )
    assert code == 5 or (code != 0 and payload is not None and payload.get("ok") is False)
    assert seeded["secret"] not in out


def test_fa3_security_unauthenticated_invalid_and_disabled_client_rejected(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="DisableAuth", template_name="DisableAuth")
    chat_body = {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": False}

    # Missing auth
    assert app_client.post("/v1/chat/completions", json=chat_body).status_code == 401
    # Invalid bearer
    assert (
        app_client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer sk-invalid-token-0000"},
            json=chat_body,
        ).status_code
        == 401
    )
    # Disabled client
    assert app_client.patch(f"/api/clients/{seeded['client_id']}", json={"enabled": False}).status_code == 200
    dis_resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json=chat_body,
    )
    assert dis_resp.status_code in (401, 403)


def test_fa3_security_csrf_cross_origin_rejected_403(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="CsrfBase", template_name="CsrfBase")
    evil_origin = {"Origin": "https://evil.example"}

    # (a) Cross-origin Origin rejected with 403
    assert app_client.post("/api/clients", headers=evil_origin, json={"name": "Evil", "text_tool_template": seeded["template_id"]}).status_code == 403
    assert app_client.post("/api/routing/drafts", headers=evil_origin, json={"base_version": 1}).status_code == 403
    assert app_client.post("/api/routing/undo", headers=evil_origin, json={}).status_code == 403

    # Remove default same-origin Origin to test Referer-only and missing-CSRF vectors cleanly
    saved_origin = app_client.headers.pop("Origin", None)
    try:
        # (b) Cross-origin Referer with Origin absent -> 403
        assert (
            app_client.post(
                "/api/providers",
                headers={"Referer": "https://evil.example/evil"},
                json={"name": "EvilProv", "prefix": "E", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            ).status_code
            == 403
        )
        # (c) Missing all CSRF headers (Origin, Referer, Sec-Fetch-Site absent) -> 403
        assert (
            app_client.post(
                "/api/clients",
                json={"name": "NoCsrf", "text_tool_template": seeded["template_id"]},
            ).status_code
            == 403
        )
        assert app_client.post("/api/routing/undo", json={}).status_code == 403
    finally:
        if saved_origin is not None:
            app_client.headers["Origin"] = saved_origin


def test_fa3_security_ssrf_guard_blocks_metadata_and_private_ips(app_client, run_nhctl) -> None:
    for bad_url in (
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5:8080/v1",
        "http://192.168.1.10/v1",
    ):
        resp = app_client.post(
            "/api/providers",
            json={
                "name": "SSRF Test",
                "prefix": "S",
                "base_url": bad_url,
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        assert resp.status_code in (400, 403, 422), f"SSRF URL {bad_url!r} should be blocked, got {resp.status_code}"

    # CLI SSRF guard check
    code, payload, _out, _err = run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "prov-ssrf",
            "--name",
            "SSRF CLI",
            "--prefix",
            "S",
            "--base-url",
            "http://169.254.169.254/latest/meta-data",
            "--protocol",
            "openai",
            "--auth-mode",
            "api_key",
            "--billing-mode",
            "topup",
            "--json",
        ]
    )
    assert code in (2, 6) and payload is not None and payload["ok"] is False
