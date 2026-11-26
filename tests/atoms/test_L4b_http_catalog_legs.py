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


def test_catalog_legs_create_with_capabilities_and_copy_keys(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg

    db_file = tmp_path / "legs_clone.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-legs-clone")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        c1 = add_leg_credential(tx, "P-1", {"label": "K1", "secret": "sk-copy-leg-secret-1111"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        caps = {
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": True, "mode": "block"},
            "VIDEO": {"supported": True, "mode": "block"},
        }
        r1 = client.post(
            "/api/legs",
            headers=hdr,
            json={"provider_id": "p1", "model_id": "gpt-5-vision", "capabilities": caps, "copy_keys_from_leg_id": "P-1"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["capabilities"]["VISION"]["mode"] == "allow"
        assert len(d1["credentials"]) == 1
        assert d1["credentials"][0]["key_fingerprint"] == c1["key_fingerprint"]

        r2 = client.post(
            "/api/legs",
            headers=hdr,
            json={"provider_id": "p1", "model_id": "gpt-5-mini", "copy_from_cred_ids": [c1["id"]]},
        )
        assert r2.status_code == 200
        assert len(r2.json()["credentials"]) == 1


def test_patch_leg_syncs_catalog_caps_and_raises_bounds_when_unrestricted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import create_leg

    db_file = tmp_path / "legs_bounds.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-legs-bounds")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(
            tx,
            {
                "id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5",
                "max_context": 128000, "allow_context_up_to": 128000,
                "max_output": 8192, "allow_output_up_to": 8192,
                "catalog_capabilities": {
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": False, "mode": "block"},
                    "IMAGE": {"supported": False, "mode": "block"},
                    "VIDEO": {"supported": False, "mode": "block"},
                },
            },
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        # 1. Raising max_output when allow_output_up_to == max_output raises allow_output_up_to too
        r_raise = client.patch("/api/legs/P-1", headers=hdr, json={"max_output": 65536})
        assert r_raise.status_code == 200
        d1 = r_raise.json()
        assert d1["max_output"] == 65536
        assert d1["allow_output_up_to"] == 65536

        # 2. Explicit bounds + capabilities patch syncs catalog_capabilities
        caps = {
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": True, "mode": "block"},
            "VIDEO": {"supported": True, "mode": "block"},
        }
        r_caps = client.patch(
            "/api/legs/P-1",
            headers=hdr,
            json={"max_context": 1000000, "allow_context_up_to": 500000, "max_output": 128000, "allow_output_up_to": 128000, "capabilities": caps},
        )
        assert r_caps.status_code == 200
        d2 = r_caps.json()
        assert d2["max_context"] == 1000000 and d2["allow_context_up_to"] == 500000
        assert d2["max_output"] == 128000 and d2["allow_output_up_to"] == 128000
        assert d2["catalog_capabilities"]["VISION"]["supported"] is True
        assert d2["capabilities"]["VISION"]["mode"] == "allow"

        # 3. Raising max_context when allow_context_up_to < max_context preserves tighter cap
        r_tight = client.patch("/api/legs/P-1", headers=hdr, json={"max_context": 2000000})
        assert r_tight.status_code == 200
        assert r_tight.json()["allow_context_up_to"] == 500000


def test_leg_error_script_preset_rules_wrapper_and_turn_limit_scope(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_file = tmp_path / "legs_v048.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-legs-v048")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        # Without ceiling, turn_limit -> stop must fail 400
        l_no = client.post("/api/legs", headers=hdr, json={"id": "P-NO", "provider_id": "p1", "model_id": "gpt-5"}).json()
        assert client.patch(
            f"/api/legs/{l_no['id']}",
            headers=hdr,
            json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
        ).status_code == 400

        # With ceiling + turn_limit_scope session -> succeeds
        l_yes = client.post(
            "/api/legs",
            headers=hdr,
            json={"id": "P-YES", "provider_id": "p1", "model_id": "gpt-5", "max_requests_per_turn": 4, "turn_limit_scope": "session"},
        )
        assert l_yes.status_code == 200 and l_yes.json()["turn_limit_scope"] == "session"
        r_es = client.patch(
            "/api/legs/P-YES",
            headers=hdr,
            json={"error_script": {"preset": "custom", "rules": {"turn_limit": [{"action": "stop"}]}}},
        )
        assert r_es.status_code == 200
        assert r_es.json()["error_script"]["turn_limit"] == [{"action": "stop"}]
        assert client.patch("/api/legs/P-YES", headers=hdr, json={"turn_limit_scope": "weekly"}).status_code == 400
        assert (
            client.post(
                "/api/legs",
                headers=hdr,
                json={"provider_id": "p1", "model_id": "gpt-5", "error_script_preset": "custom", "error_script": {}},
            ).status_code
            == 400
        )


