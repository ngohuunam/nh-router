"""Unit tests for L4b_http/http_catalog_keys."""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L4b_http.http_catalog_keys import router


def test_catalog_keys_add_reveal_and_delete(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "keys_ep.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-ep")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-ky",
                "name": "Prov KY",
                "prefix": "KY",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(
            tx,
            {
                "id": "leg-ky1",
                "provider_id": "prov-ky",
                "name": "Leg KY1",
                "model_id": "gpt-5",
            },
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)

    r_add = client.post(
        "/api/legs/leg-ky1/keys",
        json={"id": "cred-ky1", "label": "K1", "secret": "sk-key-secret-1234"},
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_add.status_code == 200
    assert r_add.json()["id"] == "cred-ky1"

    r_rev = client.post(
        "/api/keys/cred-ky1/reveal",
        json={"confirmed": True},
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_rev.status_code == 200
    assert r_rev.headers["cache-control"] == "no-store"
    assert r_rev.json()["secret"] == "sk-key-secret-1234"

    r_del = client.delete("/api/keys/cred-ky1", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True

    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    with read_connection(db_file) as rx:
        aud = query_system_events(rx, event_code="NH_CTRL_MUTATION", component="http.key")
    actions = {it["details"]["action"] for it in aud["items"]}
    assert {"add_key", "reveal_key", "delete_key"} <= actions
    assert "sk-key-secret-1234" not in str(aud)


def test_catalog_keys_test_endpoint(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "keys_test_ep.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-test")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-kt",
                "name": "Prov KT",
                "prefix": "KT",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(
            tx,
            {"id": "leg-kt1", "provider_id": "prov-kt", "name": "Leg KT1", "model_id": "gpt-5"},
        )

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
        client.post(
            "/api/legs/leg-kt1/keys",
            json={"id": "cred-kt1", "label": "K1", "secret": "sk-key-test-1234"},
            headers={"Origin": "http://127.0.0.1:8000"},
        )
        r_test = client.post(
            "/api/keys/cred-kt1/test",
            json={"timeout": 2.0},
            headers={"Origin": "http://127.0.0.1:8000"},
        )
        assert r_test.status_code == 200
        assert r_test.json()["ok"] is True
        assert r_test.json()["models"] == ["gpt-5"]
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_m7_r2_key_test_requires_csrf_and_rejects_oversize_timeout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential

    db_file = tmp_path / "keys_ep_r2.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-ep")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-ky2",
                "name": "Prov KY2",
                "prefix": "K2",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(tx, {"id": "K2-1", "name": "K2 Leg", "provider_id": "prov-ky2", "model_id": "gpt-5"})
        cred = add_leg_credential(tx, "K2-1", {"cred_type": "api_key", "label": "k", "secret": "sk-test-key-0123456789"})
    cid = cred["id"]
    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    with TestClient(app) as client:
        r_no_origin = client.post(f"/api/keys/{cid}/test", json={})
        assert r_no_origin.status_code == 403
        r_bad_to = client.post(
            f"/api/keys/{cid}/test",
            headers={"Origin": "http://127.0.0.1:8000"},
            json={"timeout": 301},
        )
        assert r_bad_to.status_code == 400


def test_catalog_keys_clone_endpoint_masks_secret_and_audits(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_file = tmp_path / "keys_clone.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-clone")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        create_leg(tx, {"id": "P-2", "name": "L2", "provider_id": "p1", "model_id": "gpt-5-mini"})
        cred = add_leg_credential(tx, "P-1", {"label": "Primary", "secret": "sk-clone-secret-999999"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    with TestClient(app) as client:
        r = client.post(
            "/api/legs/P-2/keys",
            headers={"Origin": "http://127.0.0.1:8000"},
            json={"copy_from_cred_id": cred["id"], "label": "Cloned"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["leg_id"] == "P-2"
        assert body["label"] == "Cloned"
        assert "sk-clone-secret-999999" not in str(body)

    with read_connection(db_file) as rx:
        aud = query_system_events(rx, event_code="NH_CTRL_MUTATION", component="http.key")
    assert "clone_key" in {it["details"]["action"] for it in aud["items"]}
    assert "sk-clone-secret-999999" not in str(aud)


def test_patch_key_turn_limits_and_label(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, get_leg
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_file = tmp_path / "keys_patch.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-patch")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        cred = add_leg_credential(tx, "P-1", {"label": "Primary", "secret": "sk-patch-secret-111111"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    with TestClient(app) as client:
        r_upd = client.patch(
            f"/api/keys/{cred['id']}",
            headers={"Origin": "http://127.0.0.1:8000"},
            json={"label": "Primary v2", "max_requests_per_turn": 20},
        )
        assert r_upd.status_code == 200
        c = r_upd.json()["credential"]
        assert c["label"] == "Primary v2"
        assert (c["max_requests_per_turn"], c["allow_requests_per_turn"]) == (20, 18)

        r_clr = client.patch(
            f"/api/keys/{cred['id']}",
            headers={"Origin": "http://127.0.0.1:8000"},
            json={"max_requests_per_turn": None},
        )
        assert r_clr.status_code == 200
        assert r_clr.json()["credential"]["allow_requests_per_turn"] is None
    with read_connection(db_file) as rx:
        leg = get_leg(rx, "P-1")
    assert leg["credentials"][0]["label"] == "Primary v2"

