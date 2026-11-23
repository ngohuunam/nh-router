"""Tests for L4b_http/http_health_sse."""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.atoms.L0_foundation.crypto_aead import CryptoError
from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import SqliteTxError
from app.atoms.L2_domain.draft_verify_commit import DraftValidationError
from app.atoms.L4b_http.http_health_sse import (
    ALLOWED_SSE_EVENTS,
    SSE_KEEPALIVE_SEC,
    SseHub,
    emit_sse_event,
    get_db_path,
    get_snapshot_store,
    get_sse_hub,
    get_sse_tickets,
    require_control_ctx,
    router,
    run_ro,
    run_rw,
    to_http_error,
)


def _make_app(tmp_path: Path, *, keepalive_sec: float = SSE_KEEPALIVE_SEC) -> tuple[FastAPI, Path, SnapshotStore, SseHub]:
    db_path = tmp_path / "test_health_sse.db"
    init_database(db_path)
    store = SnapshotStore()
    store.refresh_snapshot_from_db(db_path, force=True)
    hub = SseHub(keepalive_sec=keepalive_sec)
    app = FastAPI()
    app.state.db_path = db_path
    app.state.snapshot_cache = store
    app.state.sse_hub = hub
    app.state.sse_tickets = SseTicketStore()
    app.include_router(router)
    return app, db_path, store, hub


def test_health_returns_snapshot_and_active_streams(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    app, _, store, _ = _make_app(tmp_path)
    snap = store.get_current_snapshot()
    with TestClient(app) as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert isinstance(body["version"], str) and body["version"]
    assert body["routing_version"] == snap.version
    assert body["catalog_revision"] == snap.catalog_rev
    assert isinstance(body["active_streams"], int) and body["active_streams"] >= 0


def test_sse_ticket_enforces_csrf_and_blocks_proxy_or_agent_bypass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    app, _, _, _ = _make_app(tmp_path)
    with TestClient(app) as client:
        # Missing Origin/Referer/Sec-Fetch-Site -> 403
        assert client.post("/api/sse/ticket", json={}).status_code == 403
        # Cross-origin -> 403
        assert client.post("/api/sse/ticket", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
        # Proxy bearer or agent headers WITH same-origin Origin MUST still be rejected (403)
        for hdr in (
            {"Authorization": "Bearer sk-client-fake"},
            {"x-api-key": "sk-ant-fake"},
            {"x-goog-api-key": "AIzaFakeKey"},
            {"X-Agent-Id": "agent:ext"},
            {"X-Agent-Token": "tok-123"},
        ):
            r = client.post("/api/sse/ticket", json={}, headers={"Origin": "http://127.0.0.1:8000", **hdr})
            assert r.status_code == 403

        ok = client.post("/api/sse/ticket", json={}, headers={"Origin": "http://127.0.0.1:8000"})
        assert ok.status_code == 200
        assert isinstance(ok.json()["ticket"], str) and len(ok.json()["ticket"]) >= 16


def test_sse_ticket_with_admin_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.setenv("NH_ADMIN_TOKEN", "super-admin-token")
    app, _, _, _ = _make_app(tmp_path)
    with TestClient(app) as client:
        assert client.post("/api/sse/ticket", json={}, headers={"Origin": "http://127.0.0.1:8000"}).status_code == 403
        assert client.post("/api/sse/ticket", json={}, headers={"Authorization": "Bearer wrong"}).status_code == 403
        ok = client.post("/api/sse/ticket", json={}, headers={"X-Admin-Token": "super-admin-token"})
        assert ok.status_code == 200
        assert ok.json()["ticket"]


def test_sse_events_single_use_connected_and_keepalive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    assert ALLOWED_SSE_EVENTS == frozenset({"connected", "snapshot_reloaded", "routing_committed", "request_logged"})
    app, _, _, hub = _make_app(tmp_path, keepalive_sec=0.05)

    with TestClient(app) as client:
        assert client.get("/api/events").status_code == 401
        assert client.get("/api/events?ticket=invalid").status_code == 401
        ticket = client.post("/api/sse/ticket", json={}, headers={"Origin": "http://127.0.0.1:8000"}).json()["ticket"]

    async def _run_stream() -> tuple[int, dict[str, str], list[str]]:
        disconnect = asyncio.Event()
        status_code = 0
        resp_headers: dict[str, str] = {}
        chunks: list[str] = []

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/events",
            "raw_path": b"/api/events",
            "query_string": f"ticket={ticket}".encode("utf-8"),
            "headers": [],  # No Origin header (native EventSource behavior)
            "client": ("127.0.0.1", 50000),
            "server": ("127.0.0.1", 8000),
            "app": app,
        }

        async def receive() -> dict[str, Any]:
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(msg: dict[str, Any]) -> None:
            nonlocal status_code, resp_headers
            if msg["type"] == "http.response.start":
                status_code = msg["status"]
                resp_headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in msg.get("headers", [])}
            elif msg["type"] == "http.response.body":
                text = msg.get("body", b"").decode("utf-8")
                if text:
                    chunks.append(text)
                if any(": keep-alive" in c for c in chunks):
                    disconnect.set()

        await asyncio.wait_for(app(scope, receive, send), timeout=3.0)
        lines = [ln for c in chunks for ln in c.splitlines()]
        return status_code, resp_headers, lines

    status_code, resp_headers, lines = asyncio.run(_run_stream())
    assert status_code == 200
    assert resp_headers["content-type"].startswith("text/event-stream")
    assert resp_headers["cache-control"] == "no-cache"
    assert resp_headers["x-accel-buffering"] == "no"
    assert any(ln == "event: connected" for ln in lines)
    assert any(ln.startswith("data: ") and "routing_version" in ln for ln in lines)
    assert ": keep-alive" in lines
    with TestClient(app) as client:
        assert client.get(f"/api/events?ticket={ticket}").status_code == 401
    assert hub.broadcast("snapshot_reloaded", {"routing_version": 1}) == 0  # unsubscribed in finally


def test_sse_hub_threadsafe_broadcast_and_invalid_event() -> None:
    hub = SseHub(keepalive_sec=1.0)
    with pytest.raises(ValueError):
        hub.broadcast("unknown_event", {})

    async def _exercise() -> bytes:
        agen = hub.stream_events({"routing_version": 1})
        first = await anext(agen)
        assert first.startswith(b"event: connected\n")

        def _worker() -> None:
            hub.broadcast("request_logged", {"id": 42, "status_code": 200})

        t = threading.Thread(target=_worker)
        t.start()
        t.join(timeout=2.0)
        second = await asyncio.wait_for(anext(agen), timeout=2.0)
        await agen.aclose()
        return second

    chunk = asyncio.run(_exercise())
    assert b"event: request_logged\n" in chunk
    assert json.loads(chunk.decode("utf-8").split("data: ", 1)[1])["id"] == 42


def test_internal_reload_snapshot_auth_and_dual_sse_events(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.setenv("NH_ROUTER_DAEMON_TOKEN", "daemon-secret-xyz")
    app, db_path, store, hub = _make_app(tmp_path)

    with TestClient(app) as client:
        assert client.post("/api/internal/reload-snapshot").status_code == 403
        assert client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": "wrong"}).status_code == 403

    received: list[tuple[str, dict[str, Any]]] = []

    async def _listen_and_trigger() -> dict[str, Any]:
        agen = hub.stream_events({})
        await anext(agen)  # connected

        def _trigger() -> dict[str, Any]:
            with TestClient(app) as client:
                r = client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": "daemon-secret-xyz"})
                assert r.status_code == 200
                return r.json()

        res = await asyncio.to_thread(_trigger)
        for _ in range(2):
            raw = (await asyncio.wait_for(anext(agen), timeout=2.0)).decode("utf-8")
            ev_name = raw.splitlines()[0].removeprefix("event: ").strip()
            ev_data = json.loads(raw.splitlines()[1].removeprefix("data: "))
            received.append((ev_name, ev_data))
        await agen.aclose()
        return res

    body = asyncio.run(_listen_and_trigger())
    assert body["ok"] is True
    assert body["version"] == store.get_current_snapshot().version
    assert body["routing_version"] == body["version"]
    assert body["catalog_revision"] == store.get_current_snapshot().catalog_rev
    assert [ev for ev, _ in received] == ["snapshot_reloaded", "routing_committed"]
    assert get_db_path  # imported symbol check


def test_to_http_error_mapping_and_redaction() -> None:
    e_crypto = to_http_error(CryptoError("bad key sk-secret1234567890abcdef"))
    assert e_crypto.status_code == 500
    assert "sk-secret1234567890abcdef" not in str(e_crypto.detail)

    assert to_http_error(PermissionError("denied")).status_code == 403
    assert to_http_error(LookupError("missing")).status_code == 404
    assert to_http_error(ValueError("bad arg")).status_code == 400
    assert to_http_error(SqliteTxError("database is locked")).status_code == 503

    dv = DraftValidationError("invalid draft", errors=("err-one", "err-two"))
    e_dv = to_http_error(dv)
    assert e_dv.status_code == 400
    assert e_dv.detail == {"errors": ["err-one", "err-two"], "message": "invalid draft"}


def test_run_ro_and_run_rw_refresh_and_emit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    app, _, store, hub = _make_app(tmp_path)

    @app.get("/_test/ro")
    def _ro(req_unused: Any = None) -> dict[str, Any]:  # pragma: no cover
        return {}

    @app.post("/_test/rw")
    def _rw(request: Request) -> dict[str, Any]:
        ctx = require_control_ctx(request)
        cnt = run_ro(request, lambda rx: rx.execute("SELECT COUNT(*) FROM clients").fetchone()[0])
        new_rev = run_rw(
            request,
            lambda tx: (
                tx.execute("UPDATE routing_state_meta SET catalog_revision = catalog_revision + 1 WHERE id = 1"),
                cnt,
            )[1],
            sse_event="snapshot_reloaded",
        )
        assert get_snapshot_store(request) is store
        assert get_sse_hub(request) is hub
        assert isinstance(get_sse_tickets(request), SseTicketStore)
        assert emit_sse_event(request, "routing_committed", {"actor": ctx.actor_id}) == 0
        return {"clients": new_rev}

    before_rev = store.get_current_snapshot().catalog_rev
    with TestClient(app) as client:
        resp = client.post("/_test/rw", headers={"Origin": "http://127.0.0.1:8000"})
        assert resp.status_code == 200
        assert resp.json()["clients"] >= 1
    assert store.get_current_snapshot().catalog_rev == before_rev + 1


def test_m7_r1_sse_hub_close_wakes_active_stream_immediately() -> None:
    hub = SseHub(keepalive_sec=30.0)

    async def _exercise() -> list[bytes]:
        agen = hub.stream_events({"routing_version": 1})
        first = await asyncio.wait_for(anext(agen), timeout=1.0)
        assert first.startswith(b"event: connected\n")

        hub.close()
        try:
            await asyncio.wait_for(anext(agen), timeout=1.0)
            raise AssertionError("Expected StopAsyncIteration after hub.close()")
        except StopAsyncIteration:
            pass
        assert hub.broadcast("snapshot_reloaded", {"routing_version": 2}) == 0
        # Subsequent stream_events after close immediately exits
        empty = []
        async for ch in hub.stream_events({}):
            empty.append(ch)
        assert empty == []
        return empty

    asyncio.run(_exercise())


def test_m7_r2_sse_ticket_no_store_and_daemon_token_loopback_gate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, require_daemon_token

    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-sse-ticket")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("NH_ROUTER_DAEMON_TOKEN", raising=False)
    db_file = tmp_path / "sse.db"
    init_database(db_file)
    app = FastAPI()
    app.state.db_path = db_file
    app.state.snapshot_cache = SnapshotStore()
    app.state.sse_hub = SseHub()
    app.state.sse_tickets = SseTicketStore()
    app.include_router(router)

    with TestClient(app) as client:
        r_tk = client.post("/api/sse/ticket", headers={"Origin": "http://127.0.0.1:8000"})
        assert r_tk.status_code == 200
        assert "no-store" in r_tk.headers.get("cache-control", "")

    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token("nh-local-daemon", client_host="203.0.113.10")
    require_daemon_token("nh-local-daemon", client_host="127.0.0.1")

