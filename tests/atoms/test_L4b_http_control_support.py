"""Unit tests for L4b_http/http_control_support."""

from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_routing_drafts import list_templates
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L4b_http.http_control_support import (
    emit_sse_event,
    get_db_path,
    get_snapshot_store,
    get_sse_hub,
    require_control_ctx,
    run_ro,
    to_http_error,
)


def test_to_http_error_redacts_secrets_and_maps_status() -> None:
    err = to_http_error(ValueError("bad sk-1234567890abcdef1234567890"))
    assert isinstance(err, HTTPException)
    assert err.status_code == 400
    assert "sk-1234567890abcdef1234567890" not in str(err.detail)

    perm_err = to_http_error(PermissionError("denied"))
    assert perm_err.status_code == 403
    not_found = to_http_error(LookupError("missing"))
    assert not_found.status_code == 404


def test_control_support_state_ro_and_csrf_guard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "ctrl.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-ctrl")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)

    app = FastAPI()
    app.state.db_path = db_file

    @app.get("/probe-ctrl")
    def _probe(request: Request) -> dict[str, object]:
        ctx = require_control_ctx(request)
        hub = get_sse_hub(request)
        cnt = emit_sse_event(request, "snapshot_reloaded", {"ok": True})
        store = get_snapshot_store(request)
        val = len(run_ro(request, list_templates))
        return {
            "principal": ctx.principal,
            "db": str(get_db_path(request)),
            "count": val,
            "cnt": cnt,
            "has_hub": hub is not None,
            "has_store": store is not None,
        }

    client = TestClient(app)
    r_ok = client.get("/probe-ctrl", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_ok.status_code == 200
    assert r_ok.json()["principal"] == "ui_admin"
    assert r_ok.json()["has_hub"] is True

    r_blocked = client.get(
        "/probe-ctrl",
        headers={"Origin": "http://127.0.0.1:8000", "Authorization": "Bearer sk-fake"},
    )
    assert r_blocked.status_code == 403


def test_m7_r2_to_http_error_masks_500_and_maps_sqlite_503() -> None:
    from app.atoms.L1_persistence.sqlite_tx import SqliteTxError

    err_500 = to_http_error(RuntimeError("internal secret path /etc/passwd"))
    assert err_500.status_code == 500
    assert err_500.detail == "Internal server error"

    err_503 = to_http_error(SqliteTxError("database is locked"))
    assert err_503.status_code == 503

