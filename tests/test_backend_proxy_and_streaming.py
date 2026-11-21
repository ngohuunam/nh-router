from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.adapters.normalizer import (
    AnthropicToOpenAIStreamTranslator,
    OpenAIToAnthropicStreamTranslator,
    ResponsesToOpenAIStreamTranslator,
    translate_request,
    translate_response,
)
from app.adapters.upstream import (
    active_stream_count,
    prepare_execution_plan,
    run_upstream_non_stream,
    run_upstream_stream,
)
from app.adapters.upstream_atoms import up_http_pool_and_headers
from app.core.billing_atoms import calculate_attempt_cost, verify_cost_breakdown
from app.core.catalog_atoms.catalog_credential_crud import add_credential_direct
from app.core.catalog_atoms.catalog_leg_crud import create_leg_direct
from app.core.catalog_atoms.catalog_provider_crud import create_provider_direct
from app.core.control_plane import dispatch_agent_tool
from app.core.auth_atoms.invocation_context import InvocationContext
from app.core.routing_engine import build_request_profile, ensure_snapshot
from app.db.db_atoms.schema_ddl import seed_default_state
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def test_protocol_normalization_and_stream_translators() -> None:
    oai_req = {
        "model": "gpt-4o",
        "messages": [
            {"role": "system", "content": "Be concise"},
            {"role": "user", "content": "Hello"},
        ],
        "tools": [
            {"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object", "properties": {}}}}
        ],
        "max_tokens": 1000,
    }
    anth_req = translate_request("openai", "anthropic", oai_req, "claude-sonnet-4-5")
    assert anth_req["model"] == "claude-sonnet-4-5"
    assert anth_req["system"] == "Be concise"
    assert anth_req["tools"][0]["name"] == "get_weather"

    resp_req = translate_request("openai", "openai_responses", oai_req, "gpt-5")
    assert resp_req["instructions"] == "Be concise"
    assert resp_req["tools"][0]["name"] == "get_weather"

    anth_resp = {
        "id": "msg_1",
        "content": [{"type": "text", "text": "Hi there"}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 4},
    }
    oai_resp = translate_response("openai", "anthropic", anth_resp, "claude-sonnet-4-5")
    assert oai_resp["choices"][0]["message"]["content"] == "Hi there"
    assert oai_resp["usage"]["prompt_tokens_details"]["cached_tokens"] == 4

    tr_a2o = AnthropicToOpenAIStreamTranslator("claude-sonnet-4-5")
    c1 = tr_a2o.process_sse_line('data: {"type":"message_start","message":{"id":"m1","usage":{"input_tokens":12,"cache_read_input_tokens":3}}}')
    c2 = tr_a2o.process_sse_line('data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Xin chao"}}')
    c3 = tr_a2o.process_sse_line('data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}')
    assert c1 and "assistant" in c1
    assert c2 and "Xin chao" in c2
    assert c3 and '"finish_reason": "stop"' in c3
    assert tr_a2o.input_tokens == 12 and tr_a2o.cached_tokens == 3 and tr_a2o.output_tokens == 2

    tr_o2a = OpenAIToAnthropicStreamTranslator("gpt-4o")
    a1 = tr_o2a.process_sse_line('data: {"choices":[{"delta":{"content":"Hi"},"finish_reason":null}]}')
    a2 = tr_o2a.process_sse_line("data: [DONE]")
    assert a1 and "content_block_delta" in a1
    assert a2 and "message_stop" in a2

    tr_r2o = ResponsesToOpenAIStreamTranslator("gpt-5")
    r1 = tr_r2o.process_sse_line('data: {"type":"response.output_text.delta","delta":"Ok"}')
    r2 = tr_r2o.process_sse_line('data: {"type":"response.completed","response":{"usage":{"input_tokens":5,"output_tokens":1}}}')
    assert r1 and "Ok" in r1
    assert r2 and "[DONE]" in r2 and tr_r2o.output_tokens == 1


def test_billing_cost_calculation_and_audit() -> None:
    p_topup = {"billing_mode": "topup", "usd_to_vnd": 25000.0}
    leg_tok = {"pricing": {"input_per_1m_usd": 2.0, "output_per_1m_usd": 8.0, "cache_read_per_1m_usd": 0.2}}
    b = calculate_attempt_cost(p_topup, leg_tok, "m1", input_tokens=1000, cached_tokens=500, output_tokens=500)
    audit = verify_cost_breakdown(b)
    assert audit["ok"] is True
    assert b["cost_vnd"] > 0

    b_sub = calculate_attempt_cost({"billing_mode": "subscription"}, leg_tok, "m1", 1000, 0, 500)
    assert b_sub["cost_vnd"] == 0.0 and b_sub["quota_used_delta"] == 1


@pytest.mark.asyncio
async def test_upstream_failover_and_streaming_slot_release(monkeypatch: pytest.MonkeyPatch) -> None:
    st = StorageManager(":memory:")
    with st.transaction() as conn:
        seed_default_state(conn)
    ss = SnapshotStore()
    ctx = InvocationContext(principal="ui_admin", actor_id="test", csrf_verified=True)

    # Allow test mock URL without real DNS lookup
    monkeypatch.setattr(up_http_pool_and_headers, "validate_outbound_url", lambda url, **kw: url)

    # Seed 2 providers + 2 legs + credentials, then add legs to tpl-chuan via draft
    p1 = create_provider_direct(st, ss, ctx, {"id": "p1", "name": "P1", "prefix": "A", "base_url": "https://p1.example/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
    p2 = create_provider_direct(st, ss, ctx, {"id": "p2", "name": "P2", "prefix": "B", "base_url": "https://p2.example/v1", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
    l1 = create_leg_direct(st, ss, ctx, {"provider_id": p1["id"], "model_id": "m1", "protocol": "openai"})
    l2 = create_leg_direct(st, ss, ctx, {"provider_id": p2["id"], "model_id": "m2", "protocol": "openai"})
    add_credential_direct(st, ss, ctx, l1["id"], "api_key", "K1", "sk-test-secret-1111")
    add_credential_direct(st, ss, ctx, l2["id"], "api_key", "K2", "sk-test-secret-2222")

    dr = dispatch_agent_tool(st, ss, ctx, "create_draft", {})
    dispatch_agent_tool(st, ss, ctx, "add_leg", {"draft_id": dr["draft_id"], "template_id": "tpl-chuan", "leg_id": l1["id"]})
    dispatch_agent_tool(st, ss, ctx, "add_leg", {"draft_id": dr["draft_id"], "template_id": "tpl-chuan", "leg_id": l2["id"]})
    dispatch_agent_tool(st, ss, ctx, "commit", {"draft_id": dr["draft_id"], "base_version": dr["base_version"], "summary": "ready"})

    def mock_handler(request: httpx.Request) -> httpx.Response:
        if "p1.example" in str(request.url):
            return httpx.Response(429, text="rate limit with sk-test-secret-1111")
        req_json = json.loads(request.content.decode("utf-8"))
        if req_json.get("stream"):
            sse = b'data: {"choices":[{"delta":{"content":"StreamOK"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
            return httpx.Response(200, content=sse, headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={
            "id": "c1", "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "NonStreamOK"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))
    monkeypatch.setattr("app.adapters.upstream_atoms.up_non_stream_runner.get_shared_client", lambda: mock_client)
    monkeypatch.setattr("app.adapters.upstream_atoms.up_stream_runner.get_shared_client", lambda: mock_client)

    snap = ensure_snapshot(ss, st)
    payload: dict[str, Any] = {"model": "auto", "messages": [{"role": "user", "content": "hello"}]}
    profile = build_request_profile("/v1/chat/completions", payload)
    plan = prepare_execution_plan(snap, st, "cli-assistant", profile)
    assert len(plan["eligible"]) == 2

    status, body = await run_upstream_non_stream(
        st, plan=plan, profile=profile, client_id="cli-assistant", client_protocol="openai", payload=payload
    )
    assert status == 200
    assert body["choices"][0]["message"]["content"] == "NonStreamOK"

    # Verify log recorded and secret sanitized
    with st.read_conn() as conn:
        logs = conn.execute("SELECT * FROM request_logs").fetchall()
        atts = conn.execute("SELECT * FROM request_attempts").fetchall()
        assert len(logs) == 1
        assert len(atts) == 2
        assert "sk-test-secret-1111" not in str(atts[0]["error_message"] or "")

    # Test streaming + B95 slot release
    chunks: list[str] = []
    async for chunk in run_upstream_stream(
        st, plan=plan, profile=profile, client_id="cli-assistant", client_protocol="openai", payload={**payload, "stream": True}
    ):
        chunks.append(chunk)
    assert any("StreamOK" in c for c in chunks)
    assert active_stream_count() == 0
    await mock_client.aclose()
    st.close()
