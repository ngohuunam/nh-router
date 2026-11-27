"""Unit tests for L4b_http/http_logs_sessions."""
from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.main import create_app


def _make_client(tmp_path: Path, monkeypatch) -> TestClient:
    db = tmp_path / "http_sess.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-http-sessions-key")
    monkeypatch.setenv("NH_ADMIN_TOKEN", "adm-sess-tok")
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {
            "id": "prov-h", "name": "HttpProv", "prefix": "H", "base_url": "https://api.example.com",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 105, "allow_requests_per_turn": 105, "turn_limit_scope": "session",
        }, now=1.0)
        create_leg(conn, {"id": "H-1", "provider_id": "prov-h", "name": "H1", "model_id": "gpt-4o",
                          "max_requests_per_turn": 20, "allow_requests_per_turn": 18, "turn_limit_scope": "turn"}, now=1.0)
        now_ts = time.time()
        record_request_log(conn, {
            "request_id": "hr-1", "session_id": "hs-1", "turn_id": "ht-1", "timestamp": now_ts - 60.0,
            "provider_id": "prov-h", "leg_id": "H-1", "status_code": 200, "cost_vnd": 10.0,
        })
        record_request_log(conn, {
            "request_id": "hr-2", "session_id": "hs-1", "turn_id": "ht-2", "timestamp": now_ts - 50.0,
            "provider_id": "prov-h", "leg_id": "H-1", "status_code": 200, "cost_vnd": 15.0,
        })
    return TestClient(create_app())


def test_http_logs_sessions_list_drilldown_and_dashboard_parity(tmp_path: Path, monkeypatch) -> None:
    hdrs = {"Authorization": "Bearer adm-sess-tok"}
    with _make_client(tmp_path, monkeypatch) as cli:
        r = cli.get("/api/logs/sessions?sort_by=turn_count&sort_dir=desc", headers=hdrs)
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1
        assert body["summary"]["total_cost_vnd"] == 25.0
        assert body["items"][0]["session_id"] == "hs-1"
        assert body["items"][0]["turn_count"] == 2
        assert body["items"][0]["limit_usage"][0]["used"] == 2

        # Drill-down strips session_id query param safely
        d = cli.get("/api/logs/sessions/hs-1/turns?session_id=ignored&limit=10", headers=hdrs)
        assert d.status_code == 200
        dbod = d.json()
        assert dbod["session_totals"]["turn_count"] == 2
        assert [t["turn_id"] for t in dbod["items"]] == ["ht-2", "ht-1"]
        assert dbod["items"][0]["limit_usage"]

        # Dashboard live_activity includes session_id + limit_usage + live_activity.sessions
        m = cli.get("/api/dashboard/metrics", headers=hdrs)
        assert m.status_code == 200
        la = m.json()["live_activity"]
        assert la["requests"][0]["session_id"] == "hs-1"
        assert la["requests"][0]["limit_usage"]
        assert la["turns"][0]["limit_usage"]
        assert la["sessions"][0]["session_id"] == "hs-1"


def test_http_logs_export_sessions_and_validation_400(tmp_path: Path, monkeypatch) -> None:
    hdrs = {"Authorization": "Bearer adm-sess-tok"}
    with _make_client(tmp_path, monkeypatch) as cli:
        exp = cli.get("/api/logs/export?view=sessions&format=json", headers=hdrs)
        assert exp.status_code == 200
        rows = json.loads(exp.text)
        assert len(rows) == 1 and rows[0]["session_id"] == "hs-1"
        assert rows[0]["limit_usage"][0]["used"] == 2

        assert cli.get("/api/logs/sessions?sort_by=invalid", headers=hdrs).status_code == 400
        assert cli.get("/api/logs/sessions?session_scope=bad", headers=hdrs).status_code == 400
        assert cli.get("/api/logs/sessions?min_session_requests=0", headers=hdrs).status_code == 400
        assert cli.get("/api/logs/export?view=sessions&sort_by=bad", headers=hdrs).status_code == 400
