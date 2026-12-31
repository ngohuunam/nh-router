"""Inspector model changes must reach diff, preview, commit, wire and undo."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L2_domain.routing_overlay_view import build_live_routing_view
from app.atoms.L2_domain.model_check_plan import plan_model_check
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from app.atoms.L4b_http.http_routing import router
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app


@pytest.fixture
def studio(tmp_path, monkeypatch):
    observed = []

    def handler(request):
        if request.method == "GET":
            assert request.url.path == "/v1/models" and request.url.port == 9300
            assert request.headers["authorization"] == "Bearer sk-up-secret-111111"
            return httpx.Response(200, json={"object": "list", "data": [
                {"id": model, "object": "model"} for model in ("gpt-4o", "provider-new-model")
            ]})
        observed.append(json.loads(request.content))
        return _oa_ok_handler(request)

    app, db, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, handler)
    app.include_router(router)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        control = {"Origin": "http://127.0.0.1:8000"}
        draft = client.post("/api/routing/drafts", json={}, headers=control).json()
        path = f"/api/routing/drafts/{draft['draft_id']}"
        op = client.post(f"{path}/ops", headers=control, json={
            "tool": "set_attribute", "args": {"leg_id": "leg-oa-1", "attr": "model_id", "value": "provider-new-model"},
        })
        assert op.status_code == 200, op.text
        try:
            yield client, db, store, info, control, draft, path, observed
        finally:
            reset_bridge_pool()


def test_model_only_change_has_diff_and_preview_without_mutating_live(studio):
    client, db, store, _, control, draft, path, _ = studio
    diff = client.get(f"{path}/diff", headers=control).json()
    assert diff["changes_count"] == 1
    assert "model_id" in diff["summary"]
    assert "gpt-4o" in diff["summary"] and "provider-new-model" in diff["summary"]
    assert diff["affected_templates"] == ["tpl-main"]
    assert "cli-cc" in diff["affected_clients"]
    with read_transaction(db) as conn:
        assert get_leg(conn, "leg-oa-1")["model_id"] == "gpt-4o"
        preview = build_live_routing_view(conn, draft_id=draft["draft_id"])
        assert preview["legs_by_id"]["leg-oa-1"]["model_id"] == "provider-new-model"


def test_model_check_plan_freezes_draft_target_without_committing(studio):
    client, db, _, _, control, draft, _, _ = studio
    revision = int(draft.get("draft_revision", 0))
    with read_transaction(db) as conn:
        live = build_live_routing_view(conn)
        staged = build_live_routing_view(conn, draft_id=draft["draft_id"])
        live_plan = plan_model_check(
            live, scope="leg_model", target_id="leg-oa-1", source="live", revision=live.get("version", 0), now_ts=1,
        )
        draft_plan = plan_model_check(
            staged, scope="leg_model", target_id="leg-oa-1", source="draft", revision=revision,
            draft_id=draft["draft_id"], now_ts=1,
        )
        assert live_plan.targets[0].model_id == "gpt-4o"
        assert draft_plan.targets[0].model_id == "provider-new-model"
        assert draft_plan.targets[0].source_revision == revision
        assert draft_plan.targets[0].credential_id == live_plan.targets[0].credential_id
    assert client.get("/api/routing/state", headers=control).status_code == 200
    with read_transaction(db) as conn:
        assert get_leg(conn, "leg-oa-1")["model_id"] == "gpt-4o"


@pytest.mark.parametrize("protocol", ["openai", "anthropic", "openai_responses", "gemini"])
@pytest.mark.parametrize("stream", [False, True])
def test_http_commit_reloads_snapshot_and_changes_actual_upstream_model(studio, protocol, stream):
    client, db, _, info, control, draft, path, observed = studio
    headers = {"Authorization": f"Bearer {info['client_token']}"}
    before = client.post("/v1/chat/completions", headers=headers, json={
        "model": "client-alias", "messages": [{"role": "user", "content": "before"}],
    })
    assert before.status_code == 200, before.text
    assert observed[-1]["model"] == "gpt-4o"
    valid = client.post(f"{path}/validate", headers=control)
    assert valid.status_code == 200 and valid.json()["valid"], valid.text
    committed = client.post(f"{path}/commit", headers=control, json={"base_version": draft["base_version"]})
    assert committed.status_code == 200, committed.text
    with read_transaction(db) as conn:
        assert get_leg(conn, "leg-oa-1")["model_id"] == "provider-new-model"
    models = client.get("/v1/models", headers=headers).json()["data"]
    assert {m["id"] for m in models} == {"gpt-4o", "provider-new-model"}
    endpoint, payload = {
        "openai": ("/v1/chat/completions", {"model": "client-alias", "stream": stream,
            "messages": [{"role": "user", "content": "after"}]}),
        "anthropic": ("/v1/messages", {"model": "client-alias", "stream": stream, "max_tokens": 16,
            "messages": [{"role": "user", "content": "after"}]}),
        "openai_responses": ("/v1/responses", {"model": "client-alias", "stream": stream, "input": "after"}),
        "gemini": (f"/v1beta/models/client-alias:{'streamGenerateContent?alt=sse' if stream else 'generateContent'}",
            {"contents": [{"role": "user", "parts": [{"text": "after"}]}]}),
    }[protocol]
    response = client.post(endpoint, headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert observed[-1]["model"] == "provider-new-model"
    assert len(observed) == 2


def test_undo_restores_catalog_and_runtime_snapshot_model(studio):
    client, db, store, _, control, draft, path, _ = studio
    committed = client.post(f"{path}/commit", headers=control, json={"base_version": draft["base_version"]})
    assert committed.status_code == 200, committed.text
    undone = client.post("/api/routing/undo", headers=control, json={"target_version": draft["base_version"]})
    assert undone.status_code == 200, undone.text
    with read_transaction(db) as conn:
        assert get_leg(conn, "leg-oa-1")["model_id"] == "gpt-4o"
    assert store.get_current_snapshot().legs_by_id["leg-oa-1"].model_id == "gpt-4o"
