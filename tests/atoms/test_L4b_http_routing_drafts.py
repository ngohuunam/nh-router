"""Unit tests for L4b_http/http_routing_drafts."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_routing_drafts import router


def test_routing_drafts_create_op_validate_diff_and_discard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = tmp_path / "drafts_ep.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-drafts-ep")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)
    hdrs = {"Origin": "http://127.0.0.1:8000"}

    r_cr = client.post("/api/routing/drafts", json={}, headers=hdrs)
    assert r_cr.status_code == 200
    did = r_cr.json()["draft_id"]

    r_op = client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "create_template", "args": {"template_id": "tpl-dr1", "name": "DR1"}},
        headers=hdrs,
    )
    assert r_op.status_code == 200

    r_val = client.post(f"/api/routing/drafts/{did}/validate", headers=hdrs)
    assert r_val.status_code == 200

    r_diff = client.get(f"/api/routing/drafts/{did}/diff", headers=hdrs)
    assert r_diff.status_code == 200
    assert r_diff.json()["draft_id"] == did

    r_del = client.delete(f"/api/routing/drafts/{did}", headers=hdrs)
    assert r_del.status_code == 200


def test_routing_drafts_simulate_and_commit(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "drafts_commit.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-drafts-commit")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-dr",
                "name": "Prov DR",
                "prefix": "DR",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(tx, {"id": "leg-dr1", "provider_id": "prov-dr", "name": "Leg DR1", "model_id": "gpt-5"})
        add_leg_credential(tx, "leg-dr1", {"id": "cred-dr1", "label": "K1", "secret": "sk-dr-1234"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)
    hdrs = {"Origin": "http://127.0.0.1:8000"}

    cr = client.post("/api/routing/drafts", json={}, headers=hdrs).json()
    did, bv = cr["draft_id"], cr["base_version"]
    client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "create_template", "args": {"template_id": "tpl-dr2", "name": "DR2"}},
        headers=hdrs,
    )
    client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "add_leg", "args": {"template_id": "tpl-dr2", "leg_id": "leg-dr1"}},
        headers=hdrs,
    )
    r_sim = client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"template_id": "tpl-dr2", "request_type": "TEXT_TOOL"},
        headers=hdrs,
    )
    assert r_sim.status_code == 200
    assert r_sim.json()["final_status"] == 200

    r_com = client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": bv, "summary": "Add tpl-dr2"},
        headers=hdrs,
    )
    assert r_com.status_code == 200
    assert r_com.json()["version"] == bv + 1
