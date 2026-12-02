"""Unit tests for L4a_cli/cli_oauth_chatgpt."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_runtime import main


def test_aud07_default_login_waits_and_timeout_cancels(tmp_path, monkeypatch, capsys):
    import app.atoms.L4a_cli.cli_oauth_chatgpt.atom as mod
    db = tmp_path / "login.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p", "name": "P", "prefix": "P", "base_url": "https://example.test", "protocol": "openai", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "l", "provider_id": "p", "name": "L", "model_id": "m"})
    class FakeManager:
        def __init__(self):
            self.polls = 0
            self.cancelled = False
        def start(self, *a, **kw):
            return {"active": True, "status": "pending"}
        def status(self):
            self.polls += 1
            return {"active": False, "status": "completed", "cred_id": "fake"}
        def cancel(self):
            self.cancelled = True
            return {"active": False, "status": "cancelled"}
    mgr = FakeManager()
    monkeypatch.setattr(mod, "get_codex_oauth_manager", lambda: mgr)
    monkeypatch.setattr(mod, "notify_daemon_reload", lambda: {})
    rc, result = _cli(["--json", "oauth", "chatgpt", "login", "--leg", "l", "--no-browser"], capsys)
    assert rc == 0 and result["data"]["status"] == "completed"
    assert mgr.polls > 0
    rc, result = _cli(["--json", "oauth", "chatgpt", "login", "--leg", "l", "--no-browser", "--timeout", "0"], capsys)
    assert mgr.cancelled
    assert rc != 0


def test_aud07_callback_completion_saves_credential(tmp_path, monkeypatch, capsys):
    import threading
    from urllib.parse import parse_qs, urlparse
    import app.atoms.L4a_cli.cli_oauth_chatgpt.atom as mod
    from app.atoms.L3_protocol_bridge.codex_oauth_flow import CodexOAuthManager
    from app.atoms.L1_persistence.sqlite_tx import read_transaction
    db = tmp_path / "callback.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "callback-test-key")
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p", "name": "P", "prefix": "P", "base_url": "https://example.test", "protocol": "openai", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "l", "provider_id": "p", "name": "L", "model_id": "m"})
    mgr = CodexOAuthManager()
    threads = []
    class LocalFlow:
        def start(self, leg_id, on_complete):
            st = mgr.start(leg_id, bind_server=False)
            state = parse_qs(urlparse(st["authorize_url"]).query)["state"][0]
            def callback():
                with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200,
                    json={"access_token": "synthetic-callback", "refresh_token": "synthetic-refresh", "expires_in": 3600}))) as cli:
                    mgr.handle_callback("synthetic-code", state, http_client=cli, on_complete=on_complete)
            thread = threading.Thread(target=callback)
            threads.append(thread)
            thread.start()
            return st
        def status(self):
            return mgr.status()
        def cancel(self):
            return mgr.cancel()
    monkeypatch.setattr(mod, "get_codex_oauth_manager", lambda: LocalFlow())
    monkeypatch.setattr(mod, "notify_daemon_reload", lambda: {})
    rc, result = _cli(["--json", "oauth", "chatgpt", "login", "--leg", "l", "--no-browser"], capsys)
    for thread in threads:
        thread.join(timeout=3)
        assert not thread.is_alive()
    assert rc == 0 and result["data"]["status"] == "completed"
    with read_transaction(db) as rx:
        assert rx.execute("SELECT count(*) FROM leg_credentials WHERE leg_id='l'").fetchone()[0] == 1


def _fake_jwt(exp: float = 9999999999.0) -> str:
    body = base64.urlsafe_b64encode(
        json.dumps({"email": "cli@example.com", "exp": exp, "https://api.openai.com/auth": {"chatgpt_account_id": "acct-cli", "chatgpt_plan_type": "pro"}}).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    return f"eyJhbGciOiJSUzI1NiJ9.{body}.sig"


def _cli(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    capsys.readouterr()
    rc = main(argv)
    return rc, json.loads(capsys.readouterr().out.strip())


def test_cli_oauth_chatgpt_import_status_usage_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    db = tmp_path / "cli_oa.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-cli-oa-secret")
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p-oa", "name": "Codex", "prefix": "CX", "base_url": "https://chatgpt.com/backend-api/codex", "protocol": "openai_responses", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "L-oa", "provider_id": "p-oa", "name": "Codex", "model_id": "gpt-5-codex"})

    auth_p = tmp_path / "auth.json"
    auth_p.write_text(json.dumps({"tokens": {"access_token": "raw-cli-access", "refresh_token": "raw-cli-refresh", "id_token": _fake_jwt()}}), encoding="utf-8")

    rc, imp = _cli(["--json", "oauth", "chatgpt", "import-codex", "--leg", "L-oa", "--path", str(auth_p)], capsys)
    assert rc == 0
    assert imp["data"]["account_id"] == "acct-cli"
    assert imp["data"]["plan_type"] == "pro"
    assert "raw-cli-access" not in json.dumps(imp)
    cred_id = imp["data"]["credential"]["id"]

    rc_st, st = _cli(["--json", "oauth", "chatgpt", "status"], capsys)
    assert rc_st == 0 and st["data"]["status"] in {"idle", "cancelled", "completed", "pending", "error"}

    real_cli = httpx.Client

    def _mock_cli(*args: object, **kwargs: object) -> httpx.Client:
        def _h(req: httpx.Request) -> httpx.Response:
            if "wham/usage" in req.url.path:
                return httpx.Response(200, json={"plan_type": "pro", "rate_limit": {"primary_window": {"used_percent": 12}}})
            return httpx.Response(200, json={"models": [{"slug": "gpt-5-codex", "display_name": "GPT-5 Codex"}]})

        kwargs["transport"] = httpx.MockTransport(_h)
        return real_cli(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _mock_cli)
    rc_u, u_res = _cli(["--json", "oauth", "chatgpt", "usage", "--cred", cred_id, "--force"], capsys)
    assert rc_u == 0 and u_res["data"]["usage"]["plan_type"] == "pro"
    rc_m, m_res = _cli(["--json", "oauth", "chatgpt", "models", "--cred", cred_id, "--force"], capsys)
    assert rc_m == 0 and m_res["data"]["models"][0]["slug"] == "gpt-5-codex"
