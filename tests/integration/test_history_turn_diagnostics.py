"""End-to-end request history observations with temporary SQLite and MockTransport."""
import asyncio
import json
import sqlite3
from contextlib import closing

import pytest

from tests.integration.test_continuity_protocol import LOOP, RELAY, ProtocolExchange
from tests.integration.test_stream_recovery_contract import isolated_ram  # noqa: F401


def history(n, text='private-history'):
    return [{'role': role, 'content': text} for _ in range(n) for role in ('user', 'assistant')] + [
        {'role': 'user', 'content': 'next'}]


def measurements(exchange):
    with closing(sqlite3.connect(exchange.db)) as conn:
        rows = conn.execute("SELECT request_id,attempt_no,context_json FROM diagnostic_events "
                            "WHERE event_code='NH_HISTORY_TURNS' ORDER BY id").fetchall()
    assert 'private-history' not in str(rows) and 'sk-offline' not in str(rows)
    return [(rid, attempt, json.loads(ctx)) for rid, attempt, ctx in rows]


@pytest.mark.parametrize('mode', ['json', 'live', 'buffered'])
@pytest.mark.parametrize('failure', [LOOP, RELAY], ids=['backup', 'retry'])
def test_same_history_across_attempts(tmp_path, mode, failure):
    ex = ProtocolExchange(tmp_path, 'openai_responses', mode, [failure])
    ex.payload['input'] = history(99)
    response, _ = asyncio.run(ex.run())
    assert response.ok and len(ex.requests) == 2
    assert ex.requests[0][2] == ex.requests[1][2]
    rows = measurements(ex)
    assert [(attempt, ctx['stage'], ctx['history_model_turns']) for _, attempt, ctx in rows] == [
        (None, 'inbound', 99), (1, 'upstream_req', 99), (2, 'upstream_req', 99)]
    assert all(ctx['confidence'] == 'observed' for _, _, ctx in rows)
    assert all(ctx['reused'] for _, attempt, ctx in rows if attempt)


async def test_same_session_no_high_water_mark_or_blocking(tmp_path):
    ex = ProtocolExchange(tmp_path, 'openai_responses', 'json', [])
    for index, (n, text) in enumerate([(100, 'private-history'), (100, 'x'), (20, 'x')]):
        ex.payload['input'] = history(n, text)
        assert (await ex.run(str(index)))[0].ok
    assert len(ex.requests) == 3
    assert [ctx['history_model_turns'] for _, attempt, ctx in measurements(ex) if attempt] == [100, 100, 20]


async def test_parallel_requests_with_same_session(tmp_path):
    primary, side = [ProtocolExchange(tmp_path, 'openai_responses', 'json', []) for _ in range(2)]
    primary.payload['input'], side.payload['input'] = history(99), history(3)
    responses = await asyncio.gather(primary.run('main'), side.run('side'))
    assert all(res.ok for res, _ in responses)
    assert sorted((rid, ctx['history_model_turns']) for rid, attempt, ctx in measurements(primary) if attempt) == [
        ('req-main', 99), ('req-side', 3)]


def test_chat_has_no_responses_history_event(tmp_path):
    ex = ProtocolExchange(tmp_path, 'openai', 'json', [])
    assert asyncio.run(ex.run())[0].ok and not measurements(ex)


def test_replay_removes_reasoning_only_turn(tmp_path, monkeypatch):
    from app.atoms.L2_domain.cache_pause import clear_pause_state
    from tests.atoms.test_L3_replay_route import denied, exchange
    from tests.sdk.stream_recovery_fixture import response_frames

    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'cli-acceptance')
    clear_pause_state()
    try:
        ex = exchange(tmp_path, [denied(), response_frames(success=True)])
        ex.payload['input'][1:1] = [
            {'type': 'reasoning', 'id': 'rs_one', 'encrypted_content': 'OPAQUE_B', 'summary': []},
            {'role': 'user', 'content': 'private-history'},
        ]
        assert asyncio.run(ex.run())[0].ok
        assert b'OPAQUE_B' in ex.requests[0][2] and b'OPAQUE_B' not in ex.requests[1][2]
        rows = measurements(ex)
        assert 'OPAQUE_' not in str(rows)
        assert [(ctx['history_model_turns'], ctx['reused']) for _, _, ctx in rows] == [(2, False), (2, True), (1, False)]
    finally:
        clear_pause_state()
