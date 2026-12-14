"""Independent offline acceptance: MockTransport, synthetic SSE, isolated SQLite.

No Harness source/configuration changes, live databases or provider calls.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import replace

import httpx
import pytest
from cryptography.fernet import Fernet
from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage, reset_turn_usage_store
from app.atoms.L2_domain.error_script_custom_rules import clear_all_failure_streaks
from app.atoms.L2_domain.stream_health_guard import clear_stream_health_state
from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions, get_active_stream_count, reset_stream_semaphores
from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route
from tests.sdk.stream_recovery_fixture import RecordingSidecar, TrackedStream, live_wire, response_frames


@pytest.fixture(autouse=True)
def isolated_ram(monkeypatch):
    monkeypatch.setenv("NH_STREAM_RECOVERY_POLICIES", "[]")
    reset_turn_usage_store()
    reset_stream_semaphores()
    clear_stream_health_state()
    clear_all_failure_streaks()
    yield
    reset_turn_usage_store()
    reset_stream_semaphores()
    clear_stream_health_state()
    clear_all_failure_streaks()


def policy(**kwargs):
    return StreamRecoveryPolicy("acceptance", client_ids=("cli-acceptance",), **kwargs)


@pytest.fixture
def observed_stream_translators(monkeypatch):
    from importlib import import_module
    from protocol_bridge import create_stream_translator

    observed = []

    def record_translator(*args, **kwargs):
        translator = create_stream_translator(*args, **kwargs)
        observed.append((translator._tap_passthrough, dict(kwargs.get("unalias_tools") or {})))
        return translator

    for atom in ("stream_buffered_recovery", "stream_live_sse"):
        module = import_module(f"app.atoms.L3_protocol_bridge.{atom}.atom")
        monkeypatch.setattr(module, "create_stream_translator", record_translator)
    return observed


class OfflineExchange:
    def __init__(self, tmp_path, *, scripts, policies=None, legs=None, provider_extra=None):
        self.key = Fernet.generate_key()
        self.db = tmp_path / "acceptance.sqlite"
        init_database(self.db)
        self.snap, self.cli = _make_snapshot_route(aead_key=self.key, client_id="cli-acceptance", legs_spec=legs or [
            {"leg_id": "sticky", "protocol": "openai_responses", "base_url": "https://93.184.216.34",
             "model_id": "gpt-5", "provider_pcaps": {"origin_protocol": "openai_responses"},
             "provider_extra": provider_extra or {}}])
        self.scripts, self.requests, self.streams = scripts, [], []
        self.sidecar = RecordingSidecar()
        self.options = ExecutionOptions(aead_key=self.key, db_path=self.db, ssrf_resolve_dns=False,
            pin_dns_ip=False, refresh_snapshot=False, stream_recovery_policies=policies)
        self.payload = {"model": "router", "stream": True, "input": [
            {"role": "user", "content": [{"type": "input_text", "text": "synthetic acceptance"}]},
        ], "include": ["reasoning.encrypted_content"], "prompt_cache_key": "synthetic-cache-identity",
            "max_output_tokens": 1024}

    async def handler(self, request):
        index = len(self.requests)
        self.requests.append((str(request.url), dict(request.headers), request.content))
        assert index < len(self.scripts), "Unexpected extra network attempt"
        script = self.scripts[index]
        if isinstance(script, httpx.Response):
            return script
        stream = script if isinstance(script, TrackedStream) else TrackedStream(script)
        self.streams.append(stream)
        return httpx.Response(200, headers={"content-type": "text/event-stream", "x-request-id": f"synthetic-{index}"},
            stream=stream)

    async def run(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(self.handler)) as http:
            response = await bridge_proxy_request(endpoint_path="/v1/responses", headers={
                "x-session-id": "session-acceptance", "x-turn-id": "turn-acceptance"}, payload=self.payload,
                client=self.cli, snapshot=self.snap, request_id="req-acceptance", db_path=self.db,
                http_client=http, sidecar=self.sidecar, options=self.options)
            wire = b"".join([chunk async for chunk in response.stream_iter]) if response.stream_iter else b"".join(response.chunks)
            return response, wire

    def assert_closed(self):
        assert self.streams and all(stream.closed == 1 for stream in self.streams)
        assert get_active_stream_count() == 0


@pytest.mark.parametrize("tap", [False, True])
def test_live_reasoning_120_deltas_one_terminal_no_completion(tap):
    wire = asyncio.run(live_wire(tap=tap))
    assert wire.count(b"event: response.output_text.delta") == 120
    assert b"response.reasoning_summary_text.delta" in wire
    assert wire.count(b"event: error") == 1
    assert b"502 upstream stream failed" in wire
    assert b"response.failed" not in wire
    assert b"response.completed" not in wire


@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("read_error_message", [
    None,
    "Upstream response stream was interrupted",
    "Synthetic response body ended unexpectedly",
], ids=["upstream_error", "upstream_stream_read_error-exact", "upstream_stream_read_error-alternate"])
@pytest.mark.parametrize('activation', ['policy', 'provider'])
def test_buffer_failed_text_tools_sidecar_excluded_success_identity_only(
    tmp_path, tap, read_error_message, observed_stream_translators, activation,
):
    failed = response_frames(marker="FAILED_ONLY", tools=True)
    if read_error_message is not None:
        terminal = {"type": "error", "sequence_number": 0, "code": "upstream_stream_read_error",
                    "message": read_error_message, "param": None}
        failed[-1] = f"event: error\ndata: {json.dumps(terminal)}\n\n".encode()
    good = response_frames(marker="SUCCESS_ONLY", success=True, tools=True)
    exchange = OfflineExchange(tmp_path, scripts=[failed, good],
        policies=(policy(),) if activation == 'policy' else None,
        provider_extra={'buffered_stream_recovery': True} if activation == 'provider' else None)
    exchange.payload["input"].insert(0, {"type": "reasoning", "id": "rs_previous",
        "encrypted_content": "ENC_PREVIOUS_SYNTHETIC", "summary": []})
    if not tap:
        exchange.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
                                       "parameters": {"type": "object", "properties": {}}}]
        for frames in (failed, good):
            frames[:] = [frame.replace(b'"synthetic_tool"', b'"pb_alias_web_search"') for frame in frames]
    response, wire = asyncio.run(exchange.run())
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})] * 2
    assert response.ok and response.is_stream
    assert len(exchange.requests) == 2
    assert b"FAILED_ONLY" not in wire and b"call_FAILED_ONLY" not in wire
    assert b"ENC_FAILED_ONLY" not in wire
    assert b"SUCCESS_ONLY" in wire and wire.count(b"response.completed") >= 1
    assert response.usage.input_tokens == 100 and response.usage.output_tokens == 20
    assert response.usage.cached_tokens == 80 and response.usage.total_tokens == 120
    first, second = exchange.requests
    assert first == second  # URL, all identity headers, exact serialized payload
    payload = json.loads(first[2])
    assert payload["prompt_cache_key"] == "synthetic-cache-identity"
    assert payload["include"] == ["reasoning.encrypted_content"]
    assert any(item.get("encrypted_content") == "ENC_PREVIOUS_SYNTHETIC" for item in payload["input"])
    events = [json.loads(line[6:]) for line in wire.decode().splitlines() if line.startswith("data: {")]
    success_calls = [event for event in events if event.get("type") == "response.output_item.added"
        and event.get("item", {}).get("type") == "function_call"]
    assert len(success_calls) == 1 and success_calls[0]["item"]["call_id"] == "call_SUCCESS_ONLY"
    assert success_calls[0]["item"]["name"] == ("synthetic_tool" if tap else "web_search")
    if not tap:
        assert payload["tools"][0]["name"] == "pb_alias_web_search"
        assert b"pb_alias_web_search" not in wire
    argument_deltas = [event["delta"] for event in events if event.get("type") == "response.function_call_arguments.delta"]
    assert json.loads("".join(argument_deltas)) == {"synthetic": True}
    done_calls = [event for event in events if event.get("type") == "response.output_item.done"
        and event.get("item", {}).get("type") == "function_call"]
    assert len(done_calls) == 1 and json.loads(done_calls[0]["item"]["arguments"]) == {"synthetic": True}
    attempts = response.attempts
    assert [(a.leg_id, a.cred_id) for a in attempts] == [("sticky", "sticky-c0")] * 2
    assert attempts[0].status_code == 502 and attempts[1].status_code == 200
    assert attempts[0].key_fingerprint == attempts[1].key_fingerprint
    with sqlite3.connect(exchange.db) as conn:
        rows = conn.execute("SELECT status_code,input_tokens,output_tokens,cached_tokens,prefix_hash FROM request_logs").fetchall()
        assert len(rows) == 1 and rows[0][:4] == (200, 100, 20, 80)
        assert rows[0][4]
        assert conn.execute("SELECT count(*) FROM request_attempts").fetchone()[0] == 2
    counts = get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance")
    assert counts.leg_used("sticky") == 1 and counts.cred_used("sticky-c0") == 1
    # The failed reasoning ciphertext must never become a usable sidecar entry.
    assert exchange.sidecar.writes
    assert all(b"FAILED_ONLY" not in blob for _, blob in exchange.sidecar.writes)
    assert any(b"SUCCESS_ONLY" in blob for _, blob in exchange.sidecar.writes)
    exchange.assert_closed()


@pytest.mark.parametrize("error", [
    {"code": "invalid_api_key", "message": "Invalid API key, downstream502"},
    {"code": "insufficient_quota", "message": "Quota exceeded, downstream502"},
    {"code": "content_policy_violation", "message": "Policy rejected, downstream502"},
    {"code": "invalid_request_error", "message": "Invalid request, downstream502"},
])
def test_nontransient_never_retries_or_commits(tmp_path, error):
    exchange = OfflineExchange(tmp_path, scripts=[response_frames(error=error, tools=True)], policies=(policy(),))
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and len(exchange.requests) == 1
    assert not wire and response.usage is None and len(exchange.sidecar) == 0
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    with sqlite3.connect(exchange.db) as conn:
        row = conn.execute("SELECT status_code,input_tokens,output_tokens,cached_tokens FROM request_logs").fetchone()
        assert row[0] >= 400 and row[1:] == (0, 0, 0)
    exchange.assert_closed()


@pytest.mark.parametrize("policies", [(), (StreamRecoveryPolicy("other", client_ids=("other",)),)])
@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("read_error_message", [
    None,
    "Upstream response stream was interrupted",
    "Synthetic response body ended unexpectedly",
], ids=["upstream_error", "upstream_stream_read_error-exact", "upstream_stream_read_error-alternate"])
def test_policy_off_remains_live_no_network_retry(
    tmp_path, policies, tap, read_error_message, observed_stream_translators,
):
    failed = response_frames(tools=True)
    if read_error_message is not None:
        terminal = {"type": "error", "sequence_number": 0, "code": "upstream_stream_read_error",
                    "message": read_error_message, "param": None}
        failed[-1] = f"event: error\ndata: {json.dumps(terminal)}\n\n".encode()
    exchange = OfflineExchange(tmp_path, scripts=[failed], policies=policies)
    if not tap:
        exchange.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
                                       "parameters": {"type": "object", "properties": {}}}]
        failed[:] = [frame.replace(b'"synthetic_tool"', b'"pb_alias_web_search"') for frame in failed]
    response, wire = asyncio.run(exchange.run())
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})]
    assert response.is_stream and len(exchange.requests) == 1
    if not tap:
        assert json.loads(exchange.requests[0][2])["tools"][0]["name"] == "pb_alias_web_search"
        assert b"pb_alias_web_search" not in wire and b'"web_search"' in wire
    assert b"FAILED_ONLY" in wire and b"502 upstream stream failed" in wire
    assert wire.count(b"event: error") == 1
    errors = [json.loads(line[6:]) for line in wire.decode().splitlines() if line.startswith("data: {")
              and json.loads(line[6:]).get("type") == "error"]
    assert len(errors) == 1 and errors[0]["code"] == "server_error"
    if read_error_message is not None:
        assert errors[0]["upstream_code"] == "upstream_stream_read_error"
        assert read_error_message in errors[0]["message"]
    assert b"response.completed" not in wire and b"[DONE]" not in wire
    assert not exchange.sidecar.writes and len(exchange.sidecar) == 0
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    with sqlite3.connect(exchange.db) as conn:
        assert conn.execute("SELECT status_code,input_tokens,output_tokens,cost_vnd FROM request_logs").fetchall() == [
            (502, 0, 0, 0.0)]
        assert conn.execute("SELECT count(*) FROM request_attempts").fetchone()[0] == 1
    exchange.assert_closed()


def test_policy_off_86089_byte_lifecycle_tap_commits_before_read_error(tmp_path):
    message = "Upstream response stream was interrupted"
    frames = response_frames()
    created = json.loads(frames[0].split(b"data: ", 1)[1])
    created["response"]["synthetic_padding"] = ""
    prelude = f"event: response.created\ndata: {json.dumps(created)}\n\n".encode()
    created["response"]["synthetic_padding"] = "x" * (86089 - len(prelude))
    prelude = f"event: response.created\ndata: {json.dumps(created)}\n\n".encode()
    assert len(prelude) == 86089
    terminal = {"type": "error", "sequence_number": 0, "code": "upstream_stream_read_error",
                "message": message, "param": None}
    # No reasoning/text/tool delta: the oversized lifecycle alone opens the live shield in tap mode.
    exchange = OfflineExchange(tmp_path, scripts=[[prelude, *frames[1:3],
        f"event: error\ndata: {json.dumps(terminal)}\n\n".encode()]], policies=())
    response, wire = asyncio.run(exchange.run())
    assert response.is_stream and len(exchange.requests) == 1
    assert wire.startswith(prelude)
    assert b"response.output_text.delta" not in wire and b"response.reasoning_summary_text.delta" not in wire
    assert wire.count(b"event: error") == 1
    error = json.loads(wire.split(b"event: error\ndata: ", 1)[1])
    assert error["code"] == "server_error" and error["upstream_code"] == "upstream_stream_read_error"
    assert error["message"] == f"502 upstream stream failed: {message}"
    assert b"response.completed" not in wire and b"[DONE]" not in wire
    assert not exchange.sidecar.writes
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    exchange.assert_closed()


@pytest.mark.parametrize("kind", ["bytes", "time", "retry"])
def test_limits_fail_closed_without_buffer_content(tmp_path, kind):
    kwargs = {"bytes": {"max_bytes": 100}, "time": {"max_duration_s": 0.2}, "retry": {"max_retries": 0}}[kind]
    script = TrackedStream(response_frames(), delay=0.3) if kind == "time" else response_frames()
    exchange = OfflineExchange(tmp_path, scripts=[script], policies=(policy(**kwargs),))
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and response.usage is None
    # The request-wide deadline may expire during preparation before HTTP on a busy host.
    assert len(exchange.requests) in ((0, 1) if kind == "time" else (1,))
    assert len(exchange.sidecar) == 0
    assert f"buffer_{'byte' if kind == 'bytes' else kind}_limit" in json.dumps(response.body)
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    assert get_active_stream_count() == 0
    if exchange.requests:
        exchange.assert_closed()


def test_cancel_during_buffer_closes_socket_and_prevents_retry(tmp_path):
    async def run():
        entered, resume = asyncio.Event(), asyncio.Event()
        script = TrackedStream(response_frames(), pause=(entered, resume))
        exchange = OfflineExchange(tmp_path, scripts=[script], policies=(policy(),))
        task = asyncio.create_task(exchange.run())
        await asyncio.wait_for(entered.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(exchange.requests) == 1 and len(exchange.sidecar) == 0
        assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
        exchange.assert_closed()
    asyncio.run(run())


def test_fallback_remains_subject_to_output_gate(tmp_path):
    legs = [{"leg_id": leg, "protocol": "openai_responses", "model_id": "gpt-5",
        "base_url": "https://93.184.216.34", "provider_pcaps": {"origin_protocol": "openai_responses"}}
        for leg in ("sticky", "too-small")]
    exchange = OfflineExchange(tmp_path, scripts=[response_frames(), response_frames()],
        policies=(policy(max_retries=2),), legs=legs)
    smaller = replace(exchange.snap.legs_by_id["too-small"], max_output=100, allow_output_up_to=100)
    exchange.snap = replace(exchange.snap, legs_by_id={**exchange.snap.legs_by_id, "too-small": smaller})
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire
    assert len(exchange.requests) == 2
    assert all(attempt.leg_id == "sticky" for attempt in response.attempts if attempt.attempt_kind == "upstream_call")
    assert any(attempt.leg_id == "too-small" and attempt.attempt_kind == "gate_blocked" for attempt in response.attempts)
    assert len(exchange.sidecar) == 0
    exchange.assert_closed()


@pytest.mark.parametrize("tap", [False, True])
def test_buffer_consumer_both_modes_discards_failed_crypto_and_tools(tap):
    from app.atoms.L3_protocol_bridge.stream_buffered_recovery import consume_upstream_stream
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget
    from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities
    from tests.atoms.test_L3_stream_and_response_bridge import _make_open_stream

    sc = RecordingSidecar()
    os_obj, released, _ = _make_open_stream(chunks=response_frames(tools=True),
        up_proto="openai_responses", src_proto="openai_responses",
        payload={"input": "synthetic", "stream": True})
    if not tap:
        os_obj.effective_tx = replace(os_obj.effective_tx, tool_alias_map={"pb_unused": "unused"})
    result = asyncio.run(consume_upstream_stream(os_obj, src_proto="openai_responses", session_id="synthetic",
        sidecar=sc, client_caps=resolve_client_capabilities("openai_responses"), bridge_to_json=False,
        recovery=StreamRecoveryBudget(policy())))
    assert not result.ok and not result.chunks and result.usage is None
    assert not sc.writes and len(sc) == 0 and released["n"] == 1
    assert (result.wire_trace["client_stream"] is None) is tap
    assert any(anomaly["code"] == "non_monotonic_sequence_number"
        for anomaly in result.wire_trace["upstream_stream"]["anomalies"])


@pytest.mark.parametrize("status,error", [
    (401, {"code": "invalid_api_key", "message": "Invalid API key, quoted 502"}),
    (429, {"code": "insufficient_quota", "message": "Quota exceeded, quoted 502"}),
    (400, {"code": "invalid_request_error", "message": "Invalid request, quoted 502"}),
    (503, {"code": "content_policy_violation", "message": "Content policy rejected, quoted 502"}),
])
def test_http_nontransient_never_retries_even_gateway_503(tmp_path, status, error):
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(status, json={"error": error})], policies=(policy(),))
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and len(exchange.requests) == 1
    assert response.usage is None and not exchange.sidecar.writes and get_active_stream_count() == 0


@pytest.mark.parametrize("activation", ["live-default", "policy", "provider-toggle"],
                         ids=["live-default", "policy", "provider-toggle"])
def test_http_401_never_retries_across_recovery_activation(tmp_path, activation):
    policies = (policy(max_retries=2, max_duration_s=300),) if activation == "policy" else None
    provider_extra = {"buffered_stream_recovery": True} if activation == "provider-toggle" else None
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(401,
        json={"error": {"code": "invalid_api_key", "message": "Invalid API key"}})],
        policies=policies, provider_extra=provider_extra)
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and len(exchange.requests) == 1
    assert response.usage is None and not exchange.sidecar.writes and get_active_stream_count() == 0


@pytest.mark.parametrize("status", [400, 401, 403, 429])
def test_http_denial_status_survives_later_body_timeout(tmp_path, status):
    class TimedOutBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{'
            raise httpx.ReadTimeout("connection interrupted")

        async def aclose(self):
            self.closed = True

    body = TimedOutBody()
    body.closed = False
    exchange = OfflineExchange(tmp_path, scripts=[httpx.Response(status, stream=body)], policies=(policy(),))
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and len(exchange.requests) == 1
    assert response.status_code == status
    assert response.usage is None and not exchange.sidecar.writes and body.closed
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    assert get_active_stream_count() == 0


@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("code,status", [
    ("authentication_error", 401), ("insufficient_quota", 429), ("invalid_request_error", 400),
])
def test_buffer_structured_denial_beats_conflicting_timeout_status(tmp_path, tap, code, status):
    error = {"code": code, "status_code": 504, "message": "provider rejected"}
    exchange = OfflineExchange(tmp_path, scripts=[response_frames(error=error, tools=True)], policies=(policy(),))
    if not tap:
        exchange.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
            "parameters": {"type": "object", "properties": {}}}]
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and len(exchange.requests) == 1
    assert response.status_code == status
    assert response.usage is None and not exchange.sidecar.writes
    assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    exchange.assert_closed()


@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("explicit_status", [False, True], ids=["unknown", "explicit-504"])
def test_buffer_numeric_terminal_status_preserves_positive_transient_evidence(tmp_path, tap, explicit_status):
    error = {"message": "provider rejected"}
    if explicit_status:
        error["status_code"] = 504
    failed = response_frames(error=error, terminal_event="error")
    good = response_frames(marker="SUCCESS_ONLY", success=True)
    exchange = OfflineExchange(tmp_path, scripts=[failed, good], policies=(policy(),))
    if not tap:
        exchange.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
            "parameters": {"type": "object", "properties": {}}}]
    response, wire = asyncio.run(exchange.run())
    assert len(exchange.requests) == (2 if explicit_status else 1)
    assert response.ok is explicit_status
    if explicit_status:
        assert exchange.sidecar.writes
        stored = b"".join(data for _, data in exchange.sidecar.writes)
        assert b"FAILED_ONLY" not in stored and b"SUCCESS_ONLY" in stored
        assert b"FAILED_ONLY" not in wire and b"SUCCESS_ONLY" in wire
        assert exchange.requests[0] == exchange.requests[1]
        assert [(a.leg_id, a.cred_id) for a in response.attempts] == [("sticky", "sticky-c0")] * 2
    else:
        assert not wire and response.usage is None and not exchange.sidecar.writes
        assert get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance").leg_used("sticky") == 0
    exchange.assert_closed()


def test_request_total_byte_budget_carries_across_retry(tmp_path):
    failed = response_frames()
    good = response_frames(marker="SUCCESS_ONLY", success=True)
    # Every attempt fits alone; combined upstream+translated bytes exceed this total.
    budget = 2 * max(sum(map(len, failed)), sum(map(len, good))) + 1024
    exchange = OfflineExchange(tmp_path, scripts=[failed, good], policies=(policy(max_bytes=budget),))
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and not wire and len(exchange.requests) == 2
    assert "buffer_byte_limit" in json.dumps(response.body)
    assert not exchange.sidecar.writes and response.usage is None
    exchange.assert_closed()


def test_fallback_success_only_after_sticky_retry(tmp_path):
    legs = [{"leg_id": leg, "protocol": "openai_responses", "model_id": "gpt-5",
        "base_url": "https://93.184.216.34", "provider_pcaps": {"origin_protocol": "openai_responses"}}
        for leg in ("sticky", "fallback")]
    exchange = OfflineExchange(tmp_path, scripts=[response_frames(), response_frames(),
        response_frames(marker="SUCCESS_ONLY", success=True)], policies=(policy(max_retries=2),), legs=legs)
    response, wire = asyncio.run(exchange.run())
    assert response.ok and len(exchange.requests) == 3
    assert [attempt.leg_id for attempt in response.attempts] == ["sticky", "sticky", "fallback"]
    assert b"FAILED_ONLY" not in wire and b"SUCCESS_ONLY" in wire
    assert exchange.requests[0] == exchange.requests[1]
    exchange.assert_closed()
