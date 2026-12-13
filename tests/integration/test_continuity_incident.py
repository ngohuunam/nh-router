"""Replay INV-20261213-002 through the real router and isolated SQLite with a virtual clock."""
from __future__ import annotations

import asyncio
import copy
import json
import sqlite3
from contextlib import closing
from importlib import import_module
from importlib.util import find_spec

import httpx
import pytest

from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route
from tests.atoms.test_L3_vision_request_diagnostics import _payload
from tests.integration.test_stream_recovery_contract import (
    OfflineExchange, isolated_ram, observed_stream_translators, policy,  # noqa: F401
)
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


PROFILE = {"default": {"client_idle_timeout_s": 300, "first_content_deadline_s": 285,
                       "transport_margin_s": 15, "independent_provider_reserve_s": 75}}
RELAY = {"error": {"type": "upstream_error", "message": "Upstream request failed"}}
LOOP = {"error": {"type": "invalid_request_error", "code": "request_loop_detected", "message": "Request loop detected"}}
INCIDENT = {"XING-8": [(94, RELAY), (66, RELAY)], "XING-1": [(53, RELAY), (52, RELAY)],
            "XING-2": [(72, None)], "td-2": [(73, None)], "FAN-5": [(65, None)]}


class Incident(OfflineExchange):
    def __init__(self, tmp_path, monkeypatch, scripts=INCIDENT, *, buffered=False, tap=False, blocked=(), profile=PROFILE):
        self.now = 0
        self.dispatches = []
        monkeypatch.setenv("NH_SESSION_CONTINUITY", json.dumps(profile))
        module = "app.atoms.L2_domain.session_continuity"
        if find_spec(module) and find_spec(module + ".atom"):
            monkeypatch.setattr(import_module(module + ".atom"), "monotonic", lambda: self.now)
        policies = (policy(max_retries=2, max_duration_s=300),) if buffered else ()
        super().__init__(tmp_path, scripts=scripts, policies=policies)
        legs = []
        self.routes = {}
        for lid in scripts:
            pid, ip = ("relay", 34) if lid.startswith("XING-") else (lid, 35 if lid == "td-2" else 36)
            keys = [f"sk-offline-{lid}-{i}" for i in range(2)]
            self.routes.update({f"Bearer {key}": lid for key in keys})
            caps = {cap: {"supported": True, "mode": "allow"} for cap in ("VISION", "TEXT", "TOOL")}
            if lid in blocked:
                caps["VISION"]["mode"] = "block"
            legs.append({"leg_id": lid, "provider_id": pid, "base_url": f"https://93.184.216.{ip}",
                         "protocol": "openai_responses", "provider_pcaps": {"origin_protocol": "openai_responses"},
                         "model_id": "gpt-5", "ui_caps": caps, "secrets": keys})
        self.snap, self.cli = _make_snapshot_route(aead_key=self.key, client_id="cli-acceptance",
                                                    request_type="VISION", legs_spec=legs)
        self.payload["input"].insert(0, {"type": "function_call_output", "call_id": "call-offline-image",
                                         "output": [_payload()["input"][0]["content"][1]]})
        if not tap:
            self.payload["tools"] = [{"type": "function", "name": "web_search", "description": "offline",
                                      "parameters": {"type": "object", "properties": {}}}]

    async def handler(self, request):
        lid = self.routes[request.headers["authorization"]]
        n = sum(key == lid for key, _ in self.dispatches)
        self.dispatches.append((lid, self.now))
        self.requests.append((str(request.url), dict(request.headers), request.content))
        assert n < len(self.scripts[lid]), self.dispatches
        delay, error = self.scripts[lid][n]
        self.now += delay
        frames = [json.dumps(error).encode()] if error else response_frames(marker=lid, success=True)
        stream = TrackedStream(frames)
        self.streams.append(stream)
        return httpx.Response(400 if error else 200, stream=stream, headers={
            "content-type": "application/json" if error else "text/event-stream", "x-request-id": f"offline-{lid}-{n}"})


def _run(exchange):
    original = copy.deepcopy(exchange.payload)
    response, wire = asyncio.run(exchange.run())
    assert exchange.payload == original
    exchange.assert_closed()
    if len(exchange.dispatches) > 1 and exchange.dispatches[1][0] == "XING-8":
        assert exchange.requests[0] == exchange.requests[1]
    for _, _, raw in exchange.requests:
        payload = json.loads(raw)
        assert payload["prompt_cache_key"] == original["prompt_cache_key"]
        assert payload["max_output_tokens"] == original["max_output_tokens"]
        assert payload["input"][0]["output"][0]["image_url"] == original["input"][0]["output"][0]["image_url"]
    with closing(sqlite3.connect(exchange.db)) as conn:
        logs = conn.execute("SELECT status_code,request_type,input_tokens,cached_tokens,prefix_hash FROM request_logs").fetchall()
        attempts = conn.execute("SELECT leg_id,status_code FROM request_attempts WHERE attempt_kind='upstream_call' "
                                "ORDER BY attempt_no").fetchall()
    assert len(logs) == 1 and logs[0][-1]
    assert logs[0][:2] == (response.status_code, "VISION")
    assert logs[0][2:4] == ((100, 80) if response.ok else (0, 0))
    if response.ok:
        assert wire.count(b"event: response.completed") == 1 and b"event: error" not in wire
        assert b"response.output_text.delta" in wire
        assert attempts == [(lid, 400) for lid, _ in exchange.dispatches[:-1]] + [(exchange.dispatches[-1][0], 200)]
    return response, wire


def _events(exchange, code):
    with closing(sqlite3.connect(exchange.db)) as conn:
        rows = conn.execute("SELECT context_json FROM diagnostic_events WHERE source='session_continuity' "
                            "AND event_code=? ORDER BY id", (code,)).fetchall()
    return [json.loads(raw) for raw, in rows]


def test_incident_disabled_control_reaches_xing2_at_337s(tmp_path, monkeypatch):
    exchange = Incident(tmp_path, monkeypatch, profile={"default": {"enabled": False}})
    response, wire = _run(exchange)
    assert exchange.dispatches == [("XING-8", 0), ("XING-8", 94), ("XING-1", 160), ("XING-1", 213), ("XING-2", 265)]
    assert response.ok and b"XING-2" in wire and exchange.now == 337
    assert exchange.requests[2] == exchange.requests[3]


@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered"])
@pytest.mark.parametrize("blocked,target,finish", [((), "td-2", 233), (("td-2",), "FAN-5", 225)])
def test_incident_reserves_independent_provider(tmp_path, monkeypatch, buffered, blocked, target, finish):
    exchange = Incident(tmp_path, monkeypatch, buffered=buffered, blocked=blocked)
    response, wire = _run(exchange)
    assert exchange.dispatches == [("XING-8", 0), ("XING-8", 94), (target, 160)], (exchange.dispatches, exchange.now)
    assert exchange.dispatches[-1][1] <= 210
    assert response.ok and target.encode() in wire and exchange.now == finish < 285
    assert [a.leg_id for a in response.attempts if a.attempt_kind == "gate_blocked"] == list(blocked)
    assert [(a.leg_id, a.cred_id) for a in response.attempts[:2]] == [("XING-8", "XING-8-c0")] * 2
    pressure = _events(exchange, "NH_REQUEST_DEADLINE_PRESSURE")
    assert [(p["skipped_leg_id"], p["skipped_candidate_reason"], p["deadline_remaining_ms"]) for p in pressure] == [
        ("XING-1", "provider_reserve", 125000), ("XING-2", "provider_reserve", 125000)]
    selected, = _events(exchange, "NH_PROVIDER_FAILOVER_SELECTED")
    assert (selected["next_provider_id"], selected["request_elapsed_ms"]) == (target, 160000)
    recovered, = _events(exchange, "NH_REQUEST_RECOVERY_SUCCEEDED")
    assert recovered["first_semantic_content_ms"] == finish * 1000
    assert recovered["completed"] and recovered["semantic_committed"]


@pytest.mark.parametrize("blocked", [(), ("td-2", "FAN-5")], ids=["absent", "blocked"])
def test_no_eligible_backup_retains_full_deadline(tmp_path, monkeypatch, blocked):
    # At 265s the last leg has exactly 20s left. Simulate receiving headers at that boundary.
    scripts = {key: value for key, value in INCIDENT.items() if key.startswith("XING-") or key in blocked}
    scripts["XING-2"] = [(20, None)]
    exchange = Incident(tmp_path, monkeypatch, scripts, blocked=blocked)
    response, wire = _run(exchange)
    assert exchange.dispatches == [("XING-8", 0), ("XING-8", 94), ("XING-1", 160), ("XING-1", 213), ("XING-2", 265)]
    assert exchange.now == 285 and response.status_code == 504 and not wire
    assert "deadline" in json.dumps(response.body) and not exchange.sidecar.writes
    exhausted, = _events(exchange, "NH_REQUEST_DEADLINE_EXHAUSTED")
    assert exhausted["cancellation_source"] == "router_deadline"
    assert exhausted["deadline_remaining_ms"] == 0 and not exhausted["semantic_committed"]
    assert not _events(exchange, "NH_PROVIDER_BUDGET_RESERVED")


def test_loop_excludes_all_siblings_and_stops_after_blocked_backup(tmp_path, monkeypatch):
    scripts = {"XING-8": [(2, LOOP)], "XING-1": [], "XING-2": [], "td-2": []}
    exchange = Incident(tmp_path, monkeypatch, scripts, blocked=("td-2",))
    response, wire = _run(exchange)
    assert exchange.dispatches == [("XING-8", 0)]
    assert response.status_code == 502 and "request_loop_detected" in json.dumps(response.body)
    assert not wire and not exchange.sidecar.writes
    event, = _events(exchange, 'NH_UPSTREAM_ROUTE_LOOP')
    assert event['upstream_code'] == 'request_loop_detected' and event['failure_scope'] == 'provider'
    end, = _events(exchange, 'NH_REQUEST_RECOVERY_EXHAUSTED')
    assert end['recovery_outcome'] == 'route_loop' and end['first_upstream_byte_ms'] == 2000


@pytest.mark.parametrize("tap", [True, False], ids=["tap", "replay"])
@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered"])
@pytest.mark.parametrize("error", [RELAY, LOOP], ids=["relay", "loop"])
def test_incident_eight_probes(tmp_path, monkeypatch, observed_stream_translators, tap, buffered, error):  # noqa: F811
    sticky = [(2, error)] * (1 if error == LOOP else 2)
    exchange = Incident(tmp_path, monkeypatch, {"XING-8": sticky, "td-2": [(13, None)]}, buffered=buffered, tap=tap)
    response, wire = _run(exchange)
    assert response.status_code == 200, (response.status_code, exchange.dispatches)
    assert exchange.dispatches == [("XING-8", 2 * i) for i in range(len(sticky))] + [("td-2", 2 * len(sticky))]
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})]
    assert b"td-2" in wire
