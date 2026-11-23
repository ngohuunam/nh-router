"""Unit tests for L4b_http/http_catalog_legs."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_catalog_legs import non_empty_patch, router


def test_non_empty_patch_rejects_empty() -> None:
    assert non_empty_patch({"name": "x"}) == {"name": "x"}
    with pytest.raises(HTTPException) as exc_info:
        non_empty_patch({})
    assert exc_info.value.status_code == 400


def test_catalog_legs_create_patch_and_delete(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "legs_ep.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-legs-ep")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-lg",
                "name": "Prov LG",
                "prefix": "LG",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)

    r_add = client.post(
        "/api/legs",
        json={"id": "leg-lg1", "provider_id": "prov-lg", "model_id": "gpt-5", "max_context": 128000},
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_add.status_code == 200
    assert r_add.json()["id"] == "leg-lg1"

    r_patch = client.patch(
        "/api/legs/leg-lg1",
        json={"max_context": 64000},
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["allow_context_up_to"] <= 64000

    r_del = client.delete("/api/legs/leg-lg1", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True


def test_m7_r2_catalog_legs_reject_invalid_time_windows_and_error_script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "legs_r2.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-legs-r2")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-lg2",
                "name": "Prov LG2",
                "prefix": "L2",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)
    hdr = {"Origin": "http://127.0.0.1:8000"}

    r_bad_tw = client.post(
        "/api/legs",
        headers=hdr,
        json={
            "id": "L2-1",
            "provider_id": "prov-lg2",
            "model_id": "gpt-5",
            "time_windows": [{"days": [0], "start_hour": 10, "end_hour": 20}, {"days": [0], "start_hour": 15, "end_hour": 22}],
        },
    )
    assert r_bad_tw.status_code == 400

    r_bad_es = client.post(
        "/api/legs",
        headers=hdr,
        json={"id": "L2-2", "provider_id": "prov-lg2", "model_id": "gpt-5", "error_script": {"bogus_key": []}},
    )
    assert r_bad_es.status_code == 400

    r_ok = client.post("/api/legs", headers=hdr, json={"id": "L2-3", "provider_id": "prov-lg2", "model_id": "gpt-5"})
    assert r_ok.status_code == 200
    assert client.patch("/api/legs/L2-3", headers=hdr, json={"time_windows": [{"start_hour": 99}]}).status_code == 400
    assert client.patch("/api/legs/L2-3", headers=hdr, json={"error_script": {"bogus": []}}).status_code == 400

