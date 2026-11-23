"""Unit tests for L4b_http/http_logs_tags_export."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_logs_tags_export import build_log_filters, router


def test_build_log_filters_validates_cache_status() -> None:
    flt = build_log_filters("q", "success", "L1", "HIT", "TEXT_TOOL", "c1", "tag1")
    assert flt["cache_status"] == "hit"
    with pytest.raises(HTTPException) as exc_info:
        build_log_filters("", "", "", "invalid", "", "", "")
    assert exc_info.value.status_code == 400


def test_logs_tags_and_export_endpoints(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "tags_export.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-tags")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    with transaction(db_file) as tx:
        record_request_log(
            tx,
            {
                "request_id": "req-t1",
                "timestamp": 1700000000.0,
                "session_id": "sess-1",
                "turn_id": "turn-1",
                "client_id": "cli-1",
                "request_type": "TEXT_TOOL",
                "outcome_category": "success",
                "status_code": 200,
            },
            [],
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    client = TestClient(app)

    r_add = client.post(
        "/api/logs/requests/req-t1/tags",
        json={"tag": "vip"},
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_add.status_code == 200
    assert r_add.json()["tag"] == "vip"

    r_tags = client.get("/api/logs/tags", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_tags.status_code == 200
    assert any(t["tag"] == "vip" for t in r_tags.json()["tags"])

    r_exp = client.get("/api/logs/export?format=jsonl&view=requests", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_exp.status_code == 200
    assert "req-t1" in r_exp.text

    r_del = client.delete(
        "/api/logs/requests/req-t1/tags/vip",
        headers={"Origin": "http://127.0.0.1:8000"},
    )
    assert r_del.status_code == 200
    assert r_del.json()["removed"] is True


def test_m7_r2_log_tag_rejects_oversize_and_control_chars(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = tmp_path / "tags_r2.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-tags")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    with TestClient(app) as client:
        hdr = {"Origin": "http://127.0.0.1:8000"}
        assert client.post("/api/logs/requests/req-t1/tags", headers=hdr, json={"tag": "t" * 65}).status_code == 400
        assert client.post("/api/logs/requests/req-t1/tags", headers=hdr, json={"tag": "bad\x00tag"}).status_code == 400

