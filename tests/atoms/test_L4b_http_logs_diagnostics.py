"""Tests for L4b_http/http_logs_diagnostics and updated log query/export filters."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.log_correlation import utc_iso_ms
from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    fetch_attempt_id_map,
    insert_diagnostic_events,
    insert_system_events,
    query_diagnostic_events,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_router
from app.atoms.L4b_http.http_logs_dashboard import router as dashboard_router
from app.atoms.L4b_http.http_logs_diagnostics import router as diagnostics_router

HDR = {"Origin": "http://127.0.0.1:8000"}


def _setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, include_dashboard: bool = False) -> tuple[FastAPI, Path]:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "diag-http-test-secret-0123456789abc")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "http_diag.db"
    init_database(db_path)
    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = SseHub()
    app.state.sse_tickets = SseTicketStore()
    app.include_router(health_router)
    app.include_router(dashboard_router if include_dashboard else diagnostics_router)
    return app, db_path


def test_request_diagnostics_bundle_min_severity_and_404(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path = _setup(tmp_path, monkeypatch)
    now = time.time()
    with transaction(db_path) as tx:
        log_pk = record_request_log(
            tx,
            {
                "request_id": "req-d1", "trace_id": "trc-d1", "timestamp": now - 5,
                "session_id": "s1", "turn_id": "t1", "outcome_category": "recovered", "status_code": 200,
            },
            attempts=[
                {"attempt_no": 1, "attempt_uid": "req-d1:a1", "leg_id": "L1", "status_code": 429},
                {"attempt_no": 2, "attempt_uid": "req-d1:a2", "leg_id": "L2", "status_code": 200, "recovered": True},
            ],
        )
        amap = fetch_attempt_id_map(tx, log_pk)
        insert_diagnostic_events(
            tx,
            [
                {
                    "ts_utc": utc_iso_ms(now - 4), "severity": "DEBUG", "category": "request_coercion",
                    "event_code": "effort_clamped", "source": "protocol_bridge", "request_id": "req-d1",
                    "trace_id": "trc-d1", "attempt_no": 1, "message_redacted": "clamped effort",
                },
                {
                    "ts_utc": utc_iso_ms(now - 3), "severity": "WARNING", "category": "response_drift",
                    "event_code": "response_unknown_block_type", "source": "protocol_bridge",
                    "request_id": "req-d1", "trace_id": "trc-d1", "attempt_no": 1,
                    "message_redacted": "secret sk-secret-1234567890", "wire_shape": {"type": "str"},
                },
            ],
            request_log_id=log_pk, attempt_id_map=amap,
        )
    with TestClient(app) as client:
        r_all = client.get("/api/logs/requests/req-d1/diagnostics", headers=HDR)
        assert r_all.status_code == 200
        body = r_all.json()
        assert body["request_id"] == "req-d1" and body["trace_id"] == "trc-d1"
        assert body["summary"]["diagnostics_total"] == 2 and len(body["attempts"]) == 2
        assert "sk-secret-1234567890" not in str(body)

        r_warn = client.get("/api/logs/requests/trc-d1/diagnostics?min_severity=WARNING", headers=HDR)
        assert r_warn.status_code == 200
        assert r_warn.json()["summary"]["diagnostics_total"] == 1
        assert client.get("/api/logs/requests/req-d1/diagnostics?min_severity=BOGUS", headers=HDR).status_code == 400
        assert client.get("/api/logs/requests/missing-id/diagnostics", headers=HDR).status_code == 404


def test_list_diagnostic_events_filters_and_invalid_since(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path = _setup(tmp_path, monkeypatch)
    now = time.time()
    with transaction(db_path) as tx:
        insert_diagnostic_events(
            tx,
            [
                {
                    "ts_utc": utc_iso_ms(now - 300), "severity": "INFO", "category": "http_security",
                    "event_code": "NH_OTHER", "source": "http_proxy", "trace_id": "trc-1", "message_redacted": "old",
                },
                {
                    "ts_utc": utc_iso_ms(now - 5), "severity": "WARNING", "category": "http_security",
                    "event_code": "NH_HTTP_AUTH_REJECTED", "source": "http_proxy", "trace_id": "trc-1", "message_redacted": "new warn",
                },
            ],
        )
    with TestClient(app) as client:
        r = client.get(
            f"/api/logs/diagnostics?trace_id=trc-1&category=http_security&min_severity=WARNING&since_ts={now - 60:.3f}",
            headers=HDR,
        )
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 1 and data["items"][0]["event_code"] == "NH_HTTP_AUTH_REJECTED"
        assert client.get("/api/logs/diagnostics?since_ts=2025-01-01T00:00:00Z", headers=HDR).status_code == 200
        for bad in ("nan", "-1", "not-a-timestamp"):
            assert client.get(f"/api/logs/diagnostics?since_ts={bad}", headers=HDR).status_code == 400


def test_list_system_events_filters_and_rejection_audit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path = _setup(tmp_path, monkeypatch)
    now = time.time()
    with transaction(db_path) as tx:
        insert_system_events(
            tx,
            [
                {"ts_utc": utc_iso_ms(now - 2), "severity": "INFO", "category": "control_audit",
                 "event_code": "NH_CTRL_MUTATION", "component": "http.client", "message_redacted": "created client"},
                {"ts_utc": utc_iso_ms(now - 1), "severity": "INFO", "category": "lifecycle",
                 "event_code": "NH_SYS_STARTUP", "component": "app.main", "message_redacted": "booted"},
            ],
        )
    with TestClient(app) as client:
        r_ok = client.get(
            "/api/logs/system?category=control_audit&event_code=NH_CTRL_MUTATION&component=http.client&min_severity=INFO",
            headers=HDR,
        )
        assert r_ok.status_code == 200 and r_ok.json()["total"] == 1
        r_deny = client.get("/api/logs/system", headers={**HDR, "Authorization": "Bearer sk-cli-1"})
        assert r_deny.status_code == 403
    with read_connection(db_path) as rx:
        rej = query_diagnostic_events(rx, event_code="NH_HTTP_CTRL_REJECTED")
        assert rej["total"] == 1 and rej["items"][0]["source"] == "http_control_support"


def test_mounted_under_dashboard_router_with_new_log_filters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app, db_path = _setup(tmp_path, monkeypatch, include_dashboard=True)
    now = time.time()
    with transaction(db_path) as tx:
        pk_f1 = record_request_log(
            tx,
            {
                "request_id": "req-f1", "trace_id": "trc-flt1", "timestamp": now - 10,
                "session_id": "sess-f1", "turn_id": "turn-f1", "outcome_category": "final_error",
                "status_code": 429, "final_error_class": "rate_limit",
            },
        )
        insert_diagnostic_events(
            tx,
            [{"ts_utc": utc_iso_ms(now - 9), "severity": "WARNING", "category": "request_coercion",
              "event_code": "w_a", "source": "pb", "request_id": "req-f1", "trace_id": "trc-flt1"}],
            request_log_id=pk_f1,
        )
        insert_system_events(
            tx, [{"ts_utc": utc_iso_ms(now - 5), "severity": "INFO", "category": "lifecycle",
                  "event_code": "NH_SYS_STARTUP", "component": "app.main", "message_redacted": "ok"}],
        )
    with TestClient(app) as client:
        assert client.get("/api/logs/system", headers=HDR).status_code == 200
        r_req = client.get(
            f"/api/logs/requests?trace_id=trc-flt1&error_class=rate_limit&warning_code=w_a&since_ts={now - 60:.3f}",
            headers=HDR,
        )
        assert r_req.status_code == 200 and r_req.json()["total"] == 1
        assert client.get(f"/api/logs/turns?trace_id=trc-flt1&since_ts={now - 60:.3f}", headers=HDR).status_code == 200
        r_exp = client.get("/api/logs/export?format=json&trace_id=trc-flt1&error_class=rate_limit", headers=HDR)
        assert r_exp.status_code == 200 and "req-f1" in r_exp.text
        assert client.get("/api/logs/requests?since_ts=nan", headers=HDR).status_code == 400


def test_list_diagnostic_and_system_events_iso_since_utc_offset_and_millis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, db_path = _setup(tmp_path, monkeypatch)
    with transaction(db_path) as tx:
        insert_diagnostic_events(
            tx,
            [
                {"ts_utc": "2026-11-24T23:59:59.000Z", "severity": "INFO", "category": "general", "event_code": "EV0"},
                {"ts_utc": "2026-11-25T00:00:00.500Z", "severity": "INFO", "category": "general", "event_code": "EV1"},
                {"ts_utc": "2026-11-25T00:10:00.000Z", "severity": "INFO", "category": "general", "event_code": "EV2"},
            ],
        )
        insert_system_events(
            tx,
            [
                {"ts_utc": "2026-11-24T23:59:59.000Z", "severity": "INFO", "category": "lifecycle", "event_code": "SYS0"},
                {"ts_utc": "2026-11-25T00:00:00.500Z", "severity": "INFO", "category": "lifecycle", "event_code": "SYS1"},
            ],
        )
    with TestClient(app) as client:
        r_z = client.get("/api/logs/diagnostics?since_ts=2026-11-25T00:00:00Z", headers=HDR)
        assert r_z.status_code == 200
        assert [it["event_code"] for it in r_z.json()["items"]] == ["EV2", "EV1"]

        r_tz = client.get("/api/logs/diagnostics?since_ts=2026-11-25T07:00:00%2B07:00", headers=HDR)
        assert r_tz.status_code == 200
        assert [it["event_code"] for it in r_tz.json()["items"]] == ["EV2", "EV1"]

        r_sys = client.get("/api/logs/system?since_ts=2026-11-25T07:00:00%2B07:00", headers=HDR)
        assert r_sys.status_code == 200
        assert [it["event_code"] for it in r_sys.json()["items"]] == ["SYS1"]

        assert client.get("/api/logs/diagnostics?since_ts=1969-12-31T23:59:59Z", headers=HDR).status_code == 400


def test_diagnostics_and_system_v050_parity_filters_and_trace_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, db_path = _setup(tmp_path, monkeypatch)
    now = time.time()
    with transaction(db_path) as tx:
        pk = record_request_log(
            tx,
            {"request_id": "req-p1", "trace_id": "trc-p1", "timestamp": now - 20, "session_id": "s-p1", "turn_id": "t-p1"},
        )
        insert_diagnostic_events(
            tx,
            [
                {
                    "ts_utc": utc_iso_ms(now - 15), "severity": "WARNING", "category": "response_drift",
                    "event_code": "DRIFT_1", "source": "pb", "request_id": "req-p1", "trace_id": "trc-p1",
                    "leg_id": "leg-1", "provider_id": "prov-1", "client_id": "cli-1",
                    "session_id": "s-p1", "turn_id": "t-p1", "message_redacted": "alpha warning",
                },
                {
                    "ts_utc": utc_iso_ms(now - 10), "severity": "ERROR", "category": "response_drift",
                    "event_code": "DRIFT_2", "source": "pb", "request_id": "req-p1", "trace_id": "trc-p1",
                    "leg_id": "leg-1", "provider_id": "prov-1", "client_id": "cli-1",
                    "session_id": "s-p1", "turn_id": "t-p1", "message_redacted": "beta error",
                },
            ],
            request_log_id=pk,
        )
        insert_system_events(
            tx,
            [
                {"ts_utc": utc_iso_ms(now - 12), "severity": "WARNING", "category": "lifecycle",
                 "event_code": "SYS_W", "component": "tray", "message_redacted": "tray warn msg"},
                {"ts_utc": utc_iso_ms(now - 5), "severity": "ERROR", "category": "lifecycle",
                 "event_code": "SYS_E", "component": "tray", "message_redacted": "tray err msg"},
            ],
        )

    with TestClient(app) as client:
        r_d = client.get(
            "/api/logs/diagnostics",
            params={
                "q": "alpha", "severity": "WARNING", "source": "pb", "leg_id": "leg-1",
                "provider_id": "prov-1", "client_id": "cli-1", "session_id": "s-p1", "turn_id": "t-p1",
                "since": "1h", "until": "1s", "limit": 5, "offset": 0,
            },
            headers=HDR,
        )
        assert r_d.status_code == 200 and r_d.json()["total"] == 1
        assert r_d.json()["items"][0]["event_code"] == "DRIFT_1"

        r_s = client.get(
            "/api/logs/system",
            params={"q": "tray warn", "severity": "WARNING", "since": "1h", "until": "1s", "limit": 5, "offset": 0},
            headers=HDR,
        )
        assert r_s.status_code == 200 and r_s.json()["total"] == 1
        assert r_s.json()["items"][0]["event_code"] == "SYS_W"

        r_tr = client.get("/api/logs/requests/req-p1/diagnostics?limit=1", headers=HDR)
        assert r_tr.status_code == 200 and len(r_tr.json()["diagnostics"]) == 1
        assert client.get("/api/logs/diagnostics?severity=BOGUS", headers=HDR).status_code == 400

