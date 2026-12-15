"""BUG-01 — a resend must re-check live turn usage before it sends. Offline MockTransport, tmp SQLite."""
from __future__ import annotations

import asyncio
from dataclasses import replace

import httpx
import pytest

from app.atoms.L1_persistence.turn_usage_tracker import (
    get_turn_usage,
    mark_turn_exhausted,
    reset_turn_usage_store,
)
from app.atoms.L2_domain.cache_pause import clear_pause_state
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames

SID, TID = "session-acceptance", "turn-acceptance"


@pytest.fixture(autouse=True)
def clean(monkeypatch, isolated_ram):
    monkeypatch.setenv("NH_RESPONSES_REPLAY_CLIENTS", "off")
    monkeypatch.setenv("NH_SESSION_CONTINUITY", '{"default":{"stream":{"mode":"direct"},"max_dispatches":2}}')
    clear_pause_state()
    yield
    reset_turn_usage_store()
    clear_pause_state()


def leg(lid: str, pid: str, **options) -> dict:
    ip = 34 if pid == "P" else 35
    return dict(leg_id=lid, provider_id=pid, protocol="openai_responses",
                base_url=f"https://93.184.216.{ip}", **options)


def exchange(path, failure, *, legs=None):
    return OfflineExchange(path, scripts=[failure, response_frames(marker="OK", success=True)],
                           legs=legs or [leg("A", "P"), leg("B", "Q")])


def set_provider(ex, **options) -> None:
    providers = dict(ex.snap.providers_by_id)
    providers["P"] = replace(providers["P"], **options)
    ex.snap = replace(ex.snap, providers_by_id=providers)


def calls(res) -> list[str]:
    return [a.leg_id for a in res.attempts if a.attempt_kind == "upstream_call"]


def blocked(res) -> list:
    return [a for a in res.attempts if a.attempt_kind == "gate_blocked"]


def usage(ex, turn_id: str = TID):
    return get_turn_usage(ex.db, SID, turn_id)


def answer_handler():
    def answer(_request):
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              stream=TrackedStream(response_frames(marker="OTHER", success=True)))
    return answer


async def other_request(ex, handler, request_id: str, *, turn_id: str = TID):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await bridge_proxy_request(
            endpoint_path="/v1/responses", headers={"x-session-id": SID, "x-turn-id": turn_id},
            payload=ex.payload, client=ex.cli, snapshot=ex.snap, request_id=request_id,
            http_client=http, sidecar=ex.sidecar, options=ex.options,
        )
        if result.stream_iter:
            _ = [chunk async for chunk in result.stream_iter]
        return result


def overlap(ex, *, turn_id: str = TID, before=None):
    """Answer the first upstream attempt only after another request of the same turn finished."""
    handler = ex.handler

    async def handler_with_overlap(request):
        if not ex.requests:
            other = await other_request(ex, answer_handler(), "req-other", turn_id=turn_id)
            assert other.ok and usage(ex, turn_id).provider_used("P") == 1
            if before is not None:
                before()
        return await handler(request)

    return handler_with_overlap


def test_retry_rechecks_provider_turn_limit_and_fails_over(tmp_path) -> None:
    ex = exchange(tmp_path, httpx.Response(503, text="busy"))
    set_provider(ex, max_requests_per_turn=1, allow_requests_per_turn=1)
    ex.handler = overlap(ex)
    res, _ = asyncio.run(ex.run())
    assert (calls(res), usage(ex).provider_used("P")) == (["A", "B"], 1)
    assert [a.leg_id for a in blocked(res)] == ["A"]
    assert blocked(res)[0].gate_reason.startswith("Hết lượt")
    assert res.ok and ".35/" in ex.requests[1][0] and len(ex.requests) == 2
    ex.assert_closed()


def test_retry_rechecks_session_scope_across_turns(tmp_path) -> None:
    ex = exchange(tmp_path, httpx.Response(503, text="busy"))
    set_provider(ex, max_requests_per_turn=1, allow_requests_per_turn=1, turn_limit_scope="session")
    ex.handler = overlap(ex, turn_id="turn-other")
    res, _ = asyncio.run(ex.run())
    assert (calls(res), usage(ex).provider_used("P", scope="session")) == (["A", "B"], 1)
    assert [a.leg_id for a in blocked(res)] == ["A"] and res.ok


def test_stop_policy_returns_400_without_another_send(tmp_path) -> None:
    stop = {"turn_limit": [{"action": "stop"}], "5xx": PRESET_5XX}
    ex = exchange(tmp_path, httpx.Response(503, text="busy"), legs=[leg("A", "P", error_script=stop), leg("B", "Q")])
    set_provider(ex, max_requests_per_turn=1, allow_requests_per_turn=1)
    ex.handler = overlap(ex)
    res, _ = asyncio.run(ex.run())
    assert (res.status_code, calls(res), usage(ex).provider_used("P")) == (400, ["A"], 1)
    assert res.body["error"]["code"] == "session_turn_limit_exceeded"
    assert [a.leg_id for a in blocked(res)] == ["A"]
    assert not ex.streams


def test_next_key_target_exhausted_is_not_resent(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("NH_SESSION_CONTINUITY", '{"default":{"stream":{"mode":"direct"},"max_dispatches":3}}')
    rotate = {"5xx": [{"action": "next_key"}, {"action": "next_leg"}]}
    ex = exchange(tmp_path, httpx.Response(503, text="busy"),
                  legs=[leg("A", "P", secrets=["synthetic-one", "synthetic-two"], error_script=rotate), leg("B", "Q")])
    handler = ex.handler

    async def overlap_key(request):
        if not ex.requests:
            await other_request(ex, answer_handler(), "req-other")
            mark_turn_exhausted(ex.db, SID, TID, scope="credential", entity_id="A-c1", limit_scope="turn")
        return await handler(request)

    ex.handler = overlap_key
    res, _ = asyncio.run(ex.run())
    assert (calls(res), len(ex.requests)) == (["A", "B"], 2)
    assert [(a.leg_id, a.cred_id) for a in blocked(res)] == [("A", "A-c1")]
    assert usage(ex).cred_used("A-c1") == 0 and res.ok
    assert ".35/" in ex.requests[1][0]
    ex.assert_closed()


def test_valid_same_pair_retry_keeps_cache_identity(tmp_path) -> None:
    ex = exchange(tmp_path, httpx.Response(503, text="busy"))
    res, _ = asyncio.run(ex.run())
    assert (calls(res), len(ex.requests)) == (["A", "A"], 2)
    assert not blocked(res) and res.ok and ex.requests[0] == ex.requests[1]
    ex.assert_closed()


PRESET_5XX = [{"action": "retry", "times": 1}, {"action": "next_leg"}]
