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


def test_logs_export_streaming_all_views_and_filters(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import json
    import time
    from app.atoms.L0_foundation.log_correlation import utc_iso_ms
    from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events, insert_system_events

    db_file = tmp_path / "export_views.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-export-views")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    init_database(db_file)
    now = time.time()
    with transaction(db_file) as tx:
        record_request_log(
            tx,
            {
                "request_id": "req-e1", "timestamp": now - 10, "session_id": "s1", "turn_id": "t1",
                "client_id": "cli-1", "provider_id": "prov-1", "model_id": "gpt-5",
                "outcome_category": "recovered", "status_code": 200, "latency_ms": 250.0,
            },
            [],
        )
        insert_diagnostic_events(
            tx,
            [{"ts_utc": utc_iso_ms(now - 5), "severity": "WARNING", "category": "response_drift",
              "event_code": "EV_DRIFT", "source": "pb", "request_id": "req-e1", "message_redacted": "drift msg"}],
        )
        insert_system_events(
            tx,
            [{"ts_utc": utc_iso_ms(now - 2), "severity": "ERROR", "category": "lifecycle",
              "event_code": "SYS_ERR", "component": "tray", "message_redacted": "tray err"}],
        )

    app = FastAPI()
    app.state.db_path = db_file
    app.include_router(router)
    hdr = {"Origin": "http://127.0.0.1:8000"}
    with TestClient(app) as client:
        r_diag = client.get(
            "/api/logs/export?view=diagnostics&format=json&severity=WARNING&event_code=EV_DRIFT&since=1h",
            headers=hdr,
        )
        assert r_diag.status_code == 200
        assert r_diag.headers["cache-control"] == "no-store"
        assert len(r_diag.json()) == 1 and r_diag.json()[0]["event_code"] == "EV_DRIFT"

        r_sys = client.get(
            "/api/logs/export?view=system&format=jsonl&component=tray&q=tray&since=1h",
            headers=hdr,
        )
        assert r_sys.status_code == 200
        lines = [json.loads(ln) for ln in r_sys.text.splitlines() if ln.strip()]
        assert len(lines) == 1 and lines[0]["event_code"] == "SYS_ERR"

        r_trn = client.get("/api/logs/export?view=turns&format=csv&turn_scope=turns&since=1h", headers=hdr)
        assert r_trn.status_code == 200 and "s1" in r_trn.text

        assert client.get("/api/logs/export?view=requests&sort_by=bad_col", headers=hdr).status_code == 400
        assert client.get("/api/logs/export?view=diagnostics&severity=BOGUS", headers=hdr).status_code == 400


