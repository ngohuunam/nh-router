"""Unit tests for L4b_http/http_catalog_probe."""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L4b_http.http_catalog_probe import parse_probe_timeout, router


def test_parse_probe_timeout_rejects_bool_and_nonfinite() -> None:
    assert parse_probe_timeout({"timeout": 5}) == 5.0
    for bad in (True, 0, -1, float("nan"), float("inf")):
        with pytest.raises(HTTPException) as exc_info:
            parse_probe_timeout({"timeout": bad})
        assert exc_info.value.status_code == 400


def test_probe_provider_endpoint_success(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "probe_ep.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-probe-ep")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-pr",
                "name": "Prov Probe",
                "prefix": "PR",
                "base_url": "http://127.0.0.1:9998/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(tx, {"id": "leg-pr1", "provider_id": "prov-pr", "name": "Leg PR1", "model_id": "gpt-5"})
        add_leg_credential(tx, "leg-pr1", {"id": "cred-pr1", "label": "K1", "secret": "sk-probe-1234"})

    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data": [{"id": "gpt-5"}]})),
        reset_sidecar=True,
    )
    try:
        app = FastAPI()
        app.state.db_path = db_file
        app.include_router(router)
        client = TestClient(app)
        res = client.post(
            "/api/providers/prov-pr/probe",
            json={"timeout": 2.0},
            headers={"Origin": "http://127.0.0.1:8000"},
        )
        assert res.status_code == 200
        assert res.json()["ok"] is True
        assert res.json()["models"] == ["gpt-5"]
    finally:
        reset_bridge_pool(reset_sidecar=True)
