"""Discovery crosses HTTP auth, the real Client catalog, and mocked upstream HTTP."""
from __future__ import annotations

import importlib
from dataclasses import replace

import anyio
import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential, create_client, create_leg, create_provider,
)
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from app.atoms.L4b_http.http_cloudcode_proxy import router as gemini_router
from tests.atoms.test_L4b_http_proxy import _seed_proxy_app

PATHS = ("/v1/models", "/v1beta/models", "/v1beta/models/")
catalog = importlib.import_module("app.atoms.L3_protocol_bridge.client_model_catalog.atom")


@pytest.fixture
def discovery(tmp_path, monkeypatch):
    state = {"calls": [], "failure": None, "failed_keys": {"222222"}, "active": set(), "closed": []}

    async def upstream(request):
        assert request.method == "GET" and not request.content
        if request.url.port == 9300:
            assert request.url.path == "/v1/models"
            secret = request.headers["authorization"]
            assert secret in ("Bearer sk-up-secret-111111", "Bearer sk-up-secret-222222")
            assert "key" not in request.url.params
            state["calls"].append((9300, secret))
            state["active"].add(secret)
            try:
                if secret[-6:] in state["failed_keys"]:
                    if state["failure"] == "status":
                        return httpx.Response(503, json={"error": {"message": "private fixture-url?key=private-fixture-secret"}})
                    if state["failure"] == "network":
                        raise httpx.ConnectError("private-fixture-secret", request=request)
                    if state["failure"] == "parse":
                        return httpx.Response(200, content=b"invalid-json private-fixture-secret")
                    if state["failure"] == "read-timeout":
                        raise httpx.ReadTimeout("private-fixture-secret", request=request)
                    if state["failure"] == "deadline":
                        await anyio.sleep_forever()
                model = "upstream-a" if secret.endswith("111111") else "upstream-b"
                return httpx.Response(200, json={"object": "list", "data": [
                    {"id": "shared"}, {"id": model}, {"id": "shared"},
                ]})
            finally:
                state["active"].remove(secret)
                state["closed"].append((9300, secret))
        assert request.url.port == 9302 and request.url.path == "/v1beta/models"
        assert request.headers["x-goog-api-key"] == "fixture-other-upstream"
        assert "authorization" not in request.headers
        state["calls"].append((9302, "fixture-other-upstream"))
        return httpx.Response(200, json={"models": [{"name": "models/other-client-only"}]})

    app, db, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, upstream)
    app.include_router(gemini_router)
    with transaction(db) as tx:
        tx.execute("INSERT INTO template_legs (template_id,leg_id,position) VALUES ('tpl-main','leg-oa-dup',1)")
        create_provider(tx, {"id": "other-provider", "name": "Other", "prefix": "G", "protocol": "gemini_v1beta", "base_url": "http://127.0.0.1:9302/v1beta", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(tx, {"id": "other-leg", "provider_id": "other-provider", "name": "Other leg", "model_id": "configured-only-other"})
        add_leg_credential(tx, "other-leg", {"secret": "fixture-other-upstream", "label": "Other"})
        tx.execute("INSERT INTO templates (id,name,sort_order,created_at,updated_at) VALUES ('other-route','Other Route',1,1,1)")
        tx.execute("INSERT INTO template_legs (template_id,leg_id,position) VALUES ('other-route','other-leg',0)")
        other = create_client(tx, {"name": "Other Client", "text_tool_template": "other-route", "token": "fixture-other-client-token"})
        info["other_token"] = other["token"]
    store.refresh_snapshot_from_db(db, force=True)
    state["store"] = store
    try:
        with TestClient(app) as client:
            yield client, info, state
    finally:
        reset_bridge_pool()


def _models(response, path):
    assert response.status_code == 200, response.text
    body = response.json()
    if path == "/v1/models":
        assert body["object"] == "list"
        for item in body["data"]:
            assert item == {"id": item["id"], "object": "model", "created": 0, "owned_by": "nh-router"}
        return [item["id"] for item in body["data"]]
    for item in body["models"]:
        assert item["supportedGenerationMethods"] == ["generateContent", "streamGenerateContent", "countTokens"]
    return [item["name"].removeprefix("models/") for item in body["models"]]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("transport", ["bearer", "x-api-key", "x-goog-api-key", "query"])
def test_client_union_deduplication_and_isolation_through_actual_catalog(discovery, path, transport):
    client, info, state = discovery

    def fetch(token):
        if transport == "query":
            return client.get(path, params={"key": token})
        header, value = ("Authorization", f"Bearer {token}") if transport == "bearer" else (transport, token)
        return client.get(path, headers={header: value})

    assert _models(fetch(info["client_token"]), path) == ["shared", "upstream-a", "upstream-b"]
    assert state["calls"] == [(9300, "Bearer sk-up-secret-111111"), (9300, "Bearer sk-up-secret-222222")]
    state["calls"].clear()
    assert _models(fetch(info["other_token"]), path) == ["other-client-only"]
    assert state["calls"] == [(9302, "fixture-other-upstream")]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("auth", ["missing", "invalid", "admin-only", "disabled"])
def test_auth_failures_never_call_upstream(discovery, path, auth):
    client, info, state = discovery
    headers = {
        "missing": {}, "invalid": {"Authorization": "Bearer wrong"},
        "admin-only": {"X-Admin-Token": "fixture-admin"},
        "disabled": {"Authorization": f"Bearer {info['off_token']}"},
    }[auth]
    response = client.get(path, headers=headers)
    assert response.status_code == (403 if auth == "disabled" else 401)
    assert state["calls"] == []


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("failure", ["status", "network", "parse", "read-timeout", "deadline"])
@pytest.mark.parametrize(("failed_keys", "has_alias", "expected"), [
    (("111111",), False, ["shared", "upstream-b"]),
    (("222222",), False, ["shared", "upstream-a"]),
    (("111111", "222222"), False, []),
    (("111111", "222222"), True, ["client-alias"]),
], ids=["failed-first", "failed-last", "all-failed-empty", "all-failed-alias"])
def test_source_failures_return_best_effort_catalog_without_private_details(
    discovery, monkeypatch, path, failure, failed_keys, has_alias, expected, caplog,
):
    client, info, state = discovery
    state["failure"] = failure
    state["failed_keys"] = set(failed_keys)
    if has_alias:
        store = state["store"]
        snapshot = store.get_current_snapshot()
        client_id = next(
            cid for (cid, kind), tid in snapshot.assignments.items()
            if kind == "TEXT_TOOL" and tid == "tpl-main" and snapshot.clients_by_id[cid].enabled
        )
        snapshot = replace(snapshot, route_policies={
            **snapshot.route_policies,
            client_id: {"TEXT_TOOL": (
                {"template_id": "tpl-main", "model_aliases": ["client-alias"]},
            )},
        })
        monkeypatch.setattr(store, "get_current_snapshot", lambda: snapshot)
    if failure == "deadline":
        monkeypatch.setattr(catalog, "MAX_LISTING_TIMEOUT_S", 0.1)
    response = client.get(path, headers={"Authorization": f"Bearer {info['client_token']}"})
    assert _models(response, path) == expected
    assert state["calls"] == [(9300, "Bearer sk-up-secret-111111"), (9300, "Bearer sk-up-secret-222222")]
    assert sorted(state["closed"]) == sorted(state["calls"])
    assert state["active"] == set()
    assert all(private not in response.text + caplog.text for private in (
        "private-fixture", "fixture-url", "sk-up-secret-111111", "sk-up-secret-222222",
        "fixture-other-upstream", info["client_token"], info["other_token"],
    ))
