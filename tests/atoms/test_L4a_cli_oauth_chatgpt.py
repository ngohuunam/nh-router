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
