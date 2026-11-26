"""Unit tests for L4b_http/http_agent_auth."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L4b_http.http_agent_auth import parse_opt_args, require_agent_ctx


def test_parse_opt_args_and_agent_ctx_auth_modes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert parse_opt_args(None) == {}
    assert parse_opt_args({"a": 1}) == {"a": 1}
    with pytest.raises(HTTPException) as exc_info:
        parse_opt_args(["not-dict"])
    assert exc_info.value.status_code == 400

    db_path = tmp_path / "agent_auth_modes.db"
    init_database(db_path)
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-secret-123")
    app = FastAPI()
    app.state.db_path = db_path

    @app.post("/agent-check")
    def _chk(request: Request) -> dict[str, str]:
        ctx = require_agent_ctx(request, "get_route_state")
        return {"principal": ctx.principal, "actor_id": ctx.actor_id}

    client = TestClient(app)
    r_unauth = client.post("/agent-check")
    assert r_unauth.status_code == 403

    r_ok = client.post(
        "/agent-check",
        headers={"X-Agent-Token": "ag-secret-123", "X-Agent-Id": "cursor-bot"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json() == {"principal": "external_agent", "actor_id": "cursor-bot"}


def test_agent_ctx_blocks_reserved_prefix_and_proxy_headers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-secret-123")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-agent-auth")
    db_path = tmp_path / "agent_auth.db"
    init_database(db_path)
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    app = FastAPI()
    app.state.db_path = db_path

    @app.post("/agent-check")
    def _chk(request: Request) -> dict[str, str]:
        ctx = require_agent_ctx(request, "get_route_state")
        return {"actor_id": ctx.actor_id}

    client = TestClient(app)
    r_res = client.post(
        "/agent-check",
        headers={"X-Agent-Token": "ag-secret-123", "X-Agent-Id": "ui:spoof"},
    )
    assert r_res.status_code == 403

    r_proxy = client.post(
        "/agent-check",
        headers={"X-Agent-Token": "ag-secret-123", "x-api-key": "sk-proxy"},
    )
    assert r_proxy.status_code == 403


def test_m7_r2_agent_auth_local_csrf_and_agent_id_validation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    db_path = tmp_path / "agent_auth_local.db"
    init_database(db_path)
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.delenv("NH_AGENT_TOKEN", raising=False)
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    app = FastAPI()
    app.state.db_path = db_path

    @app.post("/agent-local")
    def _chk(request: Request) -> dict[str, str]:
        ctx = require_agent_ctx(request, "get_route_state")
        return {"actor_id": ctx.actor_id}

    with TestClient(app) as client:
        assert client.post("/agent-local", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert client.post("/agent-local", headers={"Sec-Fetch-Site": "none"}).status_code == 403
        assert client.post("/agent-local", headers={"X-Agent-Id": "agent-1"}).status_code == 200
        for bad_id in ("   ", "bot\tbad", "bot\x7fbad", "x" * 129):
            assert client.post("/agent-local", headers={"X-Agent-Id": bad_id}).status_code == 400
        r_dup = client.post("/agent-local", headers=[("X-Agent-Id", "a1"), ("X-Agent-Id", "a2")])
        assert r_dup.status_code == 400


def test_agent_ctx_rejects_conflicting_duplicate_auth_headers_and_logs_rejection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events
    from app.atoms.L1_persistence.sqlite_tx import read_connection

    db_path = tmp_path / "agent_auth_diag.db"
    init_database(db_path)
    monkeypatch.setenv("NH_ROUTER_DB_PATH", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-agent-diag")
    app = FastAPI()
    app.state.db_path = db_path

    @app.post("/agent-check")
    def _chk(request: Request) -> dict[str, str]:
        ctx = require_agent_ctx(request, "get_route_state")
        return {"actor_id": ctx.actor_id}

    client = TestClient(app)
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-secret-123")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)

    assert client.post(
        "/agent-check",
        headers=[("X-Agent-Token", "ag-secret-123"), ("X-Agent-Token", "bogus")],
    ).status_code == 403
    assert client.post(
        "/agent-check",
        headers=[("X-Agent-Token", "ag-secret-123"), ("Authorization", "Bearer bogus")],
    ).status_code == 403
    assert client.post(
        "/agent-check",
        headers=[("Authorization", "Bearer ag-secret-123"), ("Authorization", "Bearer bogus")],
    ).status_code == 403
    assert client.post(
        "/agent-check",
        headers=[("X-Agent-Token", "ag-secret-123"), ("X-Agent-Token", "ag-secret-123")],
    ).status_code == 200
    assert client.post(
        "/agent-check",
        headers=[("X-Agent-Token", "ag-secret-123"), ("Authorization", "Bearer ag-secret-123")],
    ).status_code == 200

    monkeypatch.delenv("NH_AGENT_TOKEN", raising=False)
    monkeypatch.setenv("NH_ADMIN_TOKEN", "adm-secret-456")
    assert client.post(
        "/agent-check",
        headers=[("X-Admin-Token", "adm-secret-456"), ("X-Admin-Token", "bogus")],
    ).status_code == 403
    assert client.post(
        "/agent-check",
        headers=[("X-Agent-Token", "adm-secret-456"), ("X-Admin-Token", "bogus")],
    ).status_code == 403

    with read_connection(db_path) as rx:
        ev = query_diagnostic_events(rx, event_code="NH_HTTP_CTRL_REJECTED")
    assert ev["total"] == 5
    assert all(it["source"] == "http_agent_auth" and it["context"]["status_code"] == 403 for it in ev["items"])

