"""Offline continuity contract through the routing bridge, transport and temporary SQLite."""
from __future__ import annotations

import asyncio
import copy
import json
import sqlite3
from contextlib import closing

import httpx
import pytest

from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from tests.e2e.conftest import MockUpstreamController, collect_sse_text
from tests.e2e.test_tier1_proxy_4x4_and_security import _protocol_model_and_endpoint
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram, policy  # noqa: F401
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


PROTOCOLS = ("openai", "openai_responses", "anthropic", "gemini_v1beta")
MODES = ("json", "live", "buffered")
COMPLETION = {"openai": b"data: [DONE]", "openai_responses": b"event: response.completed",
              "anthropic": b"event: message_stop", "gemini_v1beta": b'"STOP"'}
LOOP = {"status_code": 400, "json_body": {"error": {
    "type": "invalid_request_error", "code": "request_loop_detected", "message": "Request loop detected",
}}}
RELAY = {"status_code": 400, "json_body": {"error": {
    "type": "upstream_error", "code": "upstream_error", "message": "Upstream request failed",
}}}


class ProtocolExchange(OfflineExchange):
    """Reuse the E2E protocol fixture encoder directly. No server, DNS or sockets."""

    def __init__(self, tmp_path, proto, mode, scripts, *, source=None):
        model, self.path, payload = _protocol_model_and_endpoint(source or proto, stream=mode != "json")
        capabilities = {"origin_protocol": proto}
        if proto == "openai_responses":
            capabilities["require_stream_for_responses"] = False
        legs = [
            {"leg_id": lid, "provider_id": pid, "protocol": proto, "model_id": model,
             "base_url": f"https://93.184.216.{ip}", "provider_pcaps": capabilities,
             "secrets": [f"sk-offline-{lid}-primary", f"sk-offline-{lid}-secondary"]}
            for lid, pid, ip in (("sticky", "relay", 34), ("sibling", "relay", 34), ("backup", "independent", 35))
        ]
        policies = (policy(max_retries=2),) if mode == "buffered" else ()
        super().__init__(tmp_path, scripts=scripts, legs=legs, policies=policies)
        self.payload = payload
        self.upstream = MockUpstreamController()
        self.upstream.script_responses(proto, scripts)
        self.upstream.set_default(proto, text="Only success", usage={
            "input_tokens": 20 if proto == "anthropic" else 100,
            "output_tokens": 20, "cached_tokens": 80, "cache_write_tokens": 0,
        })

    async def handler(self, request):
        self.requests.append((str(request.url), dict(request.headers), request.content))
        status, headers, data, _ = self.upstream._record_and_respond(
            method=request.method, raw_path=request.url.raw_path.decode(),
            raw_headers=request.headers.multi_items(), raw_body=request.content,
        )
        headers["x-request-id"] = f"mock-{len(self.requests)}"
        stream = TrackedStream(data if isinstance(data, list) else [data])
        self.streams.append(stream)
        return httpx.Response(status, headers=headers, stream=stream)

    async def run(self, turn="1"):
        before = copy.deepcopy(self.payload)
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.handler)) as http:
            response = await bridge_proxy_request(
                endpoint_path=self.path, headers={"x-session-id": "session-acceptance", "x-turn-id": turn},
                payload=self.payload, client=self.cli, snapshot=self.snap, request_id=f"req-{turn}",
                db_path=self.db, http_client=http, sidecar=self.sidecar, options=self.options,
            )
            chunks = [chunk async for chunk in response.stream_iter] if response.stream_iter else response.chunks
        assert self.payload == before
        self.assert_closed()
        return response, b"".join(chunks)


def _assert_log(exchange, response, proto, mode, category, expected):
    with closing(sqlite3.connect(exchange.db)) as conn:
        rows = conn.execute("SELECT status_code,outcome_category,src_proto,input_tokens,output_tokens,"
                            "cached_tokens,total_tokens,prefix_hash FROM request_logs").fetchall()
        calls = conn.execute("SELECT leg_id,status_code,dst_proto,provider_request_id FROM request_attempts "
                             "WHERE attempt_kind='upstream_call' ORDER BY attempt_no").fetchall()
        events = conn.execute("SELECT event_code,context_json FROM diagnostic_events "
                              "WHERE source='session_continuity' ORDER BY id").fetchall()
    assert len(rows) == 1 and rows[0][-1]
    tokens = (100, 20, 80, 120) if response.ok else (0, 0, 0, 0)
    assert rows[0][:-1] == (response.status_code, category, proto, *tokens)
    assert calls == [(lid, status, proto, f"mock-{i}") for i, (lid, status) in enumerate(expected, 1)]
    terminal = {"success": "NH_REQUEST_COMPLETED", "recovered": "NH_REQUEST_RECOVERY_SUCCEEDED",
                "final_error": "NH_REQUEST_RECOVERY_EXHAUSTED"}
    assert [code for code, _ in events if code in terminal.values()] == [terminal[category]]
    detail = json.loads(next(data for code, data in events if code == terminal[category]))
    assert (detail["status_code"], detail["recovery_mode"]) == (response.status_code, mode)
    assert detail["retry_count"] == len(expected) - 1 and detail["heartbeat_count"] == 0
    assert detail["semantic_committed"] is response.ok and detail["completed"] is response.ok
    assert "sk-offline-" not in str(events) and "Only success" not in str(events)
    usage = get_turn_usage(exchange.db, response.session_id, response.turn_id)
    for lid in ("sticky", "sibling", "backup"):
        used = int((lid, 200) in expected)
        assert usage.leg_used(lid) == usage.cred_used(lid + "-c0") == used
        assert usage.cred_used(lid + "-c1") == 0


@pytest.mark.parametrize("proto", PROTOCOLS)
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("scenario", ("healthy", "loop", "exhausted", "relay"))
def test_protocol_continuity(tmp_path, proto, mode, scenario):
    scripts = {"healthy": [], "loop": [LOOP], "exhausted": [LOOP, LOOP], "relay": [RELAY]}[scenario]
    exchange = ProtocolExchange(tmp_path, proto, mode, scripts)
    response, wire = asyncio.run(exchange.run())
    exhausted = scenario == "exhausted"
    assert response.status_code == (502 if exhausted else 200)
    assert response.ok is not exhausted
    expected = {
        "healthy": [("sticky", 200)], "loop": [("sticky", 400), ("backup", 200)],
        "exhausted": [("sticky", 400), ("backup", 400)], "relay": [("sticky", 400), ("sticky", 200)],
    }[scenario]
    assert len(exchange.requests) == len(expected)
    assert [req.route_key for req in exchange.upstream.requests] == [proto] * len(expected)
    calls = [a for a in response.attempts if a.attempt_kind == "upstream_call"]
    assert [(a.leg_id, a.cred_id, a.status_code) for a in calls] == [(lid, lid + "-c0", st) for lid, st in expected]
    if scenario == "relay":
        assert exchange.requests[0] == exchange.requests[1]
    if scenario in ("loop", "exhausted"):
        for attempt in calls:
            if attempt.status_code == 400:
                assert attempt.error_wire_shape["error_code"] == "request_loop_detected"
        assert exchange.requests[0][2] == exchange.requests[1][2]
    if exhausted:
        assert not wire and not response.is_stream and response.usage is None
        error = response.body["error"]
        assert error["upstream_code"] == "request_loop_detected"
        if proto == "gemini_v1beta":
            assert (error["code"], error["status"]) == (502, "UNAVAILABLE")
        elif proto == "anthropic":
            assert (response.body["type"], error["type"]) == ("error", "api_error")
        else:
            assert error["type"] == "server_error"
        assert not exchange.sidecar.writes
    elif mode == "json":
        assert not response.is_stream and not wire
        assert "Only success" in json.dumps(response.body)
    else:
        assert response.is_stream and collect_sse_text(wire.decode()) == "Only success"
        assert b"event: error" not in wire and b"request_loop_detected" not in wire
        assert wire.count(COMPLETION[proto]) == 1
    category = "final_error" if exhausted else ("success" if scenario == "healthy" else "recovered")
    _assert_log(exchange, response, proto, mode, category, expected)


@pytest.mark.parametrize("proto", PROTOCOLS)
def test_live_native_terminal_after_semantic_output(tmp_path, proto):
    scripts = [{"sse_chunks": response_frames()}]
    exchange = ProtocolExchange(tmp_path, "openai_responses", "live", scripts, source=proto)
    response, wire = asyncio.run(exchange.run())
    assert response.status_code == 200 and response.is_stream
    assert len(exchange.requests) == 1 and not exchange.sidecar.writes
    assert wire.count(b"FAILED_ONLY.") == 120 and COMPLETION[proto] not in wire
    assert wire.count(b'"upstream_code"') == 1 and b"response.failed" not in wire
    payload = json.loads(wire.rstrip().split(b"data: ")[-1])
    error = payload if proto == "openai_responses" else payload["error"]
    assert error["upstream_code"] == "upstream_error" and error["message"].startswith("502 ")
    if proto == "gemini_v1beta":
        assert (error["code"], error["status"]) == (502, "UNAVAILABLE")
    elif proto == "anthropic":
        assert (payload["type"], error["type"]) == ("error", "api_error")
    else:
        assert error["code"] == "server_error"
    with closing(sqlite3.connect(exchange.db)) as conn:
        assert conn.execute("SELECT outcome_category,status_code,total_tokens FROM request_logs").fetchall() == [
            ("final_error", 502, 0)
        ]


@pytest.mark.parametrize("mode", MODES)
def test_native_encrypted_history_retry_and_issuer_fence(tmp_path, mode):
    exchange = ProtocolExchange(tmp_path, "openai_responses", mode, [RELAY, LOOP])
    exchange.payload["input"].insert(0, {"type": "reasoning", "id": "rs_prev", "encrypted_content": "ENC_PREV", "summary": []})
    exchange.payload["prompt_cache_key"] = "synthetic-cache-key"
    exchange.payload["tools"] = [{"type": "function", "name": "web_search", "parameters": {"type": "object"}}]
    response, wire = asyncio.run(exchange.run())
    assert response.status_code == 502 and not wire
    assert len(exchange.requests) == 2 and exchange.requests[0] == exchange.requests[1]
    assert all(req.org_key == "sk-offline-sticky-primary" for req in exchange.upstream.requests)
    body = exchange.upstream.requests[0].json_body
    assert body["input"][0]["encrypted_content"] == "ENC_PREV"
    assert body["prompt_cache_key"] == "synthetic-cache-key"
    assert body["tools"][0]["name"] == "pb_alias_web_search"
    assert "ENC_PREV" not in json.dumps(response.body)


def test_native_ciphertext_stays_with_original_issuer_during_ordinary_failover(tmp_path):
    missing = {"status_code": 404, "json_body": {"error": {
        "type": "not_found", "code": "model_not_found", "message": "Model not found",
    }}}
    exchange = ProtocolExchange(tmp_path, "openai_responses", "json", [missing])
    exchange.payload["input"].insert(0, {"type": "reasoning", "id": "rs_prev", "encrypted_content": "ENC_PREV", "summary": []})
    response, _ = asyncio.run(exchange.run())
    assert not response.ok and len(exchange.requests) == 1
    assert b"ENC_PREV" in exchange.requests[0][2]
    assert "ENC_PREV" not in json.dumps(response.body)


def test_chat_sidecar_restored_only_for_original_issuer(tmp_path):
    warmup = {"thinking": "mock", "text": "", "omit_text_on_tools": True,
              "tool_calls": [{"id": "call_ping", "name": "ping", "args": {}}]}
    exchange = ProtocolExchange(tmp_path, "openai_responses", "json", [warmup, LOOP], source="openai")
    exchange.payload["tools"] = [{"type": "function", "function": {"name": "ping", "parameters": {"type": "object"}}}]
    first, _ = asyncio.run(exchange.run())
    assert first.ok and exchange.sidecar.writes
    exchange.payload["messages"] += [first.body["choices"][0]["message"],
                                     {"role": "tool", "tool_call_id": "call_ping", "content": "pong"}]
    second, _ = asyncio.run(exchange.run("2"))
    assert second.ok and len(exchange.requests) == 3
    assert [a.leg_id for a in second.attempts if a.attempt_kind == "upstream_call"] == ["sticky", "backup"]
    _, original, backup = exchange.upstream.requests
    assert b"ENC_MOCK" in original.raw_body and b"ENC_MOCK" not in backup.raw_body
    items = backup.json_body["input"]
    assert not any(item.get("type") == "reasoning" for item in items)
    call, = [item for item in items if item.get("type") == "function_call"]
    assert call["call_id"] == "call_ping" and not str(call.get("id", "")).startswith("fc_")
    assert any(w.code == "sidecar_issuer_mismatch" for w in second.warnings)
