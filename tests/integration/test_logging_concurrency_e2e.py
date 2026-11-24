"""Integration E2E tests for concurrent logging, AsyncSqliteLogWriter ordering, SSE visibility, and zero-leak invariants."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.atoms.L1_persistence.repo_logs_diagnostics import query_diagnostic_events, query_system_events
from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail, query_request_logs
from app.atoms.L1_persistence.sqlite_tx import read_connection
from app.atoms.L2_domain.error_script_engine import normalize_error_script
from app.atoms.L3_protocol_bridge.bridge_client_pool import init_bridge_pool, reset_bridge_pool
from app.main import create_app

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
UI_DIST_DIR = ROOT_DIR / "ui" / "dist"
HDR = {"Origin": "http://127.0.0.1:8000"}
PROMPT_CANARY = "CANARY_USER_PROMPT_999"
UP_FAIL_SECRET = "sk-up-canary-fail-11111111"
UP_OK_SECRET = "sk-up-canary-ok-22222222"
UP_ANT_SECRET = "sk-up-canary-ant-33333333"
BAD_CLIENT_SECRET = "sk-wrong-token-canary-4444"


def _mock_upstream(request: httpx.Request) -> httpx.Response:
    auth = request.headers.get("authorization", "") + " " + request.headers.get("x-api-key", "")
    if request.url.port == 9455 and UP_FAIL_SECRET in auth:
        return httpx.Response(
            429,
            json={"error": {"message": f"rate limit key {UP_FAIL_SECRET}", "type": "rate_limit_error"}},
        )
    if request.url.port == 9455:
        return httpx.Response(
            200,
            json={
                "id": "cmpl-conc-1",
                "object": "chat.completion",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok-reply"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 5, "total_tokens": 16},
                "provider_canary_drift": {"echo_prompt": PROMPT_CANARY, "echo_secret": UP_OK_SECRET},
            },
        )
    sse_payload = b"".join(
        [
            b'event: message_start\ndata: {"type":"message_start","message":{"id":"msg_1","type":"message","role":"assistant","content":[],"model":"claude-sonnet-4","usage":{"input_tokens":10,"output_tokens":1}}}\n\n',
            b'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n',
            b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}\n\n',
            b'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n',
            b'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":2}}\n\n',
            b'event: message_stop\ndata: {"type":"message_stop"}\n\n',
        ]
    )
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=sse_payload)


def test_concurrent_proxy_retries_sse_ordering_audit_and_zero_secret_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "conc_e2e.db"
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NH_ROUTER_DB", str(db_path))
    monkeypatch.setenv("NH_ROUTER_DAEMON_FILE", str(tmp_path / "daemon.json"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "conc-e2e-secret-key-0123456789ab")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.setenv("NH_BRIDGE_LOG_LEVEL", "DEBUG")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)

    app = create_app(db_path=db_path, ui_dist_dir=UI_DIST_DIR, retention_interval_sec=3600.0)

    async def _run() -> tuple[str, list[tuple[str, bool]]]:
        seen_post_commit: list[tuple[str, bool]] = []
        cli_tok = ""
        try:
            async with app.router.lifespan_context(app):
                assert app.state.log_writer is not None
                init_bridge_pool(transport=httpx.MockTransport(_mock_upstream), reset_sidecar=True)

                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app),
                    base_url="http://127.0.0.1:8000",
                    timeout=10.0,
                ) as client:
                    # 1. Provision providers, legs (429 -> next_leg failover), keys, template, client
                    assert (await client.post(
                        "/api/providers", headers=HDR,
                        json={"id": "prov-oa", "name": "MockOA", "prefix": "OA", "base_url": "http://127.0.0.1:9455/v1",
                              "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/providers", headers=HDR,
                        json={"id": "prov-ant", "name": "MockAnt", "prefix": "AN", "base_url": "http://127.0.0.1:9456",
                              "protocol": "anthropic", "auth_mode": "api_key", "billing_mode": "topup"},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs", headers=HDR,
                        json={"id": "leg-retry", "provider_id": "prov-oa", "name": "Retry4o", "model_id": "gpt-4o",
                              "error_script": normalize_error_script({"429": ["next_leg"], "5xx": ["next_leg"]})},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs", headers=HDR,
                        json={"id": "leg-ok", "provider_id": "prov-oa", "name": "Ok4o", "model_id": "gpt-4o"},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs", headers=HDR,
                        json={"id": "leg-ant", "provider_id": "prov-ant", "name": "Ant4", "model_id": "claude-sonnet-4"},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs/leg-retry/keys", headers=HDR, json={"id": "ck-1", "label": "k1", "secret": UP_FAIL_SECRET},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs/leg-ok/keys", headers=HDR, json={"id": "ck-2", "label": "k2", "secret": UP_OK_SECRET},
                    )).status_code == 200
                    assert (await client.post(
                        "/api/legs/leg-ant/keys", headers=HDR, json={"id": "ck-3", "label": "k3", "secret": UP_ANT_SECRET},
                    )).status_code == 200

                    did = (await client.post("/api/routing/drafts", headers=HDR, json={})).json()["draft_id"]
                    assert (await client.post(
                        f"/api/routing/drafts/{did}/ops", headers=HDR,
                        json={"tool": "create_template", "args": {"id": "tpl-conc", "name": "Conc Chain"}},
                    )).status_code == 200
                    for lid in ("leg-retry", "leg-ok", "leg-ant"):
                        assert (await client.post(
                            f"/api/routing/drafts/{did}/ops", headers=HDR,
                            json={"tool": "add_leg", "args": {"template_id": "tpl-conc", "leg_id": lid}},
                        )).status_code == 200
                    assert (await client.post(
                        f"/api/routing/drafts/{did}/commit", headers=HDR,
                        json={"base_version": 1, "summary": "Setup concurrent test"},
                    )).status_code == 200

                    c_resp = await client.post(
                        "/api/clients", headers=HDR, json={"id": "cli-conc", "name": "ConcCli", "text_tool_template": "tpl-conc"},
                    )
                    assert c_resp.status_code == 200
                    cli_tok = c_resp.json()["token"]

                    # 2. Subscribe to SSE hub to verify post-commit request_logged ordering
                    agen = app.state.sse_hub.stream_events({})
                    await anext(agen)

                    async def _collect_sse() -> None:
                        while len(seen_post_commit) < 10:
                            raw = (await asyncio.wait_for(anext(agen), timeout=8.0)).decode("utf-8")
                            if not raw.startswith("event:"):
                                continue
                            lines = raw.splitlines()
                            ev_name = lines[0].removeprefix("event: ").strip()
                            if ev_name != "request_logged":
                                continue
                            ev_data = json.loads(lines[1].removeprefix("data: "))
                            rid = ev_data["request_id"]
                            with read_connection(db_path) as rx:
                                det = get_request_detail(rx, rid)
                            seen_post_commit.append((rid, det is not None and det["id"] == ev_data["id"]))

                    sse_task = asyncio.create_task(_collect_sse())

                    # 3. Fire 12 concurrent requests (8 failover + 2 streaming + 1 bad auth + 1 bad JSON)
                    tasks = [
                        client.post(
                            "/v1/chat/completions",
                            headers={"Authorization": f"Bearer {cli_tok}", "X-Trace-Id": f"trc-batch-{i:02d}"},
                            json={"model": "gpt-4o", "messages": [{"role": "user", "content": PROMPT_CANARY}]},
                        )
                        for i in range(8)
                    ]
                    tasks.extend(
                        [
                            client.post(
                                "/v1/messages",
                                headers={"x-api-key": cli_tok},
                                json={"model": "claude-sonnet-4", "max_tokens": 32, "stream": True,
                                      "messages": [{"role": "user", "content": PROMPT_CANARY}]},
                            ),
                            client.post(
                                "/v1/messages",
                                headers={"x-api-key": cli_tok},
                                json={"model": "claude-sonnet-4", "max_tokens": 32, "stream": True,
                                      "messages": [{"role": "user", "content": PROMPT_CANARY}]},
                            ),
                            client.post(
                                "/v1/chat/completions",
                                headers={"Authorization": f"Bearer {BAD_CLIENT_SECRET}"},
                                json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
                            ),
                            client.post(
                                "/v1/chat/completions",
                                headers={"Authorization": f"Bearer {cli_tok}", "content-type": "application/json"},
                                content=b"{bad-json",
                            ),
                        ]
                    )
                    resps = await asyncio.gather(*tasks)
                    await asyncio.wait_for(sse_task, timeout=10.0)
                    await agen.aclose()

                    for i, r in enumerate(resps[:8]):
                        assert r.status_code == 200
                        assert r.headers.get("x-request-id", "").startswith("req-")
                        assert r.headers.get("x-trace-id") == f"trc-batch-{i:02d}"
                    assert resps[8].status_code == 200 and resps[9].status_code == 200
                    assert resps[10].status_code == 401
                    assert resps[11].status_code == 400

                    # 4. Query control-plane diagnostic endpoints before shutdown
                    diag_r = await client.get("/api/logs/diagnostics?trace_id=trc-batch-00", headers=HDR)
                    assert diag_r.status_code == 200
                    req0_id = resps[0].headers["x-request-id"]
                    trace_r = await client.get(f"/api/logs/requests/{req0_id}/diagnostics", headers=HDR)
                    assert trace_r.status_code == 200
                    tb = trace_r.json()
                    assert len(tb["attempts"]) == 2
                    assert tb["attempts"][0]["leg_id"] == "leg-retry" and tb["attempts"][0]["status_code"] == 429
                    assert tb["attempts"][1]["leg_id"] == "leg-ok" and tb["attempts"][1]["status_code"] == 200
                    assert tb["request"]["outcome_category"] == "recovered"
        finally:
            reset_bridge_pool()
        return cli_tok, seen_post_commit

    cli_tok, seen_post_commit = asyncio.run(_run())
    assert len(seen_post_commit) == 10
    assert all(ok for _, ok in seen_post_commit), f"SSE fired before commit: {seen_post_commit}"

    with read_connection(db_path) as rx:
        reqs = query_request_logs(rx, page=1, page_size=50)
        assert reqs["total"] == 10
        assert len(query_request_logs(rx, trace_id="trc-batch-03")["items"]) == 1
        diags = query_diagnostic_events(rx, page=1, page_size=200)
        assert {it["event_code"] for it in diags["items"]} >= {"NH_HTTP_AUTH_REJECTED", "NH_HTTP_INVALID_JSON"}
        sys_evs = query_system_events(rx, page=1, page_size=200)
        sys_codes = {it["event_code"] for it in sys_evs["items"]}
        assert {"NH_SYS_STARTUP", "NH_SYS_SHUTDOWN", "NH_CTRL_MUTATION"} <= sys_codes

        all_db_blob = json.dumps(
            {
                "reqs": reqs,
                "diags": diags,
                "sys": sys_evs,
                "raw_reqs": [dict(r) for r in rx.execute("SELECT * FROM request_logs").fetchall()],
                "raw_atts": [dict(r) for r in rx.execute("SELECT * FROM request_attempts").fetchall()],
            },
            default=str,
        )

    main_log = tmp_path / "logs" / "nh-router.jsonl"
    err_log = tmp_path / "logs" / "nh-router-error.jsonl"
    assert main_log.is_file() and err_log.is_file()
    log_text = main_log.read_text(encoding="utf-8") + err_log.read_text(encoding="utf-8")
    for line in main_log.read_text(encoding="utf-8").splitlines():
        if line.strip():
            json.loads(line)

    for forbidden in (PROMPT_CANARY, UP_FAIL_SECRET, UP_OK_SECRET, UP_ANT_SECRET, cli_tok, BAD_CLIENT_SECRET):
        assert forbidden not in all_db_blob
        assert forbidden not in log_text
