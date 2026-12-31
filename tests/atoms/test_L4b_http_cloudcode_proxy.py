"""Unit tests for L4b_http/http_cloudcode_proxy."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

from app.atoms.L1_persistence.repo_antigravity_settings import ensure_antigravity_client
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.cloudcode_proxy_upstream import CloudCodeUpstreamClient
from app.atoms.L3_protocol_bridge.bridge_client_pool import init_bridge_pool
from app.main import create_app


def test_http_cloudcode_and_local_gemini_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-cc-secret")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db = tmp_path / "cc.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p1", "name": "P1", "prefix": "P", "base_url": "http://127.0.0.1:9303/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "extra": {"auth_optional": True}})
        create_leg(tx, {"id": "L1", "provider_id": "p1", "name": "Qwen 4", "model_id": "qwen4", "antigravity_config": {"enabled": True, "alias": "qwen4"}})
        cli = ensure_antigravity_client(tx)
        token = cli["token"]
        tx.execute("INSERT INTO templates (id,name,sort_order,created_at,updated_at) VALUES ('cc-route','CC Route',0,1,1)")
        tx.execute("INSERT INTO template_legs (template_id,leg_id,position) VALUES ('cc-route','L1',0)")
        tx.execute("INSERT OR REPLACE INTO client_assignments (client_id,request_type,template_id) VALUES (?, 'TEXT_TOOL', 'cc-route')", (cli["id"],))

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.method == "GET" and req.url.path == "/v1/models":
            assert req.url.port == 9303 and "authorization" not in req.headers
            return httpx.Response(200, json={"object": "list", "data": [{"id": "qwen4-live"}]})
        if req.url.path == "/v1internal:fetchAvailableModels":
            return httpx.Response(200, json={"models": {}})
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(_handler)
    mock_http = httpx.AsyncClient(transport=transport)
    orig_cc = CloudCodeUpstreamClient(cloudcode_override="https://cc.mock", aicode_override="https://ai.mock")

    class _FakeCC:
        async def handle_cloudcode_request(self, **kw: object) -> object:
            return await orig_cc.handle_cloudcode_request(**kw, http_client=mock_http)  # type: ignore[arg-type]

    fastapi_app = create_app(db_path=db, ui_dist_dir=tmp_path / "missing_ui")
    with TestClient(fastapi_app) as tc:
        init_bridge_pool(transport=transport, reset_sidecar=True)
        fastapi_app.state.cloudcode_client = _FakeCC()
        r_models = tc.get("/v1beta/models", headers={"x-goog-api-key": token})
        assert r_models.status_code == 200
        assert r_models.json()["models"][0]["name"] == "models/qwen4-live"

        r_cnt = tc.post(
            "/v1beta/models/qwen4:countTokens",
            headers={"x-goog-api-key": token},
            json={"contents": [{"role": "user", "parts": [{"text": "hello world"}]}]},
        )
        assert r_cnt.status_code == 200
        assert r_cnt.json()["totalTokens"] >= 1

        r_cc = tc.post("/v1internal:fetchAvailableModels", headers={"authorization": "Bearer native"}, json={})
        assert r_cc.status_code == 200
        assert "byom/qwen4" in r_cc.json()["models"]
