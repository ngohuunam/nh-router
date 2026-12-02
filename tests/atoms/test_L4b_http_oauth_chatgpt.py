"""Unit tests for L4b_http/http_oauth_chatgpt."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.main import create_app


def _fake_jwt(exp: float = 9999999999.0) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps({"email": "http@example.com", "exp": exp, "https://api.openai.com/auth": {"chatgpt_account_id": "acct-http", "chatgpt_plan_type": "plus"}}).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    return f"eyJhbGciOiJSUzI1NiJ9.{body}.sig"


def test_http_oauth_chatgpt_start_cancel_import_usage_and_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = tmp_path / "http_oa.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-oa-secret")
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p-oa", "name": "Codex", "prefix": "CX", "base_url": "https://chatgpt.com/backend-api/codex", "protocol": "openai_responses", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "L-oa", "provider_id": "p-oa", "name": "Codex", "model_id": "gpt-5-codex"})

    auth_p = tmp_path / "auth.json"
    auth_p.write_text(json.dumps({"tokens": {"access_token": "raw-http-acc", "refresh_token": "raw-http-ref", "id_token": _fake_jwt()}}), encoding="utf-8")

    hdr = {"Origin": "http://127.0.0.1:8000"}
    app = create_app(db_path=db, ui_dist_dir=tmp_path / "missing_ui")
    with TestClient(app) as tc:
        assert tc.post("/api/oauth/chatgpt/start", json={"leg_id": "L-oa"}).status_code == 403

        import app.atoms.L3_protocol_bridge.codex_oauth_flow.atom as flow
        def fail_bind(*args):
            raise OSError("synthetic port busy")
        monkeypatch.setattr(flow, "HTTPServer", fail_bind)
        busy = tc.post("/api/oauth/chatgpt/start", headers=hdr, json={"leg_id": "L-oa"})
        assert busy.status_code == 400
        assert tc.get("/api/oauth/chatgpt/status").json()["active"] is False
        r_st = tc.post("/api/oauth/chatgpt/start", headers=hdr, json={"leg_id": "L-oa", "bind_server": False})
        assert r_st.status_code == 200 and r_st.json()["status"] == "pending"
        assert tc.get("/api/oauth/chatgpt/status").json()["active"] is True
        r_can = tc.post("/api/oauth/chatgpt/cancel", headers=hdr)
        assert r_can.status_code == 200 and r_can.json()["status"] == "cancelled"

        r_imp = tc.post("/api/oauth/chatgpt/import-codex", headers=hdr, json={"leg_id": "L-oa", "path": str(auth_p)})
        assert r_imp.status_code == 200
        assert r_imp.json()["account_id"] == "acct-http"
        assert "raw-http-acc" not in r_imp.text
        cred_id = r_imp.json()["credential"]["id"]

        real_cli = httpx.Client

        def _mock_cli(*args: object, **kwargs: object) -> httpx.Client:
            def _h(req: httpx.Request) -> httpx.Response:
                if "wham/usage" in req.url.path:
                    return httpx.Response(200, json={"plan_type": "plus", "rate_limit": {"primary_window": {"used_percent": 33}}})
                return httpx.Response(200, json={"models": [{"slug": "gpt-5.1-codex", "display_name": "GPT-5.1 Codex"}]})

            kwargs["transport"] = httpx.MockTransport(_h)
            return real_cli(*args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(httpx, "Client", _mock_cli)
        r_u = tc.get(f"/api/oauth/chatgpt/usage?cred_id={cred_id}&force=true")
        assert r_u.status_code == 200 and r_u.json()["usage"]["primary_window"]["used_percent"] == 33.0
        r_m = tc.get(f"/api/oauth/chatgpt/models?cred_id={cred_id}&force=true")
        assert r_m.status_code == 200 and r_m.json()["models"][0]["slug"] == "gpt-5.1-codex"
