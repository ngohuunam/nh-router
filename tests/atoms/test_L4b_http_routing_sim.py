"""Unit tests for L4b_http/http_routing_sim (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission
from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_client, create_leg, create_provider
from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_engine import create_draft
from app.atoms.L4b_http.http_health_sse import require_control_ctx
from app.atoms.L4b_http.http_routing_drafts import router as drafts_router
from app.atoms.L4b_http.http_routing_sim import (
    parse_opt_args,
    run_commit_rw,
    run_sim_ro,
    wrap_routing_repo_call,
)


def test_run_sim_ro_draft_and_live_with_turn_limit_scope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "routing_sim.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-routing-sim")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        create_provider(
            tx,
            {
                "id": "prov-s",
                "name": "Prov S",
                "prefix": "S",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(
            tx,
            {
                "id": "S-1",
                "provider_id": "prov-s",
                "name": "S-1",
                "model_id": "gpt-5",
                "max_requests_per_turn": 3,
                "turn_limit_scope": "session",
            },
        )
        create_leg(tx, {"id": "S-2", "provider_id": "prov-s", "name": "S-2", "model_id": "gpt-5-mini"})
        add_leg_credential(tx, "S-1", {"id": "cred-s1", "label": "K1", "secret": "sk-s1-1111"})
        add_leg_credential(tx, "S-2", {"id": "cred-s2", "label": "K2", "secret": "sk-s2-2222"})
        apply_routing_snapshot(
            tx,
            snapshot={"templates": [{"id": "tpl-sim", "name": "Sim", "sort_order": 0, "leg_ids": ["S-1", "S-2"]}]},
            new_version=2,
            diff_summary="Seed sim",
            committed_by="seed",
        )

    assert parse_opt_args(None) == {}
    assert callable(wrap_routing_repo_call)
    assert callable(run_commit_rw)

    app = FastAPI()
    app.state.db_path = db_file

    @app.post("/sim-live")
    def _sim_live(request: Request, body: dict) -> dict:
        ctx = require_control_ctx(request, Permission.STATE_READ)
        return run_sim_ro(request, ctx, None, body)

    @app.post("/sim-draft/{draft_id}")
    def _sim_draft(request: Request, draft_id: str, body: dict) -> dict:
        ctx = require_control_ctx(request, Permission.DRAFT_READ)
        return run_sim_ro(request, ctx, draft_id, body)

    did = create_draft(
        db_file,
        InvocationContext("ui_admin", "ui:local", csrf_verified=True),
        base_version=2,
    )["draft_id"]

    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        r_live = client.post(
            "/sim-live",
            headers=hdr,
            json={"template_id": "tpl-sim", "turn_request_count": 2, "turn_limit_scope": "session"},
        )
        assert r_live.status_code == 200 and r_live.json()["leg_id"] == "S-2"

        r_draft = client.post(
            f"/sim-draft/{did}",
            headers=hdr,
            json={"template_id": "tpl-sim", "turn_request_count": 0, "turn_limit_scope": "turn"},
        )
        assert r_draft.status_code == 200 and r_draft.json()["leg_id"] == "S-1"

        r_bad = client.post(
            "/sim-live",
            headers=hdr,
            json={"template_id": "tpl-sim", "turn_limit_scope": "global"},
        )
        assert r_bad.status_code == 400


def test_route_policy_generic_ops_and_at_utc_http_contract(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "policy_http.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-policy-http")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    hook = {"type": "hook", "id": "clock", "hook_type": "time_lock", "time_windows": [
        {"start_hour": 0, "end_hour": 1, "tz_offset": 0},
    ]}
    with transaction(db_file) as tx:
        create_provider(tx, {"id": "p", "name": "Provider", "prefix": "P", "protocol": "openai",
                             "base_url": "https://api.openai.com/v1", "auth_mode": "api_key", "billing_mode": "topup"})
        for lid in ("L1", "L2"):
            create_leg(tx, {"id": lid, "name": lid, "provider_id": "p", "model_id": "gpt-5" if lid == "L1" else "gpt-5-mini"})
            add_leg_credential(tx, lid, {"id": f"key-{lid}", "label": lid, "secret": f"test-policy-key-{lid}"})
        apply_routing_snapshot(tx, snapshot={"templates": [
            {"id": "tpl-main", "name": "Main", "leg_ids": ["L1"]},
            {"id": "tpl-policy", "name": "Policy", "leg_ids": ["L2", "L1"]},
            {"id": "tpl-clock", "name": "Clock", "items": [hook, {"type": "leg", "leg_id": "L1"},
                                                                    {"type": "leg", "leg_id": "L2"}]},
        ]}, new_version=2, diff_summary="HTTP policy seed", committed_by="seed")
        create_client(tx, {"id": "client", "name": "Client", "text_tool_template": "tpl-main"})

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(drafts_router)

    @app.post("/sim-live")
    def _sim_live(request: Request, body: dict) -> dict:
        return run_sim_ro(request, require_control_ctx(request, Permission.STATE_READ), None, body)

    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        draft = client.post("/api/routing/drafts", headers=hdr, json={}).json()
        did = draft["draft_id"]
        ops = f"/api/routing/drafts/{did}/ops"
        args = {"client": "client", "request_type": "TEXT_TOOL", "policies": []}
        assert client.post(ops, json={"tool": "set_route_policy", "args": args}).status_code == 403
        for invalid in ({}, None, [False]):
            bad = client.post(ops, headers=hdr, json={"tool": "set_route_policy", "args": {**args, "policies": invalid}})
            assert bad.status_code == 400, bad.text
        assert client.post(ops, headers=hdr, json={"tool": "set_route_policy", "args": []}).status_code == 400

        rule = {"template_id": "tpl-policy", "model_aliases": ["policy-alias", "gpt-5"], "time_windows": [
            {"start_hour": 0, "end_hour": 1, "tz_offset": 0},
        ]}
        staged = client.post(ops, headers=hdr, json={"tool": "set_route_policy", "args": {**args, "policies": [rule]}})
        assert staged.status_code == 200, staged.text
        assert staged.json()["draft_revision"] == draft["draft_revision"] + 1
        assert staged.json()["policies"][0]["model_aliases"] == ["policy-alias", "gpt-5"]
        sim_url = f"/api/routing/drafts/{did}/simulate"
        for stamp, lid in ((1735689600.5, "L2"), (1735693200, "L1")):
            result = client.post(sim_url, headers=hdr, json={"client": "client", "at_utc": stamp})
            assert result.status_code == 200 and result.json()["leg_id"] == lid, result.text
        alias = client.post(sim_url, headers=hdr, json={"client": "client", "model": "policy-alias", "at_utc": 1735693200})
        assert alias.status_code == 200 and alias.json()["leg_id"] == "L2", alias.text
        for model in ("gpt-5", " GpT-5 ", "\tgpt-5\n"):
            alias = client.post(sim_url, headers=hdr, json={"client": "client", "model": model, "at_utc": 1735693200})
            assert alias.status_code == 200 and alias.json()["leg_id"] == "L2", alias.text
        live = client.post("/sim-live", headers=hdr, json={"client": "client", "at_utc": 1735689600.5})
        assert live.status_code == 200 and live.json()["leg_id"] == "L1", live.text
        for stamp, lid in ((1735689600.5, "L1"), (1735693200, "L2")):
            result = client.post("/sim-live", headers=hdr, json={"template": "tpl-clock", "at_utc": stamp})
            assert result.status_code == 200 and result.json()["leg_id"] == lid, result.text
        for target in (sim_url, "/sim-live"):
            for value in (True, "1735689600", [], {}, float("nan"), float("inf"), 1e100, 10 ** 400):
                result = client.post(target, headers={**hdr, "Content-Type": "application/json"},
                                     content=json.dumps({"client": "client", "at_utc": value}))
                assert result.status_code == 400, result.text
            result = client.post(target, headers=hdr, json={"client": "client", "at_utc": None})
            assert result.status_code == 200, result.text
        cleared = client.post(ops, headers=hdr, json={"tool": "set_route_policy", "args": args})
        assert cleared.status_code == 200 and cleared.json()["policies"] == [], cleared.text
        result = client.post(sim_url, headers=hdr, json={"client": "client", "at_utc": 1735689600.5})
        assert result.status_code == 200 and result.json()["leg_id"] == "L1", result.text
