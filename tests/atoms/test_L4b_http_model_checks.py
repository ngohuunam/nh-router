"""HTTP integration coverage for preview/start/poll/cancel model checks."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore
from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.upstream_model_catalog import ModelCatalogResult
from app.atoms.L4b_http.http_model_checks import atom as http_model_checks
from app.atoms.L4b_http.http_model_checks.atom import router


CONTROL = {"Origin": "http://127.0.0.1:8000"}


def _seed_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FastAPI, Path]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "model_checks_http.db"
    init_database(db_path)
    with transaction(db_path) as tx:
        provider = create_provider(
            tx,
            {
                "id": "prov-mc",
                "name": "Model Check Provider",
                "prefix": "MC",
                "base_url": "http://127.0.0.1:9996/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        leg = create_leg(
            tx,
            {
                "id": "leg-mc",
                "provider_id": provider["id"],
                "name": "Model Check Leg",
                "model_id": "gpt-current",
            },
        )
        add_leg_credential(tx, leg["id"], {"id": "cred-mc", "label": "Unit key", "secret": "sk-unit-secret"})
    app = FastAPI()
    app.state.db_path = db_path
    app.state.model_check_store = ModelCheckJobStore()
    app.state.model_check_tasks = {}
    app.include_router(router)
    return app, db_path


def _patch_control_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_require_control_ctx(request: Any, permission: Any = None) -> InvocationContext:
        return InvocationContext("test-principal", request.headers.get("X-Test-Actor", "actor-a"), csrf_verified=True)

    monkeypatch.setattr(http_model_checks, "require_control_ctx", fake_require_control_ctx)


def _patch_upstreams(monkeypatch: pytest.MonkeyPatch, seen: dict[str, Any], *, block: bool = False) -> None:
    async def fake_list(provider: Any, leg: Any, cred: Any, secret: str) -> ModelCatalogResult:
        seen["listing"] = (provider["id"], leg["id"], cred["id"], secret)
        return ModelCatalogResult(("gpt-a", "gpt-b"), "unknown")

    async def fake_probe(provider: Any, leg: Any, cred: Any, secret: str, **kwargs: Any) -> dict[str, Any]:
        seen.setdefault("probes", []).append((provider["id"], leg["id"], leg["model_id"], cred["id"], secret))
        if block:
            await asyncio.sleep(3600)
        return {"ok": True, "protocol": provider["protocol"], "latency_ms": 3, "reply": "OK", "error": ""}

    monkeypatch.setattr(http_model_checks, "list_upstream_models", fake_list)
    monkeypatch.setattr(http_model_checks, "check_model_http", fake_probe)


def _preview(client: TestClient, *, actor: str = "actor-a", expected_version: int = 1):
    return client.post(
        "/api/model-checks/preview",
        headers={**CONTROL, "X-Test-Actor": actor},
        json={
            "scope": "leg_models",
            "leg_id": "leg-mc",
            "source": "live",
            "expected_version": expected_version,
            "cred_id": "cred-mc",
        },
    )


def _wait_terminal(client: TestClient, job_id: str, *, actor: str = "actor-a") -> dict[str, Any]:
    for _ in range(50):
        response = client.get(f"/api/model-checks/{job_id}", headers={**CONTROL, "X-Test-Actor": actor})
        assert response.status_code == 200, response.text
        body = response.json()
        if body["status"] in {"completed", "cancelled", "timed_out"}:
            return body
        time.sleep(0.01)
    raise AssertionError("model-check job did not reach a terminal status")


def test_preview_start_poll_are_mocked_and_dedupe_listing_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _seed_app(tmp_path, monkeypatch)
    seen: dict[str, Any] = {}
    _patch_control_owner(monkeypatch)
    _patch_upstreams(monkeypatch, seen)
    with TestClient(app) as client:
        preview = _preview(client)
        assert preview.status_code == 200, preview.text
        data = preview.json()
        assert data["scope"] == "leg_models"
        assert data["listing_complete"] == "unknown"
        assert [item["model_id"] for item in data["items"]] == ["gpt-a", "gpt-b"]
        assert data["request_count"] == 2
        assert seen["listing"] == ("prov-mc", "leg-mc", "cred-mc", "sk-unit-secret")
        assert "probes" not in seen

        started = client.post(
            "/api/model-checks",
            headers=CONTROL,
            json={"preview_id": data["preview_id"], "client_run_id": "run-1"},
        )
        assert started.status_code == 202, started.text
        job = _wait_terminal(client, started.json()["id"])
        assert job["status"] == "completed"
        assert job["passed"] == 2 and job["completed_count"] == 2
        assert [probe[2] for probe in seen["probes"]] == ["gpt-a", "gpt-b"]
        assert all(probe[4] == "sk-unit-secret" for probe in seen["probes"])


def test_preview_and_job_are_owned_by_actor_and_list_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _seed_app(tmp_path, monkeypatch)
    _patch_control_owner(monkeypatch)
    _patch_upstreams(monkeypatch, {})
    with TestClient(app) as client:
        preview = _preview(client, actor="owner-a")
        preview_id = preview.json()["preview_id"]
        wrong_start = client.post(
            "/api/model-checks",
            headers={**CONTROL, "X-Test-Actor": "owner-b"},
            json={"preview_id": preview_id, "client_run_id": "run-other"},
        )
        assert wrong_start.status_code == 404, wrong_start.text
        assert client.get(
            "/api/model-checks", headers={**CONTROL, "X-Test-Actor": "owner-b"}
        ).json()["jobs"] == []

        started = client.post(
            "/api/model-checks",
            headers={**CONTROL, "X-Test-Actor": "owner-a"},
            json={"preview_id": preview_id, "client_run_id": "run-owner"},
        )
        job_id = started.json()["id"]
        wrong_get = client.get(
            f"/api/model-checks/{job_id}", headers={**CONTROL, "X-Test-Actor": "owner-b"}
        )
        assert wrong_get.status_code == 404, wrong_get.text
        assert client.get(
            "/api/model-checks", headers={**CONTROL, "X-Test-Actor": "owner-a"}
        ).json()["jobs"][0]["id"] == job_id
        _wait_terminal(client, job_id, actor="owner-a")


def test_start_rejects_preview_stale_after_routing_version_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, db_path = _seed_app(tmp_path, monkeypatch)
    _patch_control_owner(monkeypatch)
    _patch_upstreams(monkeypatch, {})
    with TestClient(app) as client:
        preview = _preview(client)
        preview_id = preview.json()["preview_id"]
        with transaction(db_path) as tx:
            tx.execute("UPDATE routing_state_meta SET current_version = 2 WHERE id = 1")
        started = client.post(
            "/api/model-checks",
            headers=CONTROL,
            json={"preview_id": preview_id, "client_run_id": "run-stale"},
        )
        assert started.status_code == 409, started.text


def test_cancel_running_job_stops_probe_and_publishes_cancelled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, _ = _seed_app(tmp_path, monkeypatch)
    _patch_control_owner(monkeypatch)
    seen: dict[str, Any] = {}
    _patch_upstreams(monkeypatch, seen, block=True)
    with TestClient(app) as client:
        preview = _preview(client)
        started = client.post(
            "/api/model-checks",
            headers=CONTROL,
            json={"preview_id": preview.json()["preview_id"], "client_run_id": "run-cancel"},
        )
        assert started.status_code == 202
        job_id = started.json()["id"]
        for _ in range(20):
            status = client.get(f"/api/model-checks/{job_id}", headers=CONTROL).json()["status"]
            if status in {"running", "cancelling"}:
                break
            time.sleep(0.01)
        cancelled = client.post(f"/api/model-checks/{job_id}/cancel", headers=CONTROL)
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        assert len(seen["probes"]) == 1
        assert _wait_terminal(client, job_id)["status"] == "cancelled"
