"""Client route policies across drafts, simulation, model discovery and real HTTP dispatch."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import create_client
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.draft_ops_engine import apply_draft_op, create_draft, delete_template
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L2_domain.routing_selector import simulate
from app.atoms.L3_protocol_bridge.bridge_client_pool import reset_bridge_pool
from tests.atoms.test_L4b_http_proxy import _oa_ok_handler, _seed_proxy_app

ADMIN = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
NIGHT = datetime(2026, 12, 17, 17, tzinfo=timezone.utc).timestamp()
DAY = datetime(2026, 12, 17, 6, tzinfo=timezone.utc).timestamp()


def _setup(tmp_path, monkeypatch, handler=_oa_ok_handler):
    app, db, store, _, info = _seed_proxy_app(tmp_path, monkeypatch, handler)
    with transaction(db) as conn:
        conn.execute("INSERT INTO templates (id,name,sort_order,created_at,updated_at) VALUES ('alt','Alternate',1,1,1)")
        conn.execute("INSERT INTO template_legs (template_id,leg_id,position) VALUES ('alt','leg-oa-dup',0),('alt','leg-oa-1',1)")
        conn.execute("UPDATE legs SET model_id='other-model' WHERE id='leg-oa-1'")
        other = create_client(conn, {"id": "other", "name": "Other", "template_id": "tpl-main"})
        info["other_token"] = other["token"]
    store.refresh_snapshot_from_db(db, force=True)
    return app, db, store, info


def _stage(db, *, alias="gpt-4o", enabled=True):
    draft = create_draft(db, ADMIN)
    policies = [
        {"template_id": "alt", "model_aliases": [alias], "enabled": enabled},
        {"template_id": "alt", "time_windows": [{"start_hour": 22, "end_hour": 6, "tz_offset": 7}]},
    ]
    apply_draft_op(db, ADMIN, draft["draft_id"], "set_route_policy", {
        "client_id": "cli-cc", "request_type": "TEXT_TOOL", "policies": policies,
    })
    return draft


def test_draft_simulation_uses_policy_without_changing_live_and_guards_template_delete(tmp_path, monkeypatch):
    _, db, _, _ = _setup(tmp_path, monkeypatch)
    try:
        draft = _stage(db)
        did = draft["draft_id"]
        with read_transaction(db) as conn:
            assert simulate(conn, client_id="cli-cc", at_utc=NIGHT).template_id == "tpl-main"
            assert simulate(conn, draft_id=did, client_id="cli-cc", at_utc=NIGHT).template_id == "alt"
            assert simulate(conn, draft_id=did, client_id="cli-cc", at_utc=DAY).template_id == "tpl-main"
        with pytest.raises(RoutingConflictError, match="policy"):
            delete_template(db, ADMIN, did, template_id="alt")
        apply_draft_op(db, ADMIN, did, "set_route_policy", {
            "client_id": "cli-cc", "request_type": "TEXT_TOOL", "policies": [],
        })
        delete_template(db, ADMIN, did, template_id="alt")
    finally:
        reset_bridge_pool()


def test_commit_discovery_and_alias_dispatch_preserve_chain_order_and_real_model(tmp_path, monkeypatch):
    observed = []

    def handler(request):
        if request.method == "GET":
            return _oa_ok_handler(request)
        observed.append((request.headers.get("authorization"), json.loads(request.content)))
        return _oa_ok_handler(request)

    app, db, store, info = _setup(tmp_path, monkeypatch, handler)
    try:
        draft = _stage(db, alias="other-model")
        commit_draft(db, ADMIN, draft["draft_id"], base_version=draft["base_version"], publish_ram=False)
        store.refresh_snapshot_from_db(db, force=True)
        headers = {"Authorization": f"Bearer {info['client_token']}"}
        with TestClient(app) as client:
            models = client.get("/v1/models", headers=headers).json()["data"]
            assert sum(m["id"] == "other-model" for m in models) == 1
            for endpoint, payload in (
                ("/v1/chat/completions", {"model": "other-model", "messages": [{"role": "user", "content": "hello"}]}),
                ("/v1/messages", {"model": "other-model", "max_tokens": 16, "messages": [{"role": "user", "content": "hello"}]}),
                ("/v1/responses", {"model": "other-model", "input": "hello"}),
                ("/v1beta/models/other-model:generateContent", {"contents": [{"role": "user", "parts": [{"text": "hello"}]}]}),
            ):
                response = client.post(endpoint, headers=headers, json=payload)
                assert response.status_code == 200, response.text
        assert len(observed) == 4
        assert all(auth == "Bearer sk-up-secret-222222" for auth, _ in observed)
        assert all(body["model"] == "gpt-4o" for _, body in observed)
    finally:
        reset_bridge_pool()


def test_model_discovery_is_client_scoped_and_hides_disabled_rules(tmp_path, monkeypatch):
    app, db, store, info = _setup(tmp_path, monkeypatch)
    try:
        draft = _stage(db, alias="route-night")
        commit_draft(db, ADMIN, draft["draft_id"], base_version=draft["base_version"], publish_ram=False)
        store.refresh_snapshot_from_db(db, force=True)
        with TestClient(app) as client:
            def models(token):
                response = client.get("/v1/models", headers={"Authorization": f"Bearer {token}"})
                assert response.status_code == 200
                return {m["id"] for m in response.json()["data"]}

            assert "route-night" in models(info["client_token"])
            assert "route-night" not in models(info["other_token"])
            disabled = _stage(db, alias="route-night", enabled=False)
            commit_draft(db, ADMIN, disabled["draft_id"], base_version=disabled["base_version"], publish_ram=False)
            store.refresh_snapshot_from_db(db, force=True)
            assert "route-night" not in models(info["client_token"])
    finally:
        reset_bridge_pool()
