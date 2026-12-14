"""Tests for L4b_http/http_catalog."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_catalog_clients import list_wallet_snapshots
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import init_bridge_pool, reset_bridge_pool
from app.atoms.L4b_http.http_catalog import router as catalog_router
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router

HDR = {"Origin": "http://127.0.0.1:8000"}


def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Path, SnapshotStore]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "test_catalog.db"
    init_database(db_path)
    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = SseHub()
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(catalog_router)
    return app, db_path, store


def test_provider_buffered_stream_recovery_http_roundtrip_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    app, db_path, store = _setup(tmp_path, monkeypatch)
    base = {
        "name": "Buffered", "prefix": "B", "base_url": "https://93.184.216.34",
        "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
    }
    with TestClient(app) as client:
        for field in ("extra", "extra_json"):
            for bad in (None, "true", "false", 0, 1, 0.0, 1.0, [], {}):
                extra = {"buffered_stream_recovery": bad}
                response = client.post("/api/providers", headers=HDR, json={
                    **base, field: json.dumps(extra) if field == "extra_json" else extra,
                })
                assert response.status_code == 400, response.text
                assert "buffered_stream_recovery" in response.text
        response = client.post("/api/providers", headers=HDR, json={**base, "extra": {"issuer_scope": "org-a"}})
        assert response.status_code == 200, response.text
        provider = response.json()
        assert "buffered_stream_recovery" not in provider["extra"]
        url = f"/api/providers/{provider['id']}"
        for patch, expected in (
            ({"extra": {"buffered_stream_recovery": True}}, True),
            ({"extra": {"user_agent": "Test/1.0"}}, True),
            ({"plan_name": "Pro"}, True),
            ({"extra_json": '{"buffered_stream_recovery":false}'}, False),
            ({"extra": {}}, False),
        ):
            response = client.patch(url, headers=HDR, json=patch)
            assert response.status_code == 200, response.text
            assert response.json()["extra"]["buffered_stream_recovery"] is expected
            assert 'nhctl client continuity' in response.json()['legacy_stream_warning']
            assert response.json()["extra"]["issuer_scope"] == "org-a"
        before_rev = store.get_current_snapshot().catalog_rev
        for bad in (None, "true", "false", 0, 1, 0.0, 1.0, [], {}):
            response = client.patch(url, headers=HDR, json={"extra": {"buffered_stream_recovery": bad}})
            assert response.status_code == 400, response.text
        assert store.get_current_snapshot().catalog_rev == before_rev
        catalog = client.get("/api/routing/catalog", headers=HDR).json()
        assert catalog["providers"][0]["extra"]["buffered_stream_recovery"] is False
    from app.atoms.L1_persistence.repo_catalog_providers import get_provider
    with read_transaction(db_path) as conn:
        assert get_provider(conn, provider["id"])["extra"] == {
            "issuer_scope": "org-a", "buffered_stream_recovery": False, "user_agent": "Test/1.0",
        }


def test_provider_buffer_duration_roundtrip(tmp_path, monkeypatch):
    app, _, store = _setup(tmp_path, monkeypatch)
    key = 'buffered_stream_max_duration_s'
    with TestClient(app) as client:
        response = client.post('/api/providers', headers=HDR, json={
            'name': 'Timed', 'prefix': 'T', 'base_url': 'https://93.184.216.34', 'protocol': 'openai',
            'auth_mode': 'api_key', 'billing_mode': 'topup',
            'extra': {'buffered_stream_recovery': True, key: 300},
        })
        assert response.status_code == 200, response.text
        assert response.json()['extra'][key] == 300
        assert 'legacy_stream_warning' in response.json()
        url = '/api/providers/' + response.json()['id']
        assert client.patch(url, headers=HDR, json={'extra': {key: 240}}).status_code == 200
        rev = store.get_current_snapshot().catalog_rev
        assert client.patch(url, headers=HDR, json={'extra': {key: False}}).status_code == 400
        assert store.get_current_snapshot().catalog_rev == rev
        extra = client.get('/api/routing/catalog', headers=HDR).json()['providers'][0]['extra']
        assert extra[key] == 240 and extra['buffered_stream_recovery'] is True


def test_catalog_crud_prefix_clamp_and_conflicts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, store = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        # Proxy bearer with same-origin Origin must still get 403
        assert client.get("/api/routing/catalog", headers={**HDR, "Authorization": "Bearer sk-cli-1"}).status_code == 403
        # Missing CSRF Origin on POST -> 403
        assert client.post("/api/providers", json={"name": "Bad"}).status_code == 403
        assert client.post("/api/legs", json={"provider_id": "p", "model_id": "m"}).status_code == 403

        # SSRF base_url -> 400
        assert client.post(
            "/api/providers",
            headers=HDR,
            json={"name": "Meta", "prefix": "MT", "base_url": "http://169.254.169.254", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        ).status_code == 400

        # Invalid protocol_capabilities (UI gate key TEXT or unknown key) -> 400
        assert client.post(
            "/api/providers",
            headers=HDR,
            json={"name": "BadCaps", "prefix": "BC", "base_url": "https://93.184.216.34", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "protocol_capabilities": {"TEXT": True}},
        ).status_code == 400

        # Auto-derive prefix when empty/omitted
        rev0 = store.get_current_snapshot().catalog_rev
        p_resp = client.post(
            "/api/providers",
            headers=HDR,
            json={"name": "OpenAI Main", "prefix": "", "base_url": "https://93.184.216.34", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        assert p_resp.status_code == 200
        prov = p_resp.json()
        assert prov["prefix"]
        assert store.get_current_snapshot().catalog_rev > rev0

        # Empty PATCH rejected 400
        assert client.patch(f"/api/providers/{prov['id']}", headers=HDR, json={}).status_code == 400
        patched_p = client.patch(f"/api/providers/{prov['id']}", headers=HDR, json={"plan_name": "Pro"})
        assert patched_p.status_code == 200 and patched_p.json()["plan_name"] == "Pro"

        # POST /api/legs defaults name to model_id
        leg_resp = client.post(
            "/api/legs",
            headers=HDR,
            json={"provider_id": prov["id"], "model_id": "gpt-4o", "max_context": 200000, "max_output": 16384},
        )
        assert leg_resp.status_code == 200
        leg = leg_resp.json()
        assert leg["name"] == "gpt-4o"
        assert leg["allow_context_up_to"] == 128000

        # Lowering max_context/max_output without allow_* clamps allow_* instead of 400
        clamped = client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"max_context": 64000, "max_output": 4096})
        assert clamped.status_code == 200
        assert clamped.json()["allow_context_up_to"] == 64000
        assert clamped.json()["allow_output_up_to"] == 4096

        # Explicit allow_context_up_to > max_context still fails 400
        assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"allow_context_up_to": 999999}).status_code == 400
        assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={}).status_code == 400

        # DELETE provider with legs -> 409
        assert client.delete(f"/api/providers/{prov['id']}", headers=HDR).status_code == 409

        # Reference leg in template_legs -> DELETE leg -> 409
        with transaction(db_path) as tx:
            tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('t-1', 'Tpl1', 1, 1.0, 1.0)")
            tx.execute("INSERT INTO template_legs (template_id, leg_id, position) VALUES ('t-1', ?, 1)", (leg["id"],))
        assert client.delete(f"/api/legs/{leg['id']}", headers=HDR).status_code == 409

        # Catalog GET shows provider + leg
        cat = client.get("/api/routing/catalog", headers=HDR).json()
        assert any(p["id"] == prov["id"] for p in cat["providers"])
        assert any(lg["id"] == leg["id"] for lg in cat["legs"])

        # Add second standalone leg and delete it + clean up template test via standalone provider
        p2 = client.post(
            "/api/providers",
            headers=HDR,
            json={"name": "Solo", "base_url": "https://93.184.216.34", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        ).json()
        l2 = client.post("/api/legs", headers=HDR, json={"provider_id": p2["id"], "model_id": "m2", "max_context": 32000}).json()
        assert client.delete(f"/api/legs/{l2['id']}", headers=HDR).json()["deleted"] is True
        assert client.delete(f"/api/providers/{p2['id']}", headers=HDR).json()["deleted"] is True


def test_keys_reveal_and_test_and_probe_with_mock_transport(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path, _ = _setup(tmp_path, monkeypatch)
    seen_reqs: list[tuple[str, dict[str, str]]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_reqs.append((str(request.url), {k.lower(): v for k, v in request.headers.items()}))
        if str(request.url).endswith("/v1/models"):
            if request.headers.get("authorization") == "Bearer sk-bad-secret-9999":
                return httpx.Response(401, text="invalid key sk-bad-secret-9999")
            return httpx.Response(200, json={"data": [{"id": "gpt-4o"}, {"id": "gpt-4o-mini"}]})
        if str(request.url).endswith("/billing"):
            return httpx.Response(200, json={"balance_vnd": 125000.5})
        return httpx.Response(404)

    init_bridge_pool(transport=httpx.MockTransport(_handler))
    try:
        with TestClient(app) as client:
            prov = client.post(
                "/api/providers",
                headers=HDR,
                json={"name": "MockProv", "prefix": "MP", "base_url": "https://93.184.216.34", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "balance_api_path": "/billing"},
            ).json()
            # Missing provider probe -> 404; invalid timeout -> 400
            assert client.post("/api/providers/nope/probe", headers=HDR, json={}).status_code == 404
            assert client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={"timeout": 0}).status_code == 400

            # Probe with NO credentials -> 200 ok: False
            no_cred = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={})
            assert no_cred.status_code == 200 and no_cred.json()["ok"] is False and no_cred.json()["models"] == []

            leg = client.post("/api/legs", headers=HDR, json={"provider_id": prov["id"], "model_id": "gpt-4o", "max_context": 128000}).json()
            good_k = client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"label": "Primary", "secret": "sk-good-secret-12345"}).json()
            bad_k = client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"label": "Bad", "secret": "sk-bad-secret-9999", "sort_order": 2}).json()
            oauth_k = client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"cred_type": "oauth", "label": "OA", "secret": "oa-tok-1", "oauth_email": "a@b.c"}).json()

            # Reveal requires confirmed=True and api_key type, sets Cache-Control: no-store
            assert client.post(f"/api/keys/{good_k['id']}/reveal", headers=HDR, json={"confirmed": False}).status_code == 400
            assert client.post(f"/api/keys/{oauth_k['id']}/reveal", headers=HDR, json={"confirmed": True}).status_code == 400
            rev = client.post(f"/api/keys/{good_k['id']}/reveal", headers=HDR, json={"confirmed": True})
            assert rev.status_code == 200
            assert rev.headers["cache-control"] == "no-store"
            assert rev.json()["secret"] == "sk-good-secret-12345"

            # Catalog must not contain plaintext secret
            cat_str = client.get("/api/routing/catalog", headers=HDR).text
            assert "sk-good-secret-12345" not in cat_str

            # Provider probe succeeds with models + balance + balance_vnd + wallet snapshot
            pr = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={})
            assert pr.status_code == 200
            pb = pr.json()
            assert pb["ok"] is True
            assert pb["models"] == ["gpt-4o", "gpt-4o-mini"]
            assert pb["balance"] == pytest.approx(125000.5)
            assert pb["balance_vnd"] == pytest.approx(125000.5)
            with read_transaction(db_path) as rx:
                snaps = list_wallet_snapshots(rx, prov["id"])
                assert len(snaps) == 1 and snaps[0]["balance_vnd"] == pytest.approx(125000.5)

            # Key test success & upstream failure (200 ok: False + redacted secret)
            kt_ok = client.post(f"/api/keys/{good_k['id']}/test", headers=HDR, json={})
            assert kt_ok.status_code == 200 and kt_ok.json()["ok"] is True and kt_ok.json()["models_count"] == 2
            kt_bad = client.post(f"/api/keys/{bad_k['id']}/test", headers=HDR, json={})
            assert kt_bad.status_code == 200 and kt_bad.json()["ok"] is False
            assert "sk-bad-secret-9999" not in kt_bad.json()["error"]

            # Probe with bad cred updates last_ping_status="error"
            pb_err = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={"cred_id": bad_k["id"]})
            assert pb_err.status_code == 200 and pb_err.json()["ok"] is False
            assert "sk-bad-secret-9999" not in pb_err.json()["error"]

            # Cross-origin balance_api_path MUST NOT send auth headers
            p_x = client.post(
                "/api/providers",
                headers=HDR,
                json={"name": "CrossBal", "prefix": "CB", "base_url": "https://93.184.216.34", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "balance_api_path": "https://1.1.1.1/billing"},
            ).json()
            lx = client.post("/api/legs", headers=HDR, json={"provider_id": p_x["id"], "model_id": "gpt-4o", "max_context": 128000}).json()
            client.post(f"/api/legs/{lx['id']}/keys", headers=HDR, json={"label": "K", "secret": "sk-cross-secret-1111"})
            seen_reqs.clear()
            px_res = client.post(f"/api/providers/{p_x['id']}/probe", headers=HDR, json={})
            assert px_res.status_code == 200 and px_res.json()["ok"] is True
            bal_req = next(h for u, h in seen_reqs if u == "https://1.1.1.1/billing")
            assert "authorization" not in bal_req

            # Delete key
            assert client.delete(f"/api/keys/{bad_k['id']}", headers=HDR).json()["deleted"] is True

            # Cross-provider cred_id on probe -> 400; invalid key test timeout -> 400
            lx_cred = client.get("/api/routing/catalog", headers=HDR).json()["legs"]
            lx_cred_id = next(c["id"] for lg in lx_cred if lg["id"] == lx["id"] for c in lg["credentials"])
            assert client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={"cred_id": lx_cred_id}).status_code == 400
            assert client.post(f"/api/keys/{good_k['id']}/test", headers=HDR, json={"timeout": -1}).status_code == 400
    finally:
        reset_bridge_pool()


def test_probe_anthropic_and_gemini_protocols(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    captured: list[tuple[str, dict[str, str]]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured.append((str(request.url), {k.lower(): v for k, v in request.headers.items()}))
        if "/v1beta/models" in str(request.url):
            return httpx.Response(200, json={"models": [{"name": "models/gemini-2.5-flash"}]})
        return httpx.Response(200, json={"data": [{"id": "claude-sonnet-4"}]})

    init_bridge_pool(transport=httpx.MockTransport(_handler))
    try:
        with TestClient(app) as client:
            pa = client.post("/api/providers", headers=HDR, json={"name": "Ant", "prefix": "AN", "base_url": "https://93.184.216.34", "protocol": "anthropic", "auth_mode": "api_key", "billing_mode": "topup"}).json()
            la = client.post("/api/legs", headers=HDR, json={"provider_id": pa["id"], "model_id": "claude-sonnet-4", "max_context": 128000}).json()
            client.post(f"/api/legs/{la['id']}/keys", headers=HDR, json={"label": "K1", "secret": "sk-ant-123"})

            pg = client.post("/api/providers", headers=HDR, json={"name": "Gem", "prefix": "GM", "base_url": "https://93.184.216.34", "protocol": "gemini", "auth_mode": "api_key", "billing_mode": "topup"}).json()
            lg = client.post("/api/legs", headers=HDR, json={"provider_id": pg["id"], "model_id": "gemini-2.5-flash", "max_context": 128000}).json()
            client.post(f"/api/legs/{lg['id']}/keys", headers=HDR, json={"label": "K2", "secret": "AIza-gem-123"})

            ra = client.post(f"/api/providers/{pa['id']}/probe", headers=HDR, json={}).json()
            rg = client.post(f"/api/providers/{pg['id']}/probe", headers=HDR, json={}).json()
            assert ra["ok"] is True and ra["models"] == ["claude-sonnet-4"]
            assert rg["ok"] is True and rg["models"] == ["gemini-2.5-flash"]
            assert captured[0][1]["x-api-key"] == "sk-ant-123" and "anthropic-version" in captured[0][1]
            assert captured[1][0].endswith("/v1beta/models") and captured[1][1]["x-goog-api-key"] == "AIza-gem-123"
    finally:
        reset_bridge_pool()


def test_probe_preserves_query_params_and_patch_leg_rejects_bool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    seen_urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, json={"data": [{"id": "gpt-4o"}]})

    init_bridge_pool(transport=httpx.MockTransport(_handler))
    try:
        with TestClient(app) as client:
            prov = client.post(
                "/api/providers",
                headers=HDR,
                json={"name": "AzureLike", "prefix": "AZ", "base_url": "https://93.184.216.34/v1?api-version=2024-06-01", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            ).json()
            leg = client.post("/api/legs", headers=HDR, json={"provider_id": prov["id"], "model_id": "gpt-4o", "max_context": 128000, "max_output": 8192}).json()
            client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"label": "K", "secret": "sk-az-12345"})

            pr = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={})
            assert pr.status_code == 200 and pr.json()["ok"] is True
            assert seen_urls == ["https://93.184.216.34/v1/models?api-version=2024-06-01"]

            # PATCH /api/legs rejects bool on max_context / max_output with 400 and preserves bounds
            assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"max_context": True}).status_code == 400
            assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"max_output": False}).status_code == 400
            cat = client.get("/api/routing/catalog", headers=HDR).json()
            lg_after = next(x for x in cat["legs"] if x["id"] == leg["id"])
            assert lg_after["max_context"] == 128000 and lg_after["max_output"] == 8192
    finally:
        reset_bridge_pool()


def test_m7_r1_catalog_security_oauth_probe_caps_bool_and_balance_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, db_path, _ = _setup(tmp_path, monkeypatch)
    seen_auth: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/bad-wallet"):
            return httpx.Response(503, text="wallet unavailable")
        seen_auth.append(request.headers.get("authorization", ""))
        return httpx.Response(200, json={"data": [{"id": "claude-sonnet-4"}]})

    init_bridge_pool(transport=httpx.MockTransport(_handler))
    try:
        with TestClient(app) as client:
            prov = client.post(
                "/api/providers",
                headers=HDR,
                json={"name": "AntOA", "prefix": "AO", "base_url": "https://93.184.216.34", "protocol": "anthropic", "auth_mode": "oauth", "billing_mode": "topup", "balance_api_path": "/bad-wallet"},
            ).json()

            # Bug 5: Strict bool parsing on enabled ("false" -> False, "maybe" -> 400)
            assert client.post("/api/legs", headers=HDR, json={"provider_id": prov["id"], "model_id": "m-bad", "enabled": "maybe"}).status_code == 400
            leg = client.post("/api/legs", headers=HDR, json={"provider_id": prov["id"], "model_id": "claude-sonnet-4", "enabled": "false"}).json()
            assert leg["enabled"] is False
            assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"enabled": "maybe"}).status_code == 400
            assert client.patch(f"/api/legs/{leg['id']}", headers=HDR, json={"enabled": "true"}).json()["enabled"] is True

            oa_k = client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"cred_type": "oauth", "label": "OA", "secret": "oa-tok-live-1"}).json()
            api_k = client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"cred_type": "api_key", "label": "AK", "secret": "sk-ant-reveal-test"}).json()

            # Bug 1: Reveal rejects string "false" and string "true"; requires strict boolean True
            assert client.post(f"/api/keys/{api_k['id']}/reveal", headers=HDR, json={"confirmed": "false"}).status_code == 400
            assert client.post(f"/api/keys/{api_k['id']}/reveal", headers=HDR, json={"confirmed": "true"}).status_code == 400

            # Delete api_key so only OAuth exists -> Bug 3 & Imp #4 probe with OAuth + broken balance_api_path
            client.delete(f"/api/keys/{api_k['id']}", headers=HDR)
            pr_oa = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={})
            assert pr_oa.status_code == 200
            body_oa = pr_oa.json()
            assert body_oa["ok"] is True
            assert body_oa["models"] == ["claude-sonnet-4"]
            assert "balance_error" in body_oa
            assert seen_auth == ["Bearer oa-tok-live-1"]

            # Bug 2: Malformed protocol_capabilities in DB returns 200 {ok: False} (never 500)
            with transaction(db_path) as tx:
                tx.execute("UPDATE providers SET protocol = 'other', protocol_capabilities_json = ? WHERE id = ?", ('{"origin_protocol":"invalid_proto"}', prov["id"]))
            pr_bad = client.post(f"/api/providers/{prov['id']}/probe", headers=HDR, json={})
            assert pr_bad.status_code == 200 and pr_bad.json()["ok"] is False
            kt_bad = client.post(f"/api/keys/{oa_k['id']}/test", headers=HDR, json={})
            assert kt_bad.status_code == 200 and kt_bad.json()["ok"] is False

        from app.atoms.L1_persistence.repo_logs_diagnostics import query_system_events

        with read_transaction(db_path) as rx:
            aud = query_system_events(rx, event_code="NH_CTRL_MUTATION")
        actions = {it["details"]["action"] for it in aud["items"]}
        assert {"create_provider", "create_leg", "update_leg", "add_key", "delete_key"} <= actions
        assert "oa-tok-live-1" not in str(aud) and "sk-ant-reveal-test" not in str(aud)
    finally:
        reset_bridge_pool()


def test_m7_r2_catalog_rejects_invalid_leg_scripts_and_bad_provider_urls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    with TestClient(app) as client:
        r_bad_url = client.post(
            "/api/providers",
            headers=HDR,
            json={
                "name": "BadUrl",
                "prefix": "BU",
                "base_url": "https://api.openai.com/v1",
                "topup_url": "javascript:alert(1)",
            },
        )
        assert r_bad_url.status_code == 400

        pr = client.post(
            "/api/providers",
            headers=HDR,
            json={
                "name": "GoodProv",
                "prefix": "GP",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        assert pr.status_code == 200
        pid = pr.json()["id"]

        assert (
            client.post(
                "/api/legs",
                headers=HDR,
                json={"provider_id": pid, "model_id": "gpt-5", "time_windows": [{"start_hour": 99}]},
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/legs",
                headers=HDR,
                json={"provider_id": pid, "model_id": "gpt-5", "error_script": {"bogus": []}},
            ).status_code
            == 400
        )
        assert client.post(f"/api/providers/{pid}/probe", headers=HDR, json={"timeout": 301}).status_code == 400


def test_provider_ua_headers_and_turn_limit_scope_crud_and_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _ = _setup(tmp_path, monkeypatch)
    captured_hdrs: list[dict[str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        captured_hdrs.append({k.lower(): v for k, v in request.headers.items()})
        return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})

    init_bridge_pool(transport=httpx.MockTransport(_handler))
    try:
        with TestClient(app) as client:
            r_bad_ua = client.post(
                "/api/providers",
                headers=HDR,
                json={"name": "BadUA", "base_url": "https://93.184.216.34", "protocol": "openai", "ua_mode": "bogus"},
            )
            assert r_bad_ua.status_code == 400

            r_ok = client.post(
                "/api/providers",
                headers=HDR,
                json={
                    "name": "GoodUA",
                    "base_url": "https://93.184.216.34",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                    "ua_mode": "override",
                    "user_agent": "ProbeUA/1.0",
                    "extra_headers": {"X-Prov-Custom": "yes", "Authorization": "Bearer rogue"},
                    "turn_limit_scope": "session",
                },
            )
            assert r_ok.status_code == 200
            p = r_ok.json()
            assert p["turn_limit_scope"] == "session"
            assert p["extra"]["ua_mode"] == "override"
            assert p["extra"]["extra_headers"] == {"X-Prov-Custom": "yes"}

            leg = client.post("/api/legs", headers=HDR, json={"provider_id": p["id"], "model_id": "gpt-5"}).json()
            client.post(f"/api/legs/{leg['id']}/keys", headers=HDR, json={"label": "K1", "secret": "sk-probe-ua-1111"})

            pr = client.post(f"/api/providers/{p['id']}/probe", headers=HDR, json={})
            assert pr.status_code == 200 and pr.json()["ok"] is True
            assert captured_hdrs[-1]["user-agent"] == "ProbeUA/1.0"
            assert captured_hdrs[-1]["x-prov-custom"] == "yes"
            assert captured_hdrs[-1]["authorization"] == "Bearer sk-probe-ua-1111"
    finally:
        reset_bridge_pool()
