"""Unit tests for L4b_http/http_local_llm and nhctl catalog detect-local."""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L4a_cli.cli_runtime import main
from app.main import create_app


def test_http_and_cli_detect_local_llms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    db = tmp_path / "loc_http.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-loc-http-secret")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    init_database(db)

    real_async = httpx.AsyncClient

    def _mock_async(*args: object, **kwargs: object) -> httpx.AsyncClient:
        def _h(req: httpx.Request) -> httpx.Response:
            if req.url.port == 11434:
                return httpx.Response(200, json={"models": [{"name": "llama3.3"}]})
            raise httpx.ConnectError("closed", request=req)

        kwargs["transport"] = httpx.MockTransport(_h)
        return real_async(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "AsyncClient", _mock_async)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    app = create_app(db_path=db, ui_dist_dir=tmp_path / "missing_ui")
    with TestClient(app) as tc:
        r_scan = tc.post("/api/catalog/detect-local", headers=hdr, json={"add": False})
        assert r_scan.status_code == 200
        assert r_scan.json()["count"] == 1
        assert r_scan.json()["detected"][0]["kind"] == "ollama"

        r_add = tc.post("/api/catalog/detect-local", headers=hdr, json={"add": True, "antigravity": True})
        assert r_add.status_code == 200
        assert len(r_add.json()["created_providers"]) == 1
        assert r_add.json()["created_legs"][0]["antigravity_config"]["enabled"] is True

    capsys.readouterr()
    rc = main(["--json", "catalog", "detect-local"])
    assert rc == 0
    cli_out = json.loads(capsys.readouterr().out.strip())
    assert cli_out["data"]["count"] == 1
