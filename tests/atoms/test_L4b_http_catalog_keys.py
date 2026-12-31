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


def test_http_key_reorder_persists_order_and_rejects_bad_permutations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events
    from app.atoms.L1_persistence.sqlite_tx import read_connection
    from app.atoms.L4b_http.http_catalog_key_order import router as key_order_router

    db_file = tmp_path / "keys_reorder.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-reorder")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        creds = [
            add_leg_credential(tx, "P-1", {"id": f"cred-{i}", "label": f"K{i}", "secret": f"sk-reorder-http-{i}"})
            for i in range(1, 4)
        ]

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    app.include_router(key_order_router)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    wanted = [creds[2]["id"], creds[0]["id"], creds[1]["id"]]
    with TestClient(app) as client:
        r = client.post("/api/legs/P-1/keys/reorder", headers=hdr, json={"cred_ids": wanted})
        assert r.status_code == 200, r.text
        assert r.json()["ok"] is True
        assert [c["id"] for c in r.json()["credentials"]] == wanted
        for bad in ([wanted[0], wanted[1]], [wanted[0], wanted[0], wanted[1]], ["cred-missing", *wanted[:2]], []):
            rejected = client.post("/api/legs/P-1/keys/reorder", headers=hdr, json={"cred_ids": bad})
            assert rejected.status_code in (400, 409, 422)
        malformed = client.post("/api/legs/P-1/keys/reorder", headers=hdr, json={"cred_ids": "cred-1"})
        assert malformed.status_code == 400

    with read_connection(db_file) as rx:
        assert [c["id"] for c in rx.execute("SELECT id FROM leg_credentials WHERE leg_id = ? ORDER BY sort_order", ("P-1",))] == wanted
        aud = query_system_events(rx, event_code="NH_CTRL_MUTATION", component="http.key")
    actions = [it["details"]["action"] for it in aud["items"]]
    assert actions.count("reorder_keys") == 1
    assert "sk-reorder-http" not in str(aud)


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


def test_patch_key_status_and_post_test_auto_reactivate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, get_leg, update_credential_status
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_file = tmp_path / "keys_react.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-react")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        cred = add_leg_credential(tx, "P-1", {"label": "Primary", "secret": "sk-react-secret-1111"})
        update_credential_status(tx, cred["id"], status="dead", cooldown_until=9999.0, last_error="401 unauthorized")

    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data": [{"id": "gpt-5"}]})),
        reset_sidecar=True,
    )
    hdr = {"Origin": "http://127.0.0.1:8000"}
    try:
        app = FastAPI()
        app.state.db_path = db_file
        app.include_router(router)
        with TestClient(app) as client:
            for bad_st in ("dead", "cooldown", "reauth_required", "bogus"):
                assert client.patch(f"/api/keys/{cred['id']}", headers=hdr, json={"status": bad_st}).status_code == 400

            r_t1 = client.post(f"/api/keys/{cred['id']}/test", headers=hdr, json={})
            assert r_t1.status_code == 200 and r_t1.json()["ok"] is True and r_t1.json()["reactivated"] is True

            r_t2 = client.post(f"/api/keys/{cred['id']}/test", headers=hdr, json={})
            assert r_t2.status_code == 200 and r_t2.json()["ok"] is True and r_t2.json()["reactivated"] is False

            r_dis = client.patch(f"/api/keys/{cred['id']}", headers=hdr, json={"status": "disabled", "turn_limit_scope": "session"})
            assert r_dis.status_code == 200 and r_dis.json()["credential"]["status"] == "disabled"
            assert r_dis.json()["credential"]["turn_limit_scope"] == "session"

            r_act = client.patch(f"/api/keys/{cred['id']}", headers=hdr, json={"status": "active"})
            assert r_act.status_code == 200 and r_act.json()["credential"]["status"] == "active"

        with read_connection(db_file) as rx:
            c_after = get_leg(rx, "P-1")["credentials"][0]
            assert c_after["status"] == "active" and (c_after["last_error"] or "") == "" and float(c_after["cooldown_until"] or 0.0) <= 0.0
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_post_test_key_respects_concurrent_disabled_race_and_reactivates_prior_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, get_leg, update_credential_status
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_file = tmp_path / "keys_race.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-race")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        c_race = add_leg_credential(tx, "P-1", {"label": "Race", "secret": "sk-race-1111"})
        update_credential_status(tx, c_race["id"], status="dead", last_error="401 dead")
        c_dis = add_leg_credential(tx, "P-1", {"label": "PreDis", "secret": "sk-predis-2222", "status": "disabled"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}

    import app.atoms.L4b_http.http_catalog_keys.atom as keys_atom

    orig_probe = keys_atom.probe_target_http
    async def _slow_probe_race(*args, **kwargs):
        with TestClient(app) as c_patch:
            r_p = c_patch.patch(f"/api/keys/{c_race['id']}", headers=hdr, json={"status": "disabled"})
            assert r_p.status_code == 200
        return {"ok": True, "models": ["gpt-5"], "models_count": 1, "latency_ms": 5.0}

    monkeypatch.setattr(keys_atom, "probe_target_http", _slow_probe_race)
    with TestClient(app) as client:
        r_race = client.post(f"/api/keys/{c_race['id']}/test", headers=hdr, json={})
        assert r_race.status_code == 200 and r_race.json()["ok"] is True
        assert r_race.json()["reactivated"] is False

    with read_connection(db_file) as rx:
        assert get_leg(rx, "P-1")["credentials"][0]["status"] == "disabled"

    # Pre-existing disabled key (no concurrent change) still reactivates on HTTP 200
    async def _ok_probe(*_a, **_kw):
        return {"ok": True, "models": ["gpt-5"], "models_count": 1, "latency_ms": 5.0}

    monkeypatch.setattr(keys_atom, "probe_target_http", _ok_probe)
    with TestClient(app) as client:
        r_dis = client.post(f"/api/keys/{c_dis['id']}/test", headers=hdr, json={})
        assert r_dis.status_code == 200 and r_dis.json()["ok"] is True
        assert r_dis.json()["reactivated"] is True

    with read_connection(db_file) as rx:
        assert get_leg(rx, "P-1")["credentials"][1]["status"] == "active"
    _ = (asyncio, ThreadPoolExecutor, orig_probe)


def test_post_test_key_clears_stale_last_error_when_already_active(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, get_leg, update_credential_status
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_file = tmp_path / "keys_stale_active.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-stale")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        cred = add_leg_credential(tx, "P-1", {"label": "ActiveStale", "secret": "sk-stale-1111"})
        update_credential_status(tx, cred["id"], status="active", last_error="429 RESOURCE_EXHAUSTED")

    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data": [{"id": "gpt-5"}]})),
        reset_sidecar=True,
    )
    try:
        app = FastAPI()
        app.state.db_path = db_file
        app.include_router(router)
        with TestClient(app) as client:
            res = client.post(f"/api/keys/{cred['id']}/test", headers={"Origin": "http://127.0.0.1:8000"}, json={})
            assert res.status_code == 200
            body = res.json()
            assert body["ok"] is True and body["reactivated"] is False
        with read_connection(db_file) as rx:
            c_after = get_leg(rx, "P-1")["credentials"][0]
            assert c_after["status"] == "active" and c_after["last_error"] == ""
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_http_key_patch_active_and_probe_ok_reset_failure_streaks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures, record_cred_failure

    db_file = tmp_path / "keys_streak_reset.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-keys-streak")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.openai.com/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "P-1", "name": "L1", "provider_id": "p1", "model_id": "gpt-5"})
        cred = add_leg_credential(tx, "P-1", {"label": "StreakKey", "secret": "sk-streak-1111"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}

    record_cred_failure(cred["id"], "P-1")
    assert peek_cred_failures(cred["id"], "P-1") == 1
    with TestClient(app) as client:
        r_patch = client.patch(f"/api/keys/{cred['id']}", headers=hdr, json={"status": "active"})
        assert r_patch.status_code == 200
    assert peek_cred_failures(cred["id"], "P-1") == 0

    record_cred_failure(cred["id"], "P-1")
    assert peek_cred_failures(cred["id"], "P-1") == 1
    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data": [{"id": "gpt-5"}]})),
        reset_sidecar=True,
    )
    try:
        with TestClient(app) as client:
            r_probe = client.post(f"/api/keys/{cred['id']}/test", headers=hdr, json={})
            assert r_probe.status_code == 200 and r_probe.json()["ok"] is True
        assert peek_cred_failures(cred["id"], "P-1") == 0
    finally:
        reset_bridge_pool(reset_sidecar=True)
