"""Integration tests for app.main FastAPI assembly, lifespan, UI mount, and end-to-end flows."""
from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_leg,
    create_provider,
    get_provider,
    list_catalog,
)
from app.atoms.L1_persistence.repo_logs_metrics import query_request_logs, record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import get_default_store
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.bridge_client_pool import (
    atom as pool_atom,
    get_async_http_client,
    get_default_bridge_pool,
    init_bridge_pool,
    reset_bridge_pool,
)
from app.main import create_app

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
UI_DIST_DIR = ROOT_DIR / "ui" / "dist"
HDR = {"Origin": "http://127.0.0.1:8000"}


def test_lifespan_startup_db_cooldown_reset_retention_ui_mount_and_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "integration-test-secret-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "nested" / "app_main.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    init_database(db_path)

    now = time.time()
    with transaction(db_path) as tx:
        p = create_provider(
            tx,
            {
                "id": "prov-1",
                "name": "OpenAI",
                "protocol": "openai",
                "base_url": "https://api.openai.com/v1",
                "prefix": "OA",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        tx.execute("UPDATE providers SET quota_exhausted_until = ? WHERE id = ?", (now - 60.0, p["id"]))
        lg = create_leg(
            tx,
            {
                "id": "leg-1",
                "provider_id": p["id"],
                "name": "OA-4o",
                "model_id": "gpt-4o",
                "max_context": 128000,
                "allow_context_up_to": 128000,
                "max_output": 16384,
                "allow_output_up_to": 16384,
            },
        )
        add_leg_credential(
            tx,
            lg["id"],
            {
                "id": "cred-cd",
                "label": "cd-key",
                "secret": "sk-test-cd-1234567890",
                "status": "cooldown",
                "cooldown_until": now - 60.0,
            },
        )
        record_request_log(
            tx,
            {
                "request_id": "req-old-70d",
                "timestamp": now - 70.0 * 86400.0,
                "session_id": "sess-old",
                "turn_id": "turn-old",
                "outcome_category": "success",
                "status_code": 200,
            },
        )
        record_request_log(
            tx,
            {
                "request_id": "req-recent",
                "timestamp": now - 60.0,
                "session_id": "sess-new",
                "turn_id": "turn-new",
                "outcome_category": "success",
                "status_code": 200,
            },
        )

    monkeypatch.setattr(pool_atom, "_SHARED_SSL_CTX", None)
    reset_bridge_pool(reset_sidecar=True)
    app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=60.0)
    http_client_ref = None
    warmed_clients: list[httpx.AsyncClient] = []
    try:
        with TestClient(app) as client:
            assert app.state.db_path == db_path
            assert app.state.snapshot_cache is get_default_store()
            assert app.state.sse_hub is not None
            assert app.state.sse_tickets is not None
            assert not app.state.retention_task.done()

            # Verify lifespan pre-warmed SSL context, sidecar, and HTTP client before any proxy call
            pool = get_default_bridge_pool()
            assert pool_atom._SHARED_SSL_CTX is not None
            assert pool._sidecar is not None
            warmed_clients = [cl for _, cl in pool._http_clients.values()]
            assert len(warmed_clients) >= 1 and all(not cl.is_closed for cl in warmed_clients)

            # Expired cooldown & quota reset reflected in DB and RAM snapshot
            snap = app.state.snapshot_cache.get_current_snapshot()
            cred_snap = next(c for c in snap.legs_by_id["leg-1"].credentials if c.cred_id == "cred-cd")
            assert cred_snap.status == "active"
            assert cred_snap.cooldown_until == 0.0
            with read_transaction(db_path) as rx:
                assert get_provider(rx, "prov-1")["quota_exhausted_until"] == 0.0
                assert list_catalog(rx)["legs"][0]["credentials"][0]["status"] == "active"

            # Wait briefly for initial retention pass to purge >60d log
            for _ in range(40):
                with read_transaction(db_path) as rx:
                    ids = [it["request_id"] for it in query_request_logs(rx)["items"]]
                if "req-old-70d" not in ids:
                    break
                time.sleep(0.05)
            assert ids == ["req-recent"]

            # /health
            h = client.get("/health")
            assert h.status_code == 200
            hb = h.json()
            assert hb["status"] == "ok" and hb["routing_version"] >= 1

            # ui/dist/ static mount & route precedence
            root_resp = client.get("/")
            assert root_resp.status_code == 200
            assert "text/html" in root_resp.headers["content-type"]
            assert "<html" in root_resp.text.lower()

            asset_js = next((UI_DIST_DIR / "assets").glob("*.js"))
            a_resp = client.get(f"/assets/{asset_js.name}")
            assert a_resp.status_code == 200

            # /v1/* and /api/* MUST NOT be shadowed by StaticFiles
            unauth_proxy = client.post("/v1/chat/completions", json={"model": "gpt-4o", "messages": []})
            assert unauth_proxy.status_code == 401
            assert client.get("/api/routing/state").status_code == 200

            # ui_admin same-origin CSRF enforcement
            assert client.post("/api/routing/drafts", json={}).status_code == 403
            dr = client.post("/api/routing/drafts", headers=HDR, json={})
            assert dr.status_code == 200
            client.delete(f"/api/routing/drafts/{dr.json()['draft_id']}", headers=HDR)

            # Ensure bridge http client created on active loop is closed on lifespan exit
            http_client_ref = get_async_http_client()
            assert not http_client_ref.is_closed

        assert app.state.retention_task.done()
        assert all(cl.is_closed for cl in warmed_clients)
        assert http_client_ref is not None and http_client_ref.is_closed
    finally:
        reset_bridge_pool()


def test_end_to_end_control_plane_sse_and_proxy_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "integration-test-secret-0123456789abcd")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "e2e_main.db"

    def _mock_upstream(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "cmpl-main-1",
                "object": "chat.completion",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "hello from main"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            },
        )

    app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    try:
        with TestClient(app) as client:
            init_bridge_pool(transport=httpx.MockTransport(_mock_upstream), reset_sidecar=True)

            # 1. Provision catalog + template + client via HTTP control plane
            assert client.post(
                "/api/providers",
                headers=HDR,
                json={"id": "prov-e2e", "name": "LocalMock", "prefix": "LM", "base_url": "http://127.0.0.1:9350/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            ).status_code == 200
            assert client.post(
                "/api/legs",
                headers=HDR,
                json={"id": "leg-e2e", "provider_id": "prov-e2e", "name": "LM-4o", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384},
            ).status_code == 200
            assert client.post(
                "/api/legs/leg-e2e/keys",
                headers=HDR,
                json={"id": "cred-e2e", "label": "k1", "secret": "sk-up-e2e-999999"},
            ).status_code == 200

            did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
            assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "create_template", "args": {"id": "tpl-e2e", "name": "E2E Chain"}}).status_code == 200
            assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "add_leg", "args": {"template_id": "tpl-e2e", "leg_id": "leg-e2e"}}).status_code == 200
            assert client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "summary": "Setup E2E"}).status_code == 200

            cli_resp = client.post("/api/clients", headers=HDR, json={"id": "cli-e2e", "name": "E2E Client", "text_tool_template": "tpl-e2e"})
            assert cli_resp.status_code == 200
            cli_token = cli_resp.json()["token"]

            # 2. Issue single-use SSE ticket and verify /api/events + request_logged broadcast
            ticket_resp = client.post("/api/sse/ticket", headers=HDR, json={})
            assert ticket_resp.status_code == 200
            ticket = ticket_resp.json()["ticket"]

            async def _sse_and_proxy() -> list[tuple[str, dict[str, Any]]]:
                received: list[tuple[str, dict[str, Any]]] = []
                disconnect = asyncio.Event()
                raw_chunks: list[str] = []

                scope = {
                    "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
                    "path": "/api/events", "raw_path": b"/api/events", "query_string": f"ticket={ticket}".encode("utf-8"),
                    "headers": [], "client": ("127.0.0.1", 50002), "server": ("127.0.0.1", 8000), "app": app,
                }

                async def receive() -> dict[str, Any]:
                    await disconnect.wait()
                    return {"type": "http.disconnect"}

                async def send(msg: dict[str, Any]) -> None:
                    if msg["type"] == "http.response.body" and (b := msg.get("body")):
                        raw_chunks.append(b.decode("utf-8"))
                        if "event: request_logged" in "".join(raw_chunks):
                            disconnect.set()

                sse_task = asyncio.create_task(app(scope, receive, send))
                for _ in range(40):
                    if "event: connected" in "".join(raw_chunks):
                        break
                    await asyncio.sleep(0.02)

                proxy_r = await asyncio.to_thread(
                    client.post,
                    "/v1/chat/completions",
                    headers={"Authorization": f"Bearer {cli_token}"},
                    json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
                )
                assert proxy_r.status_code == 200
                assert proxy_r.json()["choices"][0]["message"]["content"] == "hello from main"

                await asyncio.wait_for(sse_task, timeout=3.0)
                for block in "".join(raw_chunks).split("\n\n"):
                    lines = [ln for ln in block.splitlines() if ln.startswith(("event:", "data:"))]
                    if len(lines) >= 2:
                        received.append((lines[0].removeprefix("event: ").strip(), json.loads(lines[1].removeprefix("data: "))))
                return received

            events = asyncio.run(_sse_and_proxy())
            assert [e[0] for e in events] == ["connected", "request_logged"]
            assert events[1][1]["status_code"] == 200
            assert events[1][1]["client_id"] == "cli-e2e"
    finally:
        reset_bridge_pool()


def test_live_uvicorn_all_8_routes_and_all_index_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret_key = "integration-test-secret-0123456789abcd"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", secret_key)
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "live_8_routes.db"
    init_database(db_path)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = int(s.getsockname()[1])
    base_url = f"http://127.0.0.1:{port}"

    env = {
        **os.environ,
        "NH_ROUTER_DB": str(db_path),
        "NH_ROUTER_DB_PATH": str(db_path),
        "NH_ROUTER_DATA_DIR": str(tmp_path),
        "NH_ROUTER_DAEMON_FILE": str(tmp_path / "daemon.json"),
        "NH_ROUTER_SECRET_KEY": secret_key,
    }
    env.pop("NH_ADMIN_TOKEN", None)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(ROOT_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 45.0
        healthy = False
        with httpx.Client(trust_env=False, timeout=2.0) as hc:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    out, err = proc.communicate(timeout=2)
                    raise AssertionError(f"uvicorn exited early ({proc.returncode}): {out}\n{err}")
                try:
                    if hc.get(f"{base_url}/health").status_code == 200:
                        healthy = True
                        break
                except Exception:
                    pass
                time.sleep(0.1)
        if not healthy:
            proc.terminate()
            try:
                out, err = proc.communicate(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = proc.communicate(timeout=2.0)
            raise AssertionError(
                f"uvicorn failed health check at {base_url} within 45.0s\n"
                f"stdout={out}\nstderr={err}"
            )

        with httpx.Client(base_url=base_url, trust_env=False, timeout=10.0) as client:
            r_root = client.get("/")
            assert r_root.status_code == 200
            assert "text/html" in r_root.headers.get("content-type", "")
            assert "<nh-app" in r_root.text

            index_html = (UI_DIST_DIR / "index.html").read_text(encoding="utf-8")
            asset_paths = sorted(set(re.findall(r"""(?:src|href)=["'](/assets/[^"']+)["']""", index_html)))
            assert len(asset_paths) >= 2, f"Expected JS + CSS assets in index.html, got {asset_paths}"
            for ap in asset_paths:
                r_asset = client.get(ap)
                assert r_asset.status_code == 200, f"Asset {ap} failed: {r_asset.status_code}"

            r_health = client.get("/health")
            assert r_health.status_code == 200 and r_health.json()["status"] == "ok"

            r_ticket = client.post("/api/sse/ticket", headers={"Origin": base_url}, json={})
            assert r_ticket.status_code == 200 and r_ticket.json().get("ticket")

            r_cat = client.get("/api/routing/catalog")
            assert r_cat.status_code == 200 and {"providers", "legs"} <= set(r_cat.json().keys())

            r_state = client.get("/api/routing/state")
            assert r_state.status_code == 200 and {"version", "templates", "clients"} <= set(r_state.json().keys())

            r_cli = client.get("/api/clients")
            assert r_cli.status_code == 200 and "clients" in r_cli.json()

            r_dash = client.get("/api/dashboard/metrics")
            assert r_dash.status_code == 200 and {"kpis", "token_summary"} <= set(r_dash.json().keys())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)


def test_m7_r1_lifespan_startup_audit_daemon_json_and_sse_hub_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import json
    from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_tx import transaction

    data_dir = tmp_path / "daemon-rt"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "nh_router.db"
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NH_ROUTER_PORT", "19455")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "integration-test-secret-0123456789abcd")

    init_database(db_path)
    with transaction(db_path) as conn:
        create_provider(conn, {"id": "p-aud", "name": "Aud", "prefix": "AU", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "AU-1", "provider_id": "p-aud", "name": "L1", "model_id": "gpt-4o", "protocol_capabilities": {"unknown_startup_key": True}})

    daemon_file = data_dir / "daemon.json"
    caplog.set_level("WARNING")
    app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    try:
        with TestClient(app):
            assert daemon_file.is_file()
            d_info = json.loads(daemon_file.read_text(encoding="utf-8"))
            assert d_info["port"] == 19455 and isinstance(d_info["pid"], int)
            assert app.state.sse_hub._closed is False
            assert any("Startup RC05" in rec.message and "AU-1" in rec.message for rec in caplog.records)
        assert app.state.sse_hub._closed is True
        assert not daemon_file.exists()
    finally:
        reset_bridge_pool()


def test_m7_r2_app_main_adds_nosniff_header(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.main import create_app

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "nosniff.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-nosniff-012345")
    try:
        app = create_app()
        with TestClient(app) as client:
            r = client.get("/health")
            assert r.status_code == 200
            assert r.headers.get("x-content-type-options") == "nosniff"
    finally:
        reset_bridge_pool()


def test_lifespan_configures_opt_in_protocol_bridge_logger_idempotently(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging
    from protocol_bridge import LOGGER_NAME
    from app.atoms.L3_protocol_bridge.bridge_diagnostics import BridgeManagedLogHandler, teardown_bridge_observability

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "optin_log.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-optin-012345")
    monkeypatch.setenv("NH_BRIDGE_LOG_LEVEL", "DEBUG")
    pb_log = logging.getLogger(LOGGER_NAME)
    orig_level = pb_log.level
    orig_prop = pb_log.propagate
    teardown_bridge_observability()
    try:
        app1 = create_app(db_path=tmp_path / "optin_log.db", ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
        app2 = create_app(db_path=tmp_path / "optin_log.db", ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
        with TestClient(app1):
            managed1 = [h for h in pb_log.handlers if isinstance(h, BridgeManagedLogHandler)]
            assert len(managed1) == 1
            assert pb_log.propagate is False
            assert pb_log.level == logging.DEBUG
            assert any(isinstance(h, logging.NullHandler) for h in pb_log.handlers)

        assert not any(isinstance(h, BridgeManagedLogHandler) for h in pb_log.handlers)
        assert pb_log.level == orig_level
        assert pb_log.propagate == orig_prop

        with TestClient(app2):
            managed2 = [h for h in pb_log.handlers if isinstance(h, BridgeManagedLogHandler)]
            assert len(managed2) == 1
            assert pb_log.level == logging.DEBUG
            assert pb_log.propagate is False

        assert not any(isinstance(h, BridgeManagedLogHandler) for h in pb_log.handlers)
        assert any(isinstance(h, logging.NullHandler) for h in pb_log.handlers)
        assert pb_log.level == orig_level
        assert pb_log.propagate == orig_prop
    finally:
        teardown_bridge_observability()
        reset_bridge_pool()


def test_rem11_lifespan_cleans_up_on_startup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging
    from protocol_bridge import LOGGER_NAME

    import app.main as app_main
    from app.atoms.L1_persistence.sqlite_log_writer.atom import _LOOP_WRITERS
    from app.atoms.L3_protocol_bridge.bridge_diagnostics import BridgeManagedLogHandler, teardown_bridge_observability
    from app.atoms.L3_protocol_bridge.log_event_pipeline.atom import _NhManagedFileHandler
    from app.atoms.L3_protocol_bridge.log_event_pipeline import detach_runtime_file_handlers

    data_dir = tmp_path / "rem11-fail"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "rem11_fail.db"
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "rem11-test-secret-0123456789abcdef")
    monkeypatch.setenv("NH_BRIDGE_LOG_LEVEL", "DEBUG")

    app_lgr = logging.getLogger("app")
    pb_lgr = logging.getLogger(LOGGER_NAME)
    orig_app_lvl = app_lgr.level
    orig_pb_lvl = pb_lgr.level
    orig_pb_prop = pb_lgr.propagate
    detach_runtime_file_handlers()
    teardown_bridge_observability()

    async def _boom_warmup() -> None:
        raise RuntimeError("simulated warmup failure")

    monkeypatch.setattr(app_main, "warmup_bridge_pool", _boom_warmup)
    fastapi_app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    try:
        with pytest.raises(RuntimeError, match="simulated warmup failure"):
            with TestClient(fastapi_app):
                pass
        assert not any(isinstance(h, _NhManagedFileHandler) for h in app_lgr.handlers)
        assert not any(isinstance(h, _NhManagedFileHandler) for h in pb_lgr.handlers)
        assert not any(isinstance(h, BridgeManagedLogHandler) for h in pb_lgr.handlers)
        assert app_lgr.level == orig_app_lvl
        assert pb_lgr.level == orig_pb_lvl
        assert pb_lgr.propagate == orig_pb_prop
        assert not _LOOP_WRITERS
        assert not (data_dir / "daemon.json").exists()
    finally:
        detach_runtime_file_handlers()
        teardown_bridge_observability()
        reset_bridge_pool()


def test_rem11_lifespan_app_debug_logs_written_when_root_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json
    import logging

    data_dir = tmp_path / "rem11-dbg"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "rem11_dbg.db"
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(data_dir))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "rem11-dbg-secret-0123456789abcdef")
    monkeypatch.setenv("NH_BRIDGE_LOG_LEVEL", "DEBUG")

    root_lgr = logging.getLogger()
    app_lgr = logging.getLogger("app")
    orig_root = root_lgr.level
    orig_app = app_lgr.level
    root_lgr.setLevel(logging.WARNING)
    app_lgr.setLevel(logging.NOTSET)
    fastapi_app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    try:
        with TestClient(fastapi_app):
            logging.getLogger("app.rem11_probe").debug("rem11 lifespan debug message")
        assert app_lgr.level == logging.NOTSET
        jsonl_path = data_dir / "logs" / "nh-router.jsonl"
        recs = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert any(r.get("logger") == "app.rem11_probe" and r.get("level") == "DEBUG" for r in recs)
    finally:
        root_lgr.setLevel(orig_root)
        app_lgr.setLevel(orig_app)
        reset_bridge_pool()


def test_security_headers_pure_asgi_middleware_no_base_http_middleware(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio

    from fastapi.responses import JSONResponse
    from starlette.middleware.base import BaseHTTPMiddleware

    from app.atoms.L4b_http.http_proxy_auth import ClosingStreamingResponse
    from app.main import _SecurityHeadersMiddleware, create_app

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "asgi_sec.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-asgi-sec-012345")
    try:
        fastapi_app = create_app(ui_dist_dir=tmp_path / "no-ui")
        mw_classes = [m.cls for m in fastapi_app.user_middleware]
        assert _SecurityHeadersMiddleware in mw_classes
        assert BaseHTTPMiddleware not in mw_classes

        @fastapi_app.get("/_test/custom-nosniff")
        def _custom_hdr() -> JSONResponse:
            return JSONResponse({"ok": True}, headers={"X-Content-Type-Options": "custom-val"})

        @fastapi_app.get("/_test/sse-stream")
        async def _sse_stream() -> ClosingStreamingResponse:
            async def _gen():
                yield b"data: ping\n\n"

            return ClosingStreamingResponse(_gen(), media_type="text/event-stream")

        with TestClient(fastapi_app) as client:
            r_health = client.get("/health")
            assert r_health.status_code == 200
            assert r_health.headers.get("x-content-type-options") == "nosniff"

            r_custom = client.get("/_test/custom-nosniff")
            assert r_custom.status_code == 200
            vals = [v for k, v in r_custom.headers.raw if k.lower() == b"x-content-type-options"]
            assert vals == [b"custom-val"]

            r_sse = client.get("/_test/sse-stream")
            assert r_sse.status_code == 200
            assert r_sse.headers.get("x-content-type-options") == "nosniff"
            assert b"data: ping\n\n" in r_sse.content

        # Non-HTTP scope passes straight through untouched
        seen_scopes: list[dict[str, object]] = []

        async def _inner(scope, receive, send):
            seen_scopes.append(scope)

        async def _noop(*_a, **_kw):
            return None

        mw = _SecurityHeadersMiddleware(_inner)
        asyncio.run(mw({"type": "websocket", "path": "/ws"}, _noop, _noop))
        assert seen_scopes == [{"type": "websocket", "path": "/ws"}]
    finally:
        reset_bridge_pool()


def test_adaptive_proxy_path_normalization_and_spa_405_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events
    from app.atoms.L4b_http.http_proxy_path_adapter import AdaptiveProxyPathMiddleware

    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "integration-test-secret-0123456789abcd")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    db_path = tmp_path / "adaptive_path.db"

    def _mock_upstream(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/v1/models":
            assert request.url.port == 9351
            assert request.headers["authorization"] == "Bearer sk-up-ad-999999"
            return httpx.Response(200, json={"object": "list", "data": [{"id": "gpt-4o", "object": "model"}]})
        if request.url.path.endswith("/responses"):
            return httpx.Response(
                200,
                json={
                    "id": "resp-adapt-1",
                    "object": "response",
                    "status": "completed",
                    "model": "gpt-4o",
                    "output": [
                        {
                            "type": "message",
                            "id": "msg-1",
                            "role": "assistant",
                            "status": "completed",
                            "content": [{"type": "output_text", "text": "adapted ok"}],
                        }
                    ],
                    "usage": {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
                },
            )
        return httpx.Response(
            200,
            json={
                "id": "cmpl-adapt-1",
                "object": "chat.completion",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "adapted ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )

    fastapi_app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)
    assert AdaptiveProxyPathMiddleware in [m.cls for m in fastapi_app.user_middleware]
    try:
        with TestClient(fastapi_app) as client:
            init_bridge_pool(transport=httpx.MockTransport(_mock_upstream), reset_sidecar=True)

            assert client.post(
                "/api/providers",
                headers=HDR,
                json={"id": "prov-ad", "name": "LocalMock", "prefix": "LM", "base_url": "http://127.0.0.1:9351/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
            ).status_code == 200
            assert client.post(
                "/api/legs",
                headers=HDR,
                json={"id": "leg-ad", "provider_id": "prov-ad", "name": "LM-4o", "model_id": "gpt-4o", "max_context": 128000, "allow_context_up_to": 128000, "max_output": 16384, "allow_output_up_to": 16384},
            ).status_code == 200
            assert client.post(
                "/api/legs/leg-ad/keys",
                headers=HDR,
                json={"id": "cred-ad", "label": "k1", "secret": "sk-up-ad-999999"},
            ).status_code == 200
            did = client.post("/api/routing/drafts", headers=HDR, json={}).json()["draft_id"]
            assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "create_template", "args": {"id": "tpl-ad", "name": "Adapt Chain"}}).status_code == 200
            assert client.post(f"/api/routing/drafts/{did}/ops", headers=HDR, json={"tool": "add_leg", "args": {"template_id": "tpl-ad", "leg_id": "leg-ad"}}).status_code == 200
            assert client.post(f"/api/routing/drafts/{did}/commit", headers=HDR, json={"base_version": 1, "summary": "Setup Adapt"}).status_code == 200
            cli_token = client.post("/api/clients", headers=HDR, json={"id": "cli-ad", "name": "dsh-test", "text_tool_template": "tpl-ad"}).json()["token"]
            auth = {"Authorization": f"Bearer {cli_token}"}

            # Adapted GET /models -> /v1/models
            r_models = client.get("/models", headers=auth)
            assert r_models.status_code == 200
            assert r_models.json()["object"] == "list"
            assert r_models.headers.get("x-nh-adapted-path") == "/models -> /v1/models"
            assert r_models.headers.get("x-content-type-options") == "nosniff"

            # Canonical GET /v1/models -> NO x-nh-adapted-path header
            r_canon_models = client.get("/v1/models", headers=auth)
            assert r_canon_models.status_code == 200
            assert "x-nh-adapted-path" not in r_canon_models.headers

            # Adapted POST /chat/completions -> /v1/chat/completions
            r_chat = client.post(
                "/chat/completions",
                headers=auth,
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_chat.status_code == 200
            assert r_chat.headers.get("x-nh-adapted-path") == "/chat/completions -> /v1/chat/completions"

            # Adapted POST /responses, /v1/responses/, /v1/v1/responses, /codex/responses -> reach proxy (NOT 405!)
            for variant in ("/responses", "/v1/responses/", "/v1/v1/responses", "/codex/responses"):
                r_var = client.post(variant, json={"model": "gpt-4o", "input": "hi"})
                assert r_var.status_code == 401, f"Expected proxy 401 (not 405) for {variant}, got {r_var.status_code}"
                assert r_var.headers.get("x-nh-adapted-path") == f"{variant} -> /v1/responses"
                assert r_var.headers.get("x-content-type-options") == "nosniff"

            # Adapted POST /messages & /models/gemini-2.5-pro:generateContent -> reach proxy (401 without key, NOT 405!)
            r_msg = client.post("/messages", json={"model": "gpt-4o", "max_tokens": 16, "messages": [{"role": "user", "content": "hi"}]})
            assert r_msg.status_code == 401
            assert r_msg.headers.get("x-nh-adapted-path") == "/messages -> /v1/messages"

            r_gem = client.post("/models/gemini-2.5-pro:generateContent", json={"contents": []})
            assert r_gem.status_code == 401
            assert r_gem.headers.get("x-nh-adapted-path") == "/models/gemini-2.5-pro:generateContent -> /v1beta/models/gemini-2.5-pro:generateContent"

            # Canonical POST /v1/chat/completions -> NO x-nh-adapted-path header
            r_canon_chat = client.post(
                "/v1/chat/completions",
                headers=auth,
                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
            )
            assert r_canon_chat.status_code == 200
            assert "x-nh-adapted-path" not in r_canon_chat.headers

            # UI /, /health, /api/* remain untouched without x-nh-adapted-path
            for p in ("/", "/health", "/api/routing/state"):
                r_ok = client.get(p)
                assert r_ok.status_code == 200
                assert "x-nh-adapted-path" not in r_ok.headers
                assert r_ok.headers.get("x-content-type-options") == "nosniff"

            # Unknown POST /not-an-endpoint -> 405 JSONResponse + logs NH_HTTP_METHOD_NOT_ALLOWED
            r_405 = client.post("/not-an-endpoint", headers={"x-trace-id": "trc-405-probe"}, json={"x": 1})
            assert r_405.status_code == 405
            assert r_405.json() == {"detail": "Method Not Allowed"}
            assert "x-nh-adapted-path" not in r_405.headers

            # Registered /v1/models with wrong method POST -> 405 with Allow + logs NH_HTTP_METHOD_NOT_ALLOWED
            r_partial_405 = client.post("/v1/models", json={})
            assert r_partial_405.status_code == 405
            assert "GET" in r_partial_405.headers.get("allow", "")

        # After TestClient exit, AsyncSqliteLogWriter flushed all diagnostic events
        with read_transaction(db_path) as rx:
            diags = query_diagnostic_events(rx, event_code="NH_HTTP_METHOD_NOT_ALLOWED")["items"]
        paths_logged = {(d.get("context") or {}).get("path") for d in diags}
        assert "/not-an-endpoint" in paths_logged
        assert "/v1/models" in paths_logged
        assert all(d["source"] == "http_spa_static" for d in diags)
        assert any(d.get("trace_id") == "trc-405-probe" for d in diags)
    finally:
        reset_bridge_pool()



