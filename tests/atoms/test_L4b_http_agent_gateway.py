"""Unit tests for L4b_http/http_agent_gateway."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L4b_http.http_agent_gateway import router


def test_agent_gateway_read_and_draft_workflow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "agent_gw.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-agent-gw")
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-gw-tok")
    init_database(db_file)

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)
    hdrs = {"X-Agent-Token": "ag-gw-tok", "X-Agent-Id": "agent-gw-1"}

    r_st = client.post("/api/agent/tool", json={"tool": "get_route_state", "args": {}}, headers=hdrs)
    assert r_st.status_code == 200
    assert r_st.json()["version"] >= 1

    r_dr = client.post("/api/agent/tools", json={"tool": "create_draft", "args": {}}, headers=hdrs)
    assert r_dr.status_code == 200
    did = r_dr.json()["draft_id"]

    r_val = client.post("/api/agent/tool", json={"tool": "validate", "args": {"draft_id": did}}, headers=hdrs)
    assert r_val.status_code == 200
    assert "valid" in r_val.json()


def test_agent_gateway_rejects_commit_without_revision(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "agent_gw_rev.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-agent-gw2")
    monkeypatch.setenv("NH_AGENT_TOKEN", "ag-gw-tok2")
    init_database(db_file)

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)
    hdrs = {"X-Agent-Token": "ag-gw-tok2", "X-Agent-Id": "agent-gw-2"}

    r_dr = client.post("/api/agent/tool", json={"tool": "create_draft", "args": {}}, headers=hdrs)
    did = r_dr.json()["draft_id"]
    bv = r_dr.json()["base_version"]

    r_com = client.post(
        "/api/agent/tool",
        json={"tool": "commit", "args": {"draft_id": did, "base_version": bv}},
        headers=hdrs,
    )
    assert r_com.status_code == 409
