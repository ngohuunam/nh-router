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

from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage
from app.atoms.L2_domain.cache_pause import clear_pause_state, record_pause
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
    def __init__(self, tmp_path, monkeypatch, scripts=INCIDENT, *, buffered=False, provider_buffered=False,
                 tap=False, blocked=(), profile=PROFILE, key_count=2):
        self.now = 0
        self.dispatches = []
        monkeypatch.setenv("NH_SESSION_CONTINUITY", json.dumps(profile))
        module = "app.atoms.L2_domain.session_continuity"
        if find_spec(module) and find_spec(module + ".atom"):
            monkeypatch.setattr(import_module(module + ".atom"), "monotonic", lambda: self.now)
        # Only None lets the resolver read the provider toggle. () explicitly forces live.
        policies = (policy(max_retries=2, max_duration_s=300),) if buffered else None
        super().__init__(tmp_path, scripts=scripts, policies=policies)
        legs = []
        self.routes = {}
        for lid in scripts:
            pid, ip = ("relay", 34) if lid.startswith("XING-") else (lid, 35 if lid == "td-2" else 36)
            keys = [f"sk-offline-{lid}-{i}" for i in range(key_count)]
            self.routes.update({f"Bearer {key}": lid for key in keys})
            caps = {cap: {"supported": True, "mode": "allow"} for cap in ("VISION", "TEXT", "TOOL")}
            if lid in blocked:
                caps["VISION"]["mode"] = "block"
            extra = {"buffered_stream_recovery": True} if provider_buffered and lid == "XING-8" else {}
            legs.append({"leg_id": lid, "provider_id": pid, "base_url": f"https://93.184.216.{ip}",
                         "protocol": "openai_responses", "provider_pcaps": {"origin_protocol": "openai_responses"},
                         "model_id": "gpt-5", "ui_caps": caps, "provider_extra": extra, "secrets": keys})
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
        delay, result = self.scripts[lid][n]
        self.now += delay
        if isinstance(result, httpx.Response):
            status, frames = result.status_code, [result.content]
        elif isinstance(result, dict):
            status, frames = 400, [json.dumps(result).encode()]
        else:
            status, frames = 200, result if result is not None else response_frames(marker=lid, success=True)
        stream = TrackedStream(frames)
        self.streams.append(stream)
        return httpx.Response(status, stream=stream, headers={
            "content-type": "application/json" if status >= 400 else "text/event-stream", "x-request-id": f"offline-{lid}-{n}"})


def _run(exchange, *, failed_status=400):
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
        assert attempts == [(lid, failed_status) for lid, _ in exchange.dispatches[:-1]] + [(exchange.dispatches[-1][0], 200)]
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


@pytest.mark.parametrize('buffered', [False, True], ids=['live', 'buffered'])
@pytest.mark.parametrize('cap', [1, 2, 3])
def test_fast_relay_dispatch_budget(tmp_path, monkeypatch, cap, buffered):
    scripts = {'XING-8': [(1, RELAY)] * 2, 'XING-1': [(1, None)], 'td-2': [], 'FAN-5': [(1, None)]}
    exchange = Incident(tmp_path, monkeypatch, scripts, buffered=buffered, blocked=('td-2',),
                        profile={'default': {'max_dispatches': cap}})
    response, wire = _run(exchange)
    assert exchange.dispatches == [('XING-8', 0), ('XING-8', 1), ('FAN-5', 2)][:cap]
    calls = [a for a in response.attempts if a.attempt_kind == 'upstream_call']
    assert len(calls) == cap == len(exchange.requests)
    assert [(a.leg_id, a.cred_id) for a in calls[:2]] == [('XING-8', 'XING-8-c0')] * min(cap, 2)
    if cap == 3:
        assert response.ok and b'FAN-5' in wire
        assert [a.leg_id for a in response.attempts if a.attempt_kind == 'gate_blocked'] == ['td-2']
    else:
        assert response.status_code == 502 and not wire and not exchange.sidecar.writes
        assert response.body['error']['code'] == 'dispatch_limit'
    end, = _events(exchange, 'NH_REQUEST_RECOVERY_SUCCEEDED' if response.ok else 'NH_REQUEST_RECOVERY_EXHAUSTED')
    assert (end['dispatch_count'], end['same_pair_retry_count'], end['route_change_count']) == (cap, int(cap >= 2), int(cap == 3))
    if cap == 2:
        assert any(e['skipped_candidate_reason'] == 'insufficient_backup_dispatch'
                   for e in _events(exchange, 'NH_REQUEST_DEADLINE_PRESSURE'))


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


def test_blocked_tail_preserves_last_sent_timeout(tmp_path, monkeypatch):
    # BUG-10: attempt-cap timeout ở lần gửi thật cuối phải thắng gate_blocked phía sau.
    exchange = Incident(tmp_path, monkeypatch, scripts={"XING-8": [(11, None)], "td-2": []},
                        blocked=("td-2",), profile={"default": {}, "legs": {"XING-8": 10}}, key_count=1)
    response, wire = _run(exchange)
    assert exchange.dispatches == [("XING-8", 0)]
    assert (response.status_code, response.outcome_category) == (504, "final_error")
    assert not wire and not exchange.sidecar.writes
    calls = [a for a in response.attempts if a.attempt_kind == "upstream_call"]
    assert len(calls) == 1 and calls[0].status_code == 504 and calls[0].error_class == "timeout"
    assert [a.leg_id for a in response.attempts if a.attempt_kind == "gate_blocked"] == ["td-2"]


def test_timeout_then_successful_send_uses_new_result(tmp_path, monkeypatch):
    # BUG-10 đối chứng: lần gửi sau thành công thì kết quả mới thắng timeout cũ.
    exchange = Incident(tmp_path, monkeypatch, scripts={"XING-8": [(11, None)], "td-2": [(1, None)]},
                        profile={"default": {}, "legs": {"XING-8": 10}}, key_count=1)
    response, wire = _run(exchange, failed_status=504)
    assert exchange.dispatches == [("XING-8", 0), ("td-2", 11)] and response.ok and b"td-2" in wire


def test_blocked_tail_without_send_still_gate_blocked_all(tmp_path, monkeypatch):
    # BUG-10 đối chứng: chưa từng gửi thì mọi gate chặn vẫn trả 503 gate_blocked_all.
    exchange = Incident(tmp_path, monkeypatch, scripts={"td-2": []}, blocked=("td-2",), key_count=1)
    response, wire = asyncio.run(exchange.run())
    assert exchange.streams == [] and not exchange.sidecar.writes
    assert exchange.dispatches == [] and not wire
    assert (response.status_code, response.outcome_category) == (503, "gate_blocked_all")


@pytest.mark.parametrize('cap,keys,blocked,third,target', [
    (1, 1, (), False, 'td-2'),
    (2, 1, (), False, 'td-2'),
    (3, 1, (), False, 'td-2'),
    (3, 2, (), False, 'XING-8'),
    (3, 1, ('XING-8',), False, 'XING-1'),
    (3, 1, (), True, 'FAN-5'),
])
def test_reserve_only_for_reachable_backup(tmp_path, monkeypatch, cap, keys, blocked, third, target):
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    scripts = {'td-2': [(1, None)], 'XING-8': [(1, None)], 'XING-1': [(1, None)]}
    if third:
        scripts['FAN-5'] = [(1, None)]
    profile = {'default': dict(PROFILE['default'], max_dispatches=cap), 'providers': {'td-2': 50}}
    exchange = Incident(tmp_path, monkeypatch, scripts, profile=profile, key_count=keys, blocked=blocked)
    clear_pause_state()
    try:
        record_pause('relay', 'XING-8-c0', 1, {'retry-after': '120'})
        response, wire = asyncio.run(exchange.run())
        assert (response.status_code, exchange.dispatches) == (200, [(target, 0)])
        exchange.assert_closed()
        assert target.encode() in wire and exchange.now == 1
        calls = [a.cred_id for a in response.attempts if a.attempt_kind == 'upstream_call']
        assert calls == ['XING-8-c1' if keys == 2 else f'{target}-c0']
        if target == 'td-2':
            assert not _events(exchange, 'NH_REQUEST_DEADLINE_PRESSURE')
            assert not _events(exchange, 'NH_PROVIDER_BUDGET_RESERVED')
    finally:
        clear_pause_state()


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


@pytest.mark.parametrize("tap", [True, False], ids=["tap", "replay"])
@pytest.mark.parametrize("error", [RELAY, LOOP], ids=["relay", "loop"])
def test_incident_provider_toggle_keeps_legacy_dispatch_limit(
    tmp_path, monkeypatch, observed_stream_translators, tap, error,
):  # noqa: F811
    sticky = [(2, error)] * (1 if error == LOOP else 2)
    exchange = Incident(tmp_path, monkeypatch,
        {"XING-8": sticky, "td-2": [(13, None)]}, provider_buffered=True, tap=tap)
    response, wire = _run(exchange)
    if error == RELAY:
        assert exchange.dispatches == [("XING-8", 0), ("XING-8", 2)]
        assert response.status_code == 502 and not wire and not exchange.sidecar.writes
        end, = _events(exchange, "NH_REQUEST_RECOVERY_EXHAUSTED")
        assert (end["recovery_mode"], end["recovery_outcome"]) == ("buffered", "buffer_retry_limit")
        assert not observed_stream_translators
        return
    end, = _events(exchange, "NH_REQUEST_RECOVERY_SUCCEEDED")
    assert end["recovery_mode"] == "buffered"
    assert response.status_code == 200
    assert exchange.dispatches == [("XING-8", 2 * i) for i in range(len(sticky))] + [
        ("td-2", 2 * len(sticky))]
    assert b"td-2" in wire and b"FAILED_ONLY" not in wire
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})]


def _stream_profile(buffered):
    stream = {"mode": "buffered", "provider_ids": ["relay"]} if buffered else {"mode": "direct"}
    return {"default": {**PROFILE["default"], "max_dispatches": 3, "stream": stream}}


@pytest.mark.parametrize("tap", [True, False], ids=["tap", "replay"])
@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered"])
@pytest.mark.parametrize("error", [RELAY, LOOP], ids=["relay", "loop"])
def test_profile_incident_gated_fallback(tmp_path, monkeypatch, observed_stream_translators, tap, buffered, error):  # noqa: F811
    # Keep the legacy toggle on. Neither direct nor buffered should inherit its two-send ceiling.
    sticky = INCIDENT["XING-8"] if error == RELAY else [(2, LOOP)]
    scripts = {"XING-8": sticky, "XING-1": [], "td-2": [], "FAN-5": [(65, None)]}
    exchange = Incident(tmp_path, monkeypatch, scripts, tap=tap, blocked=("td-2",),
                        provider_buffered=True, profile=_stream_profile(buffered))
    response, wire = _run(exchange)
    start = 160 if error == RELAY else 2
    assert exchange.dispatches == [("XING-8", 0), ("XING-8", 94)][:len(sticky)] + [("FAN-5", start)]
    assert response.ok and b"FAN-5" in wire and (response.stream_iter is None) is buffered
    assert [a.leg_id for a in response.attempts if a.attempt_kind == "gate_blocked"] == ["td-2"]
    assert [a.cred_id for a in response.attempts[:len(sticky)]] == ["XING-8-c0"] * len(sticky)
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})]
    end, = _events(exchange, "NH_REQUEST_RECOVERY_SUCCEEDED")
    assert end["recovery_mode"] == ("buffered" if buffered else "live")
    assert end["first_semantic_content_ms"] == (start + 65) * 1000
    assert (end["dispatch_count"], end["same_pair_retry_count"], end["route_change_count"]) == (len(sticky) + 1, len(sticky) - 1, 1)


@pytest.mark.parametrize("tap", [True, False], ids=["tap", "replay"])
@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered"])
@pytest.mark.parametrize("confirmed", [True, False], ids=["inactive", "ambiguous"])
def test_profile_incident_401(tmp_path, monkeypatch, observed_stream_translators, tap, buffered, confirmed):  # noqa: F811
    error = {"code": "USER_INACTIVE", "message": "User account is not active"} if confirmed else {"message": "USER_INACTIVE"}
    scripts = {"XING-8": [(2, httpx.Response(401, json={"error": error}))], "td-2": [], "FAN-5": [(13, None)]}
    exchange = Incident(tmp_path, monkeypatch, scripts, tap=tap, blocked=("td-2",),
                        key_count=1, profile=_stream_profile(buffered))
    response, wire = _run(exchange, failed_status=401)
    if not confirmed:
        assert response.status_code == 401 and not wire and not exchange.sidecar.writes
        assert exchange.dispatches == [("XING-8", 0)] and not observed_stream_translators
        assert response.attempts[0].script_action == "stop"
        return
    assert response.ok and b"FAN-5" in wire and (response.stream_iter is None) is buffered
    assert exchange.dispatches == [("XING-8", 0), ("FAN-5", 2)]
    assert response.attempts[0].script_action == "next_leg"
    assert [a.leg_id for a in response.attempts if a.attempt_kind == "gate_blocked"] == ["td-2"]
    assert observed_stream_translators == [(tap, {} if tap else {"pb_alias_web_search": "web_search"})]


@pytest.mark.parametrize("tap", [True, False], ids=["tap", "replay"])
@pytest.mark.parametrize("buffered", [False, True], ids=["live", "buffered"])
def test_profile_incident_interrupted_tools(tmp_path, monkeypatch, observed_stream_translators, tap, buffered):  # noqa: F811
    def frames(marker, success=False):
        error = {"code": "upstream_stream_read_error", "message": "Upstream response stream was interrupted"}
        data = response_frames(marker=marker, success=success, tools=True, error=error, terminal_event="error")
        return data if tap else [frame.replace(b'"synthetic_tool"', b'"pb_alias_web_search"') for frame in data]

    scripts = {"XING-8": [(2, frames("FAILED_ONLY_1")), (3, frames("FAILED_ONLY_2"))],
               "td-2": [], "FAN-5": [(13, frames("SUCCESS_ONLY", success=True))]}
    exchange = Incident(tmp_path, monkeypatch, scripts, tap=tap, blocked=("td-2",), profile=_stream_profile(buffered))
    translator = (tap, {} if tap else {"pb_alias_web_search": "web_search"})
    if not buffered:
        response, wire = asyncio.run(exchange.run())
        exchange.assert_closed()
        assert response.stream_iter is not None and exchange.dispatches == [("XING-8", 0)]
        assert observed_stream_translators == [translator]
        assert b"FAILED_ONLY_1" in wire and b"SUCCESS_ONLY" not in wire
        assert wire.count(b"event: error") == 1 and b"response.completed" not in wire
        assert not exchange.sidecar.writes
        end, = _events(exchange, "NH_REQUEST_RECOVERY_EXHAUSTED")
        assert (end["status_code"], end["recovery_outcome"]) == (502, "post_commit_failure")
        return

    response, wire = _run(exchange, failed_status=502)
    assert response.ok and response.stream_iter is None
    assert exchange.dispatches == [("XING-8", 0), ("XING-8", 2), ("FAN-5", 5)]
    assert observed_stream_translators == [translator] * 3
    assert [a.leg_id for a in response.attempts if a.attempt_kind == "gate_blocked"] == ["td-2"]
    assert b"FAILED_ONLY" not in wire and b"pb_alias_web_search" not in wire
    events = [json.loads(line[6:]) for line in wire.splitlines() if line.startswith(b"data: {")]
    calls = [e["item"] for e in events if e["type"] == "response.output_item.added" and e["item"]["type"] == "function_call"]
    assert [(item["call_id"], item["name"]) for item in calls] == [("call_SUCCESS_ONLY", "synthetic_tool" if tap else "web_search")]
    assert [e["delta"] for e in events if e["type"] == "response.output_text.delta"] == ["SUCCESS_ONLY."] * 120
    stored = b"".join(data for _, data in exchange.sidecar.writes)
    assert b"FAILED_ONLY" not in stored and b"SUCCESS_ONLY" in stored
    counts = get_turn_usage(exchange.db, "session-acceptance", "turn-acceptance")
    assert counts.leg_used("XING-8") == 0 and counts.leg_used("FAN-5") == 1
    end, = _events(exchange, "NH_REQUEST_RECOVERY_SUCCEEDED")
    assert end["first_semantic_content_ms"] == 18000 and end["dispatch_count"] == 3
