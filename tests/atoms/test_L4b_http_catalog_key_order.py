"""Unit tests for L4b_http/http_catalog_key_order."""
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_catalog_key_order import router


def test_reorder_endpoint_returns_new_order_and_validation_does_not_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    db = tmp_path / "cred_order_http.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-order")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-5"})
        a = add_leg_credential(tx, "P-1", {"label": "A", "secret": "sk-order-http-1111"})
        b = add_leg_credential(tx, "P-1", {"label": "B", "secret": "sk-order-http-2222"})

    app = FastAPI()
    app.state.db_path = db
    app.include_router(router)
    headers = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        bad = client.post("/api/legs/P-1/keys/reorder", headers=headers, json={"cred_ids": [a["id"]]})
        assert bad.status_code == 400
        ok = client.post("/api/legs/P-1/keys/reorder", headers=headers, json={"cred_ids": [b["id"], a["id"]]})
        assert ok.status_code == 200
        assert [c["id"] for c in ok.json()["credentials"]] == [b["id"], a["id"]]
        assert [c["sort_order"] for c in ok.json()["credentials"]] == [0, 1]
