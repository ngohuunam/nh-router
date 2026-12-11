"""VISION acceptance: synthetic image history, real tap/replay, SQLite and MockTransport only."""
from __future__ import annotations

import asyncio
import copy
import json
import sqlite3
from dataclasses import replace

import pytest

from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route
from tests.atoms.test_L3_vision_request_diagnostics import _payload
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,
)
from tests.sdk.stream_recovery_fixture import response_frames


def _exchange(tmp_path, *, scripts, buffered=False):
    exchange = OfflineExchange(tmp_path, scripts=scripts, policies=(policy(),) if buffered else ())
    exchange.snap, exchange.cli = _make_snapshot_route(
        aead_key=exchange.key, client_id="cli-acceptance", request_type="VISION", legs_spec=[{
            "leg_id": "sticky", "protocol": "openai_responses", "base_url": "https://93.184.216.34",
            "model_id": "gpt-5", "provider_pcaps": {"origin_protocol": "openai_responses"},
            "ui_caps": {cap: {"supported": True, "mode": "allow"} for cap in ("TEXT", "TOOL", "VISION")},
        }])
    image = _payload()["input"][0]["content"][1]
    exchange.payload["input"].insert(0, {"type": "function_call_output", "call_id": "call-private-image",
                                         "output": [image]})
    return exchange, image["image_url"]


@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered-retry"])
def test_image_history_metadata_persists_with_actual_stream_modes_and_same_identity(
    tmp_path, tap, buffered, observed_stream_translators,
):
    good = response_frames(marker="SUCCESS_ONLY", success=True, tools=True)
    failed = response_frames(marker="FAILED_ONLY", tools=True)
    frames = [failed, good] if buffered else [good]
    exchange, image_url = _exchange(tmp_path, scripts=frames, buffered=buffered)
    if not tap:
        exchange.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
                                       "parameters": {"type": "object", "properties": {}}}]
        for script in frames:
            script[:] = [frame.replace(b'"synthetic_tool"', b'"pb_alias_web_search"') for frame in script]
    original = copy.deepcopy(exchange.payload)
    response, wire = asyncio.run(exchange.run())
    attempts = 2 if buffered else 1
    assert response.ok and len(exchange.requests) == attempts
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})] * attempts
    assert exchange.payload == original and b"SUCCESS_ONLY" in wire and b"FAILED_ONLY" not in wire
    assert response.usage is None if not buffered else (response.usage.input_tokens == 100
                                                      and response.usage.cached_tokens == 80)
    if buffered:
        assert exchange.requests[0] == exchange.requests[1]
    sent = json.loads(exchange.requests[-1][2])
    assert sent["input"][0]["output"][0]["image_url"] == image_url
    assert sent["prompt_cache_key"] == "synthetic-cache-identity"
    assert [(a.leg_id, a.cred_id) for a in response.attempts] == [("sticky", "sticky-c0")] * attempts
    with sqlite3.connect(exchange.db) as conn:
        rows = conn.execute("SELECT attempt_no,context_json FROM diagnostic_events "
                            "WHERE event_code='NH_VISION_REQUEST_METADATA' ORDER BY id").fetchall()
        usage = conn.execute("SELECT input_tokens,cached_tokens FROM request_logs").fetchone()
    contexts = [json.loads(row[1]) for row in rows]
    assert len(contexts) == 1 + 2 * attempts
    assert contexts[0]["stage"] == "inbound" and rows[0][0] is None
    assert all(ctx["image_count"] == 1 and ctx["location_counts"]["tool_result"] == 1 for ctx in contexts)
    assert all(ctx["scan_truncated"] is False and ctx["dimensions_known"] == 1 for ctx in contexts)
    assert [ctx["stage"] for ctx in contexts[1:]] == ["client_req", "upstream_req"] * attempts
    assert all(ctx["budget"]["allow_context_up_to"] == 128000 for ctx in contexts[1:])
    assert all(ctx["budget"]["input_tokens"] is None for ctx in contexts)
    assert usage == (100, 80)
    raw = json.dumps(rows)
    assert image_url not in raw and "call-private-image" not in raw
    assert all(len(row[1].encode()) <= 4096 for row in rows)
    exchange.assert_closed()


def test_context_gate_block_still_has_inbound_image_metadata_without_network(tmp_path):
    exchange, _ = _exchange(tmp_path, scripts=[])
    leg = replace(exchange.snap.legs_by_id["sticky"], allow_context_up_to=1)
    exchange.snap = replace(exchange.snap, legs_by_id={"sticky": leg})
    response, wire = asyncio.run(exchange.run())
    assert not response.ok and response.status_code == 503 and not wire
    assert exchange.requests == [] and response.outcome_category == "gate_blocked_all"
    with sqlite3.connect(exchange.db) as conn:
        rows = conn.execute("SELECT context_json FROM diagnostic_events "
                            "WHERE event_code='NH_VISION_REQUEST_METADATA'").fetchall()
    assert len(rows) == 1
    context = json.loads(rows[0][0])
    assert context["stage"] == "inbound" and context["image_count"] == 1
    assert context["budget"]["routing_estimated_context_tokens"] > 1
