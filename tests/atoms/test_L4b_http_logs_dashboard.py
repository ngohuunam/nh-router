"""Tests for L4b_http/http_logs_dashboard."""
from __future__ import annotations

import csv
import io
import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router
from app.atoms.L4b_http.http_logs_dashboard import router as logs_router

HDR = {"Origin": "http://127.0.0.1:8000"}


def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, seed_logs: bool = True) -> tuple[FastAPI, Path, SnapshotStore, dict[str, Any]]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "test_logs_dash.db"
    init_database(db_path)

    info: dict[str, Any] = {}
    if seed_logs:
        now = time.time()
        with transaction(db_path) as tx:
            p1 = create_provider(tx, {"id": "prov-oa", "name": "OpenAI", "protocol": "openai", "base_url": "https://api.openai.com/v1", "prefix": "OA", "auth_mode": "api_key", "billing_mode": "topup"})
            l1 = create_leg(tx, {"id": "leg-oa-1", "provider_id": p1["id"], "name": "OA-4o", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
            l2 = create_leg(tx, {"id": "leg-oa-2", "provider_id": p1["id"], "name": "OA-mini", "model_id": "gpt-4o-mini", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384})
            add_leg_credential(tx, l1["id"], {"id": "cred-1", "label": "k1", "secret": "sk-test-secret-1111111111"})
            add_leg_credential(tx, l2["id"], {"id": "cred-2", "label": "k2", "secret": "sk-test-secret-2222222222"})
            tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-main', 'Main Chain', 0, 1.0, 1.0)")
            c1 = create_client(tx, {"id": "cli-cc", "name": "Claude Code", "text_tool_template": "tpl-main", "token": "sk-client-logs-token-12345"})
            info["client_token"] = c1["token"]

            record_request_log(
                tx,
                {
                    "request_id": "req-1",
                    "timestamp": now - 120.0,
                    "session_id": "sess-1",
                    "turn_id": "turn-1",
                    "client_id": "cli-cc",
                    "client_label": "Claude Code",
                    "template_id": "tpl-main",
                    "template_name": "Main Chain",
                    "provider_id": "prov-oa",
                    "leg_id": "leg-oa-2",
                    "model_id": "gpt-4o-mini",
                    "request_type": "TEXT_TOOL",
                    "protocol": "openai",
                    "path_summary": "leg-oa-1 → leg-oa-2",
                    "outcome_category": "recovered",
                    "status_code": 200,
                    "input_tokens": 1000,
                    "cached_tokens": 500,
                    "output_tokens": 200,
                    "cost_vnd": 150.0,
                    "saved_vnd": 50.0,
                    "latency_ms": 320.0,
                    "user_prompt": "hello world",
                },
                attempts=[
                    {"attempt_no": 1, "leg_id": "leg-oa-1", "provider_id": "prov-oa", "model_id": "gpt-4o", "status_code": 502, "error_class": "5xx", "error_message": "upstream err", "latency_ms": 100.0},
                    {"attempt_no": 2, "leg_id": "leg-oa-2", "provider_id": "prov-oa", "model_id": "gpt-4o-mini", "status_code": 200, "input_tokens": 1000, "cached_tokens": 500, "output_tokens": 200, "cost_vnd": 150.0, "latency_ms": 220.0},
                ],
            )
            record_request_log(
                tx,
                {
                    "request_id": "req-2",
                    "timestamp": now - 30.0,
                    "session_id": "sess-1",
                    "turn_id": "turn-1",
                    "client_id": "cli-cc",
                    "client_label": "Claude Code",
                    "template_id": "tpl-main",
                    "template_name": "Main Chain",
                    "provider_id": "prov-oa",
                    "leg_id": "leg-oa-1",
                    "model_id": "gpt-4o",
                    "request_type": "VISION",
                    "protocol": "openai",
                    "path_summary": "leg-oa-1",
                    "outcome_category": "success",
                    "status_code": 200,
                    "input_tokens": 400,
                    "cached_tokens": 0,
                    "output_tokens": 100,
                    "cost_vnd": 80.0,
                    "latency_ms": 180.0,
                    "user_prompt": "describe image",
                },
                attempts=[
                    {"attempt_no": 1, "leg_id": "leg-oa-1", "provider_id": "prov-oa", "model_id": "gpt-4o", "status_code": 200, "input_tokens": 400, "output_tokens": 100, "cost_vnd": 80.0, "latency_ms": 180.0},
                ],
            )
            record_request_log(
                tx,
                {
                    "request_id": "req-3",
                    "timestamp": now - 10.0,
                    "session_id": "sess-2",
                    "turn_id": "turn-2",
                    "client_id": "cli-cc",
                    "client_label": "Claude Code",
                    "template_id": "tpl-main",
                    "template_name": "Main Chain",
                    "request_type": "TEXT_TOOL",
                    "path_summary": "leg-oa-1 (gate)",
                    "outcome_category": "gate_blocked_all",
                    "status_code": 503,
                    "final_error_message": "All legs blocked",
                    "latency_ms": 12.0,
                },
            )

    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = SseHub()
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(logs_router)
    return app, db_path, store, info


def test_dashboard_metrics_shape_windows_and_auth(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Empty DB shape
    empty_app, _, _, _ = _setup(tmp_path / "empty", monkeypatch, seed_logs=False)
    with TestClient(empty_app) as client:
        r0 = client.get("/api/dashboard/metrics")
        assert r0.status_code == 200
        d0 = r0.json()
        assert set(d0.keys()) == {"kpis", "token_summary", "live_activity", "by_client", "by_type", "by_provider", "top_legs", "recent_versions", "chart_series"}
        assert d0["chart_series"] == []

    app, _, _, info = _setup(tmp_path / "seeded", monkeypatch, seed_logs=True)
    with TestClient(app) as client:
        # Reject proxy bearer & agent headers even with same-origin Origin
        assert client.get("/api/dashboard/metrics", headers={**HDR, "Authorization": f"Bearer {info['client_token']}"}).status_code == 403
        assert client.get("/api/dashboard/metrics", headers={**HDR, "X-Agent-Id": "agent:ext"}).status_code == 403

        # Windows: 3600, 86400, 30 (clamped to 60 -> 200)
        m1 = client.get("/api/dashboard/metrics", params={"window_seconds": 86400})
        assert m1.status_code == 200
        body = m1.json()
        assert body["kpis"]["cache_hit"]["total_requests"] == 3
        assert body["kpis"]["errors_24h"]["gate_blocked"] == 1
        assert body["kpis"]["errors_24h"]["total_router_errors"] == 1
        assert body["kpis"]["cost_per_turn"]["total_turns"] == 2
        assert len(body["chart_series"]) == 24
        assert len(body["by_provider"]) >= 1
        assert len(body["top_legs"]) >= 1
        assert len(body["recent_versions"]) >= 1

        assert client.get("/api/dashboard/metrics", params={"window_seconds": 3600}).status_code == 200
        assert client.get("/api/dashboard/metrics", params={"window_seconds": 30}).status_code == 200
        assert client.get("/api/dashboard/metrics", params={"window_seconds": 0}).status_code == 422
        assert client.get("/api/dashboard/metrics", params={"window_seconds": -5}).status_code == 422

    # NH_ADMIN_TOKEN mode
    monkeypatch.setenv("NH_ADMIN_TOKEN", "adm-logs-secret")
    with TestClient(app) as client:
        assert client.get("/api/dashboard/metrics", headers=HDR).status_code == 403
        assert client.get("/api/dashboard/metrics", headers={"X-Admin-Token": "adm-logs-secret"}).status_code == 200


def test_logs_requests_turns_filters_detail_and_turn_children(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, _, _ = _setup(tmp_path, monkeypatch, seed_logs=True)
    with TestClient(app) as client:
        # Requests list & ASCII " -> " normalization
        r_all = client.get("/api/logs/requests")
        assert r_all.status_code == 200
        d_all = r_all.json()
        assert d_all["total"] == 3
        assert "cache_hit_pct" in d_all["summary"] and "total_cost_vnd" in d_all["summary"]
        req1 = next(it for it in d_all["items"] if it["request_id"] == "req-1")
        assert req1["path_summary"] == "leg-oa-1 -> leg-oa-2"

        # Filters: outcome, q, leg_id (matches failover attempt!), cache_status, request_type, client_id, pagination
        assert client.get("/api/logs/requests", params={"outcome": "gate_blocked_only"}).json()["total"] == 1
        assert client.get("/api/logs/requests", params={"outcome": "200"}).json()["total"] == 2
        assert client.get("/api/logs/requests", params={"q": "describe image"}).json()["total"] == 1
        assert client.get("/api/logs/requests", params={"leg_id": "leg-oa-1"}).json()["total"] == 2
        assert client.get("/api/logs/requests", params={"cache_status": "hit"}).json()["total"] == 1
        assert client.get("/api/logs/requests", params={"cache_status": "miss"}).json()["total"] == 2
        assert client.get("/api/logs/requests", params={"request_type": "VISION"}).json()["total"] == 1
        assert client.get("/api/logs/requests", params={"client_id": "cli-cc", "page": 1, "page_size": 2}).json()["items"].__len__() == 2

        # Validation errors: invalid cache_status -> 400, invalid page/page_size -> 422
        assert client.get("/api/logs/requests", params={"cache_status": "bogus"}).status_code == 400
        assert client.get("/api/logs/requests", params={"page": 0}).status_code == 422
        assert client.get("/api/logs/requests", params={"page_size": 201}).status_code == 422

        # Turns list
        turns = client.get("/api/logs/turns")
        assert turns.status_code == 200
        td = turns.json()
        assert td["total"] == 2
        assert "avg_cache_pct" in td["summary"] and "avg_cost_per_turn_vnd" in td["summary"]
        t1 = next(it for it in td["items"] if it["turn_id"] == "turn-1")
        assert t1["recovered_count"] == 1 and t1["turn_status"] == "ok"
        t2 = next(it for it in td["items"] if it["turn_id"] == "turn-2")
        assert t2["turn_status"] == "error"

        # Request detail + 404
        det = client.get("/api/logs/requests/req-1")
        assert det.status_code == 200 and len(det.json()["attempts"]) == 2
        assert client.get("/api/logs/requests/req-missing").status_code == 404

        # Turn child requests pagination
        tc = client.get("/api/logs/turns/sess-1/turn-1/requests", params={"offset": 0, "limit": 1})
        assert tc.status_code == 200
        tcd = tc.json()
        assert len(tcd["items"]) == 1 and tcd["turn_totals"]["cnt"] == 2


def test_logs_tags_crud_csrf_and_export_formats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, _, store, info = _setup(tmp_path, monkeypatch, seed_logs=True)
    rev0 = store.get_current_snapshot().catalog_rev
    with TestClient(app) as client:
        # CSRF enforcement on tag mutations
        assert client.post("/api/logs/requests/req-1/tags", json={"tag": "bug-502"}).status_code == 403
        assert client.delete("/api/logs/requests/req-1/tags/bug-502").status_code == 403

        # Add tag, idempotent repeat, blank -> 400, missing request -> 404
        t1 = client.post("/api/logs/requests/req-1/tags", headers=HDR, json={"tag": "bug-502"})
        assert t1.status_code == 200 and t1.json()["ok"] is True and t1.json()["tag"] == "bug-502"
        assert store.get_current_snapshot().catalog_rev == rev0  # refresh=False
        t1_dup = client.post("/api/logs/requests/req-1/tags", headers=HDR, json={"tag": "bug-502"})
        assert t1_dup.status_code == 200
        assert client.post("/api/logs/requests/req-1/tags", headers=HDR, json={"tag": "   "}).status_code == 400
        assert client.post("/api/logs/requests/req-missing/tags", headers=HDR, json={"tag": "ok"}).status_code == 404

        # Filter by tag & list tags
        assert client.get("/api/logs/requests", params={"tag": "bug-502"}).json()["total"] == 1
        tags_resp = client.get("/api/logs/tags")
        assert tags_resp.status_code == 200 and tags_resp.json()["tags"][0]["tag"] == "bug-502"
        assert client.get("/api/logs/tags", params={"target_type": "bad"}).status_code == 400

        # Delete tag & 404 on missing request
        d1 = client.delete("/api/logs/requests/req-1/tags/bug-502", headers=HDR)
        assert d1.status_code == 200 and d1.json() == {"ok": True, "tag": "bug-502", "removed": True}
        assert client.delete("/api/logs/requests/req-missing/tags/bug-502", headers=HDR).status_code == 404

        # Export CSV / JSONL / JSON across requests & turns without leaking client_token
        ex_csv = client.get("/api/logs/export", params={"format": "csv", "view": "requests", "outcome": "200"})
        assert ex_csv.status_code == 200
        assert ex_csv.headers["content-type"].startswith("text/csv")
        assert 'attachment; filename="nh-router-logs-requests.csv"' in ex_csv.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(ex_csv.text)))
        assert len(rows) == 2 and info["client_token"] not in ex_csv.text

        ex_jsonl = client.get("/api/logs/export", params={"format": "jsonl", "view": "turns"})
        assert ex_jsonl.status_code == 200
        assert ex_jsonl.headers["content-type"].startswith("application/x-ndjson")
        assert 'attachment; filename="nh-router-logs-turns.jsonl"' in ex_jsonl.headers["content-disposition"]
        assert len([json.loads(line) for line in ex_jsonl.text.splitlines() if line.strip()]) == 2

        ex_json = client.get("/api/logs/export", params={"format": "json", "view": "requests"})
        assert ex_json.status_code == 200
        assert ex_json.headers["content-type"].startswith("application/json")
        assert len(ex_json.json()) == 3

        assert client.get("/api/logs/export", params={"format": "xml"}).status_code == 400
        assert client.get("/api/logs/export", params={"view": "attempts"}).status_code == 400
