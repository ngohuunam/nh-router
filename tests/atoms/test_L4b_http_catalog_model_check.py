"""Unit tests for L4b_http/http_catalog_model_check."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider, get_leg
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L4b_http.http_catalog_model_check import parse_check_timeout, router


def test_parse_check_timeout_default_and_rejects_bool_and_nonfinite() -> None:
    assert parse_check_timeout({}) == 30.0
    assert parse_check_timeout({"timeout": 5}) == 5.0
    for bad in (True, 0, -1, 301, float("nan"), float("inf"), "5"):
        with pytest.raises(HTTPException) as exc_info:
            parse_check_timeout({"timeout": bad})
        assert exc_info.value.status_code == 400


def _seed(db_file: Path) -> None:
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-mc",
                "name": "Prov Model Check",
                "prefix": "MC",
                "base_url": "http://127.0.0.1:9996/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(tx, {"id": "leg-mc1", "provider_id": "prov-mc", "name": "Leg MC1", "model_id": "gpt-5"})
        add_leg_credential(tx, "leg-mc1", {"id": "cred-dead", "label": "Dead", "secret": "sk-dead-111"})
        tx.execute("UPDATE leg_credentials SET status = 'dead' WHERE id = 'cred-dead'")
        add_leg_credential(tx, "leg-mc1", {"id": "cred-live", "label": "Live key", "secret": "sk-live-222"})
        create_leg(tx, {"id": "leg-empty", "provider_id": "prov-mc", "name": "Leg empty", "model_id": "gpt-5"})


def _client(db_file: Path) -> TestClient:
    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    return TestClient(app)


def test_check_model_endpoint_calls_upstream_and_picks_active_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = tmp_path / "model_check.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-model-check")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    _seed(db_file)
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["auth"] = req.headers.get("authorization")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    try:
        res = _client(db_file).post(
            "/api/legs/leg-mc1/check-model",
            json={"timeout": 2.0},
            headers={"Origin": "http://127.0.0.1:8000"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True and body["reply"] == "OK"
        assert body["leg_id"] == "leg-mc1" and body["provider_id"] == "prov-mc"
        assert body["model_id"] == "gpt-5" and body["protocol"] == "openai"
        assert body["cred_id"] == "cred-live" and body["cred_label"] == "Live key"
        assert body["latency_ms"] >= 0 and "error" not in body
        assert seen["url"].endswith("/v1/chat/completions")
        assert seen["auth"] == "Bearer sk-live-222"
        assert seen["body"]["model"] == "gpt-5"
        with read_connection(db_file) as rx:
            prov = rx.execute("SELECT last_ping_status, last_ping_ms FROM providers WHERE id='prov-mc'").fetchone()
            assert prov["last_ping_status"] in (None, "") and prov["last_ping_ms"] is None
            assert get_leg(rx, "leg-mc1")["enabled"] in (0, 1)
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_check_model_endpoint_validates_leg_credential_and_explicit_cred(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = tmp_path / "model_check_errors.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-model-check-2")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    _seed(db_file)
    seen: dict[str, object] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"] = req.headers.get("authorization")
        return httpx.Response(503, text="upstream busy")

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(handler), reset_sidecar=True)
    try:
        client = _client(db_file)
        headers = {"Origin": "http://127.0.0.1:8000"}
        missing = client.post("/api/legs/leg-missing/check-model", json={}, headers=headers)
        assert missing.status_code == 404
        empty = client.post("/api/legs/leg-empty/check-model", json={}, headers=headers)
        assert empty.status_code == 400
        wrong_cred = client.post(
            "/api/legs/leg-mc1/check-model", json={"cred_id": "cred-other"}, headers=headers
        )
        assert wrong_cred.status_code == 400
        failed = client.post(
            "/api/legs/leg-mc1/check-model", json={"cred_id": "cred-dead", "timeout": 2.0}, headers=headers
        )
        assert failed.status_code == 200
        body = failed.json()
        assert body["ok"] is False and "HTTP 503" in body["error"] and body["cred_id"] == "cred-dead"
        assert seen["auth"] == "Bearer sk-dead-111"
        bad_timeout = client.post("/api/legs/leg-mc1/check-model", json={"timeout": 0}, headers=headers)
        assert bad_timeout.status_code == 400
    finally:
        reset_bridge_pool(reset_sidecar=True)
