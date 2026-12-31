"""Tests for L4b_http/http_proxy."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.repo_logs_metrics import query_request_logs
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import init_bridge_pool, reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count, reset_stream_semaphores
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router
from app.atoms.L4b_http.http_proxy import ProxyAuthError, router as proxy_router


class _ChunkedAsyncStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for c in self._chunks:
            yield c

    async def aclose(self) -> None:
        self.closed = True


def _seed_proxy_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, handler: Any) -> tuple[FastAPI, Path, SnapshotStore, SseHub, dict[str, Any]]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    reset_stream_semaphores()
    init_bridge_pool(transport=httpx.MockTransport(handler), reset_sidecar=True)

    db_path = tmp_path / "test_proxy.db"
    init_database(db_path)
    with transaction(db_path) as tx:
        p1 = create_provider(tx, {"id": "prov-oa", "name": "OpenAI", "protocol": "openai", "base_url": "http://127.0.0.1:9300/v1", "prefix": "OA", "auth_mode": "api_key", "billing_mode": "topup"})
        p_off = create_provider(tx, {"id": "prov-off", "name": "Paused", "protocol": "openai", "base_url": "http://127.0.0.1:9301/v1", "prefix": "OF", "auth_mode": "api_key", "billing_mode": "topup", "status": "paused"})
        l1 = create_leg(tx, {"id": "leg-oa-1", "provider_id": p1["id"], "name": "OA-4o", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"}, "VISION": {"supported": False, "mode": "block"}, "IMAGE": {"supported": True, "mode": "allow"}, "VIDEO": {"supported": True, "mode": "allow"}}})
        l_dup = create_leg(tx, {"id": "leg-oa-dup", "provider_id": p1["id"], "name": "OA-4o-dup", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
        l_dis = create_leg(tx, {"id": "leg-oa-dis", "provider_id": p1["id"], "name": "OA-dis", "model_id": "gpt-disabled", "enabled": False, "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
        l_pau = create_leg(tx, {"id": "leg-off-1", "provider_id": p_off["id"], "name": "Off-leg", "model_id": "gpt-paused", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
        add_leg_credential(tx, l1["id"], {"id": "cred-1", "label": "k1", "secret": "sk-up-secret-111111"})
        add_leg_credential(tx, l_dup["id"], {"id": "cred-2", "label": "k2", "secret": "sk-up-secret-222222"})
        add_leg_credential(tx, l_dis["id"], {"id": "cred-3", "label": "k3", "secret": "sk-up-secret-333333"})
        add_leg_credential(tx, l_pau["id"], {"id": "cred-4", "label": "k4", "secret": "sk-up-secret-444444"})
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main Chain', 0, 1.0, 1.0)")
        tx.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('tpl-main', 'leg-oa-1', 0)")
        c1 = create_client(tx, {"id": "cli-cc", "name": "Claude Code", "text_tool_template": "tpl-main", "token": "sk-client-proxy-token-abcde"})
        tx.execute("INSERT INTO client_assignments (client_id, request_type, template_id) VALUES ('cli-cc', 'IMAGE', 'tpl-main'), ('cli-cc', 'VIDEO', 'tpl-main')")
        c_off = create_client(tx, {"id": "cli-off", "name": "Off", "text_tool_template": "tpl-main", "enabled": False, "token": "sk-client-off-token-zyxwv"})

    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    hub = SseHub(keepalive_sec=1.0)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = hub
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(proxy_router)
    return app, db_path, store, hub, {"client_token": c1["token"], "off_token": c_off["token"]}


def _oa_ok_handler(request: httpx.Request) -> httpx.Response:
    if request.method == "GET" and request.url.path == "/v1/models":
        assert request.url.port == 9300
        assert request.headers["authorization"] in ("Bearer sk-up-secret-111111", "Bearer sk-up-secret-222222")
        return httpx.Response(200, json={"object": "list", "data": [{"id": "gpt-4o", "object": "model"}]})
    if request.url.path.endswith("/images/generations"):
        return httpx.Response(200, json={"created": 1, "data": [{"url": "https://img.example/1.png"}]})
    if request.url.path.endswith("/videos/generations"):
        return httpx.Response(200, json={"id": "vid-1", "status": "queued"})
    body = json.loads(request.content.decode("utf-8"))
    if body.get("stream"):
        chunks = [
            b'data: {"id":"cmpl-1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{"role":"assistant","content":"hi"},"finish_reason":null}]}\n\n',
            b'data: {"id":"cmpl-1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":2,"total_tokens":12}}\n\n',
            b"data: [DONE]\n\n",
        ]
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_ChunkedAsyncStream(chunks))
    return httpx.Response(200, json={"id": "cmpl-1", "object": "chat.completion", "model": "gpt-4o", "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}})


def test_v1_models_auth_and_enabled_filtering(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    try:
        with TestClient(app) as client:
            assert ProxyAuthError("x").status_code == 401
            assert client.get("/v1/models").status_code == 401
            assert client.get("/v1/models", headers={"Authorization": "Bearer wrong"}).status_code == 401
            assert client.get("/v1/models", headers={"X-Admin-Token": "admin-only"}).status_code == 401
            assert client.get("/v1/models", headers={"Authorization": f"Bearer {info['off_token']}"}).status_code == 403

            r = client.get("/v1/models", headers={"Authorization": f"Bearer {info['client_token']}"})
            assert r.status_code == 200
            data = r.json()
            assert data["object"] == "list"
            ids = [m["id"] for m in data["data"]]
            assert ids == ["gpt-4o"]
    finally:
        reset_bridge_pool()


def test_auth_schemes_openai_anthropic_gemini_header_and_query(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            assert client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {tok}"}, json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]}).status_code == 200
            assert client.post("/v1/messages", headers={"x-api-key": tok}, json={"model": "gpt-4o", "max_tokens": 32, "messages": [{"role": "user", "content": "hi"}]}).status_code == 200
            assert client.post("/v1beta/models/gpt-4o:generateContent", headers={"x-goog-api-key": tok}, json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}).status_code == 200
            assert client.post(f"/v1beta/models/gpt-4o:generateContent?key={tok}", json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}).status_code == 200

        with read_transaction(db_path) as rx:
            items = query_request_logs(rx, page=1, page_size=20)["items"]
        assert len(items) == 4
        assert all(tok not in json.dumps(it) for it in items)
    finally:
        reset_bridge_pool()


def test_invalid_json_non_object_and_oversized_body(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            r_bad = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {tok}", "content-type": "application/json"}, content=b"{bad")
            assert r_bad.status_code == 400 and r_bad.json()["error"]["code"] == "invalid_json"
            r_arr = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {tok}"}, json=[1, 2])
            assert r_arr.status_code == 400 and r_arr.json()["error"]["code"] == "invalid_json"

            monkeypatch.setenv("NH_ROUTER_MAX_BODY_BYTES", "32")
            r_big = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {tok}"}, json={"model": "gpt-4o", "messages": [{"role": "user", "content": "x" * 100}]})
            assert r_big.status_code == 413 and r_big.json()["error"]["code"] == "payload_too_large"
    finally:
        reset_bridge_pool()


def test_4x4_non_stream_and_rc08_bridge_and_sse_request_logged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _, hub, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        async def _run() -> list[tuple[str, dict[str, Any]]]:
            agen = hub.stream_events({})
            await anext(agen)

            def _calls() -> None:
                with TestClient(app) as client:
                    for ep, hdrs, payload in (
                        ("/v1/chat/completions", {"Authorization": f"Bearer {tok}"}, {"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]}),
                        ("/v1/messages", {"x-api-key": tok}, {"model": "gpt-4o", "max_tokens": 32, "messages": [{"role": "user", "content": "hi"}]}),
                        ("/v1/responses", {"Authorization": f"Bearer {tok}"}, {"model": "gpt-4o", "input": "hi"}),
                        ("/v1beta/models/gpt-4o:generateContent", {"x-goog-api-key": tok}, {"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}),
                    ):
                        r = client.post(ep, headers=hdrs, json=payload)
                        assert r.status_code == 200, f"{ep} -> {r.text}"
                        assert r.headers.get("x-request-id", "").startswith("req-")

                    r_dis = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {info['off_token']}"}, json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]})
                    assert r_dis.status_code == 403

                    r_un = client.post("/v1/chat/completions", headers={"Authorization": f"Bearer {tok}"}, json={"model": "gpt-4o", "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "https://img.example/a.png"}}]}]})
                    assert r_un.status_code == 422

            await asyncio.to_thread(_calls)
            evs = []
            for _ in range(6):
                raw = (await asyncio.wait_for(anext(agen), timeout=3.0)).decode("utf-8")
                ev = raw.splitlines()[0].removeprefix("event: ").strip()
                data = json.loads(raw.splitlines()[1].removeprefix("data: "))
                evs.append((ev, data))
            await agen.aclose()
            return evs

        events = asyncio.run(_run())
        assert all(ev == "request_logged" for ev, _ in events)
        assert [d["status_code"] for _, d in events] == [200, 200, 200, 200, 403, 422]
        assert events[4][1]["outcome_category"] == "client_disabled"
        assert events[5][1]["outcome_category"] == "unassigned_type"
        with read_transaction(db_path) as rx:
            assert query_request_logs(rx)["total"] == 6
    finally:
        reset_bridge_pool()


def test_streaming_sse_all_protocols_and_disconnect_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            for ep, hdrs, payload in (
                ("/v1/chat/completions", {"Authorization": f"Bearer {tok}"}, {"model": "gpt-4o", "stream": True, "messages": [{"role": "user", "content": "hi"}]}),
                ("/v1/messages", {"x-api-key": tok}, {"model": "gpt-4o", "max_tokens": 32, "stream": True, "messages": [{"role": "user", "content": "hi"}]}),
                ("/v1/responses", {"Authorization": f"Bearer {tok}"}, {"model": "gpt-4o", "stream": True, "input": "hi"}),
                ("/v1beta/models/gpt-4o:streamGenerateContent?alt=sse", {"x-goog-api-key": tok}, {"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}),
            ):
                r = client.post(ep, headers=hdrs, json=payload)
                assert r.status_code == 200, f"{ep} -> {r.text}"
                assert r.headers["content-type"].startswith("text/event-stream")
                assert r.headers["cache-control"] == "no-cache"
                assert r.headers["x-accel-buffering"] == "no"
                assert r.headers.get("x-request-id", "").startswith("req-")
                assert "data:" in r.text

        # Mid-stream ASGI client disconnect must close OpenUpstreamStream and release semaphore
        async def _disconnect_mid_stream() -> None:
            body_bytes = json.dumps({"model": "gpt-4o", "stream": True, "messages": [{"role": "user", "content": "hi"}]}).encode("utf-8")
            sent_req, disconnected = False, False
            recv_chunks: list[bytes] = []
            scope = {
                "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                "path": "/v1/chat/completions", "raw_path": b"/v1/chat/completions", "query_string": b"",
                "headers": [(b"authorization", f"Bearer {tok}".encode("utf-8")), (b"content-type", b"application/json")],
                "client": ("127.0.0.1", 50001), "server": ("127.0.0.1", 8000), "app": app,
            }

            async def receive() -> dict[str, Any]:
                nonlocal sent_req, disconnected
                if not sent_req:
                    sent_req = True
                    return {"type": "http.request", "body": body_bytes, "more_body": False}
                while not disconnected:
                    await asyncio.sleep(0.01)
                return {"type": "http.disconnect"}

            async def send(msg: dict[str, Any]) -> None:
                nonlocal disconnected
                if msg["type"] == "http.response.body" and msg.get("body"):
                    recv_chunks.append(msg["body"])
                    disconnected = True

            await asyncio.wait_for(app(scope, receive, send), timeout=3.0)
            assert len(recv_chunks) >= 1

        asyncio.run(_disconnect_mid_stream())
        assert get_active_stream_count() == 0
        with read_transaction(db_path) as rx:
            assert query_request_logs(rx)["total"] == 5
    finally:
        reset_bridge_pool()


def test_media_endpoints_images_and_videos_passthrough(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            r_img = client.post("/v1/images/generations", headers={"Authorization": f"Bearer {tok}"}, json={"model": "gpt-4o", "prompt": "a cat"})
            assert r_img.status_code == 200 and r_img.json()["data"][0]["url"] == "https://img.example/1.png"
            r_vid = client.post("/v1/videos/generations", headers={"Authorization": f"Bearer {tok}"}, json={"model": "gpt-4o", "prompt": "a wave"})
            assert r_vid.status_code == 200 and r_vid.json()["id"] == "vid-1"
        with read_transaction(db_path) as rx:
            logs = query_request_logs(rx)["items"]
        assert {it["request_type"] for it in logs} == {"IMAGE", "VIDEO"}
    finally:
        reset_bridge_pool()


def test_client_4xx_stateless_guard_no_failover(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def _boom(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _boom)
    try:
        with TestClient(app) as client:
            r = client.post("/v1/responses", headers={"Authorization": f"Bearer {info['client_token']}"}, json={"model": "gpt-4o", "previous_response_id": "resp_prev_1", "input": "hi"})
        assert r.status_code == 400
        assert called is False
    finally:
        reset_bridge_pool()


class _SlowDisconnectStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks
        self.closed = False

    async def __aiter__(self):
        for idx, c in enumerate(self._chunks):
            if idx > 0:
                await asyncio.sleep(0.05)
            yield c

    async def aclose(self) -> None:
        await asyncio.sleep(0)
        self.closed = True


def test_mid_stream_asgi_disconnect_with_async_aclose_shields_cleanup_and_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slow_stream = _SlowDisconnectStream(
        [
            b'data: {"id":"cmpl-1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{"role":"assistant","content":"hi"},"finish_reason":null}]}\n\n',
            b'data: {"id":"cmpl-1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{"content":" there"},"finish_reason":"stop"}]}\n\n',
            b"data: [DONE]\n\n",
        ]
    )

    def _slow_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=slow_stream)

    app, db_path, _, hub, info = _seed_proxy_app(tmp_path, monkeypatch, _slow_handler)
    tok = info["client_token"]
    try:
        async def _run() -> dict[str, Any]:
            agen = hub.stream_events({})
            await anext(agen)  # connected

            body_bytes = json.dumps({"model": "gpt-4o", "stream": True, "messages": [{"role": "user", "content": "hi"}]}).encode("utf-8")
            sent_req, disconnected = False, False
            recv_chunks: list[bytes] = []
            scope = {
                "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                "path": "/v1/chat/completions", "raw_path": b"/v1/chat/completions", "query_string": b"",
                "headers": [(b"authorization", f"Bearer {tok}".encode("utf-8")), (b"content-type", b"application/json")],
                "client": ("127.0.0.1", 50001), "server": ("127.0.0.1", 8000), "app": app,
            }

            async def receive() -> dict[str, Any]:
                nonlocal sent_req
                if not sent_req:
                    sent_req = True
                    return {"type": "http.request", "body": body_bytes, "more_body": False}
                while not disconnected:
                    await asyncio.sleep(0.005)
                return {"type": "http.disconnect"}

            async def send(msg: dict[str, Any]) -> None:
                nonlocal disconnected
                if msg["type"] == "http.response.body" and msg.get("body"):
                    recv_chunks.append(msg["body"])
                    disconnected = True

            await asyncio.wait_for(app(scope, receive, send), timeout=3.0)
            assert len(recv_chunks) >= 1

            raw_ev = (await asyncio.wait_for(anext(agen), timeout=3.0)).decode("utf-8")
            await agen.aclose()
            ev_name = raw_ev.splitlines()[0].removeprefix("event: ").strip()
            ev_data = json.loads(raw_ev.splitlines()[1].removeprefix("data: "))
            return {"ev_name": ev_name, "ev_data": ev_data}

        res = asyncio.run(_run())
        assert slow_stream.closed is True
        assert get_active_stream_count() == 0
        assert res["ev_name"] == "request_logged"
        assert res["ev_data"]["outcome_category"] == "final_error"
        assert res["ev_data"]["status_code"] == 499

        from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle

        with read_transaction(db_path) as rx:
            items = query_request_logs(rx, page=1, page_size=10)["items"]
            bnd = get_request_diagnostics_bundle(rx, items[0]["request_id"])
        assert len(items) == 1
        assert items[0]["outcome_category"] == "final_error"
        assert items[0]["status_code"] == 499
        assert bnd is not None and bnd["request"]["final_error_class"] == "client_disconnected"
    finally:
        reset_bridge_pool()


def test_gemini_urlencoded_colon_and_models_prefix_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _oa_ok_handler)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            r1 = client.post(
                "/v1beta/models/gpt-4o%3Alatest:generateContent",
                headers={"x-goog-api-key": tok},
                json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
            )
            assert r1.status_code == 200, r1.text

            r2 = client.post(
                "/v1beta/models/gpt-4o%3Alatest:streamGenerateContent?alt=sse",
                headers={"x-goog-api-key": tok},
                json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
            )
            assert r2.status_code == 200, r2.text
            assert r2.headers["content-type"].startswith("text/event-stream")
            assert "data:" in r2.text

            r3 = client.post(
                "/v1beta/models/models%2Fgpt-4o:generateContent",
                headers={"x-goog-api-key": tok},
                json={"contents": [{"role": "user", "parts": [{"text": "hi"}]}]},
            )
            assert r3.status_code == 200, r3.text

        with read_transaction(db_path) as rx:
            assert query_request_logs(rx, page=1, page_size=10)["total"] == 3
    finally:
        reset_bridge_pool()


def test_http_ingress_preserves_multivalue_mock_headers_and_strips_when_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_upstream_headers: list[dict[str, str]] = []

    def _recording_handler(request: httpx.Request) -> httpx.Response:
        seen_upstream_headers.append({k.lower(): v for k, v in request.headers.items()})
        return _oa_ok_handler(request)

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _recording_handler)
    tok = info["client_token"]
    payload = {"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]}
    try:
        async def _run() -> None:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "1")
                r_mixed = await client.post(
                    "/v1/chat/completions",
                    headers=[("Authorization", f"Bearer {tok}"), ("x-mock-org", "org-a"), ("X-Mock-Org", "org-b")],
                    json=payload,
                )
                assert r_mixed.status_code == 400, r_mixed.text
                assert r_mixed.json()["error"]["code"] == "invalid_header"

                r_same_case = await client.post(
                    "/v1/chat/completions",
                    headers=[("Authorization", f"Bearer {tok}"), ("x-mock-org", "org-a"), ("x-mock-org", "org-b")],
                    json=payload,
                )
                assert r_same_case.status_code == 400, r_same_case.text
                assert r_same_case.json()["error"]["code"] == "invalid_header"

                r_media = await client.post(
                    "/v1/images/generations",
                    headers=[("Authorization", f"Bearer {tok}"), ("x-mock-scenario", "s1"), ("x-mock-scenario", "s2")],
                    json={"model": "gpt-4o", "prompt": "a cat"},
                )
                assert r_media.status_code == 400, r_media.text
                assert r_media.json()["error"]["code"] == "invalid_header"
                assert seen_upstream_headers == []

                monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "0")
                r_off = await client.post(
                    "/v1/chat/completions",
                    headers=[
                        ("Authorization", f"Bearer {tok}"),
                        ("x-mock-org", "org-a"),
                        ("X-Mock-Org", "org-b"),
                        ("x-mock-scenario", "s1"),
                    ],
                    json=payload,
                )
                assert r_off.status_code == 200, r_off.text
                assert len(seen_upstream_headers) == 1
                assert "x-mock-org" not in seen_upstream_headers[0]
                assert "x-mock-scenario" not in seen_upstream_headers[0]

        asyncio.run(_run())
    finally:
        reset_bridge_pool()


def test_proxy_rejects_nan_infinity_and_normalizes_upstream_x_request_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _up_with_req_id(request: httpx.Request) -> httpx.Response:
        resp = _oa_ok_handler(request)
        resp.headers["X-Request-Id"] = "up-foreign-id"
        return resp

    app, db_path, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, _up_with_req_id)
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            for bad_body in (
                b'{"model":"gpt-4o","temperature":NaN,"messages":[{"role":"user","content":"hi"}]}',
                b'{"model":"gpt-4o","max_tokens":Infinity,"messages":[{"role":"user","content":"hi"}]}',
            ):
                r_bad = client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": f"Bearer {tok}", "content-type": "application/json"},
                    content=bad_body,
                )
                assert r_bad.status_code == 400 and r_bad.json()["error"]["code"] == "invalid_json"

            r_ok = client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {tok}"},
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_ok.status_code == 200
            x_req_ids = [v for k, v in r_ok.headers.raw if k.lower() == b"x-request-id"]
            assert len(x_req_ids) == 1 and x_req_ids[0].startswith(b"req-")
            assert r_ok.headers.get("x-trace-id", "").startswith("trc-")

            r_trc = client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {tok}", "X-Trace-Id": "trace-client-xyz1"},
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_trc.status_code == 200 and r_trc.headers.get("x-trace-id") == "trace-client-xyz1"

        from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events

        with read_transaction(db_path) as rx:
            rejs = query_diagnostic_events(rx, event_code="NH_HTTP_INVALID_JSON")
        assert rejs["total"] == 2 and all(tok not in str(it) for it in rejs["items"])
    finally:
        reset_bridge_pool()


@pytest.mark.parametrize('activation', ['policy', 'provider', 'live'])
@pytest.mark.parametrize('stream_mode', ['openai', 'gemini'])
def test_buffered_proxy_disconnect_before_headers_closes_upstream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, activation: str, stream_mode: str,
) -> None:
    monkeypatch.setenv("NH_STREAM_RECOVERY_POLICIES",
        '[{"name":"offline-disconnect","client_ids":["cli-cc"]}]' if activation == 'policy' else '[]')
    state: dict[str, Any] = {"calls": 0, "closed": False}

    class BlockingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            state["started"].set()
            yield b'data: {"id":"a","choices":[{"delta":{"content":"private"},"index":0}]}\n\n'
            await asyncio.Event().wait()

        async def aclose(self):
            state["closed"] = True

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=BlockingStream())

    app, db_path, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, handler)
    if activation == 'provider':
        from app.atoms.L1_persistence.repo_catalog_providers import update_provider
        with transaction(db_path) as tx:
            update_provider(tx, 'prov-oa', {'extra': {'buffered_stream_recovery': True}})
        store.refresh_snapshot_from_db(db_path, force=True)

    async def run():
        state["started"] = asyncio.Event()
        if stream_mode == 'gemini':
            payload = json.dumps({"contents": [{"role": "user", "parts": [{"text": "hi"}]}]}).encode()
            path = "/v1beta/models/gpt-4o:streamGenerateContent"
        else:
            payload = json.dumps({"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}], "stream": True}).encode()
            path = "/v1/chat/completions"
        sent, body_sent = [], False

        async def receive():
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": payload, "more_body": False}
            await state["started"].wait()
            return {"type": "http.disconnect"}

        async def send(message):
            sent.append(message)

        scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"},
                 "method": "POST", "scheme": "http", "http_version": "1.1", "path": path,
                 "raw_path": path.encode(), "root_path": "", "query_string": b"",
                 "server": ("offline", 80), "client": ("127.0.0.1", 1),
                 "headers": [(b"content-type", b"application/json"),
                             (b"authorization", f"Bearer {info['client_token']}".encode())]}
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(app(scope, receive, send), timeout=5)
        assert sent == [] and state["closed"] and state["calls"] == 1
        assert get_active_stream_count() == 0

    try:
        asyncio.run(run())
    finally:
        reset_bridge_pool()


def test_m7_r2_proxy_maps_sqlite_503_and_masks_unexpected_500(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L1_persistence.sqlite_tx import SqliteTxError
    from app.atoms.L4b_http import http_proxy as hp_pkg

    app, _, _, _, info = _seed_proxy_app(tmp_path, monkeypatch, lambda req: httpx.Response(200, json={"ok": True}))
    tok = info["client_token"]
    try:
        with TestClient(app) as client:
            monkeypatch.setattr(
                hp_pkg.atom,
                "bridge_proxy_request",
                lambda *a, **kw: (_ for _ in ()).throw(SqliteTxError("database is locked")),
            )
            r_503 = client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {tok}"},
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_503.status_code == 503

            monkeypatch.setattr(
                hp_pkg.atom,
                "bridge_proxy_request",
                lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("secret internal path /var/secrets")),
            )
            r_500 = client.post(
                "/v1/chat/completions",
                headers={"Authorization": f"Bearer {tok}"},
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_500.status_code == 500
            assert r_500.json()["error"]["message"] == "Internal server error"
            assert "/var/secrets" not in r_500.text
    finally:
        reset_bridge_pool()
