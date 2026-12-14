"""P07 runtime profiles, using a synthetic upstream and a request-local clock."""
import json
from dataclasses import replace

import httpx
import pytest

from app.atoms.L2_domain.continuity_policy import parse_policy
from app.atoms.L2_domain.session_continuity import RequestBudget
from app.atoms.L3_protocol_bridge.upstream_exec_types import get_active_stream_count
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram  # noqa: F401
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


def buffered(tmp_path, scripts, clock=lambda: 0, **options):
    exchange = OfflineExchange(tmp_path, scripts=scripts, **options)
    policy = parse_policy('{"default":{"stream":{"mode":"buffered"},"client_idle_timeout_s":300}}')
    exchange.options = replace(exchange.options, continuity=RequestBudget(policy, 0, clock))
    return exchange


@pytest.mark.parametrize('elapsed', [145, 285])
async def test_only_completion_counts_as_content(tmp_path, elapsed):
    now = 0

    class Timed(TrackedStream):
        async def __aiter__(self):
            nonlocal now
            now = 1
            yield b''.join(self.frames[:-1])
            now = elapsed
            yield self.frames[-1]

    ex = buffered(tmp_path, [Timed(response_frames(marker='OK', success=True, tools=True))], lambda: now)
    response, wire = await ex.run()
    budget = ex.options.continuity
    assert budget.first_byte == 1 and budget.dispatches == 1
    assert response.stream_iter is None
    if elapsed == 145:
        assert response.ok and budget.first_semantic == elapsed and b'call_OK' in wire and ex.sidecar.writes
    else:
        assert response.status_code == 504 and budget.first_semantic is None and not wire and not ex.sidecar.writes
    ex.assert_closed()


@pytest.mark.parametrize('over', [0, 1])
async def test_eight_mib_including_previous_http_failure(tmp_path, over):
    # Tap passes SSE verbatim. The previous HTTP failure contributes upstream bytes only.
    frames = response_frames(marker='OK', success=True, tools=True)
    limit = 8 * 1024 * 1024
    error = b'{"error":{"message":"server error"}}' + b' ' * over
    padding = limit // 2 - sum(map(len, frames)) - len(error) // 2
    frames.insert(0, b':' + b'x' * (padding - 3) + b'\n\n')
    assert 2 * sum(map(len, frames)) + len(error) == limit + over
    ex = buffered(tmp_path, [httpx.Response(503, content=error), frames])
    response, wire = await ex.run()
    assert len(ex.requests) == 2 and ex.requests[0] == ex.requests[1]
    if over:
        assert response.status_code == 502 and response.body['error']['code'] == 'buffer_byte_limit'
        assert not wire and not ex.sidecar.writes and response.usage is None
    else:
        assert response.ok and wire == b''.join(frames) and ex.sidecar.writes
    ex.assert_closed()


@pytest.mark.parametrize('codex', [False, True])
async def test_unsupported_before_dispatch(tmp_path, monkeypatch, codex):
    from app.atoms.L3_protocol_bridge import upstream_http_executor
    if codex:
        legs = [dict(leg_id='codex', protocol='openai_responses', base_url='https://chatgpt.com/backend-api/codex',
                     secrets=[{'secret': 'synthetic', 'cred_type': 'oauth'}])]
        expected = 'buffer_unsupported_credential'
    else:
        legs = None
        expected = 'buffer_requires_upstream_stream'

    def prepare(**kwargs):
        assert not codex, 'Codex must stop before synchronous preparation'
        return None, 'url', {}, {}, False, 'openai', {}, 'issuer'

    monkeypatch.setattr(upstream_http_executor.atom, 'prepare_attempt_wire', prepare)
    ex = buffered(tmp_path, [], legs=legs)
    response, wire = await ex.run()
    assert response.status_code == 400 and expected in json.dumps(response.body)
    assert not wire and not ex.requests and not ex.sidecar.writes and get_active_stream_count() == 0


@pytest.mark.parametrize('setting', [{'stream': {}}, {'enabled': False, 'stream': {'mode': 'buffered'}},
                                     {'stream': {'mode': 'buffered', 'provider_ids': ['elsewhere']}}])
async def test_explicit_profile_suppresses_old_provider_toggle(tmp_path, setting):
    ex = OfflineExchange(tmp_path, scripts=[response_frames(success=True)], provider_extra={'buffered_stream_recovery': True})
    client = replace(ex.cli, continuity_override=setting)
    ex.snap = replace(ex.snap, clients_by_id={client.id: client})
    response, wire = await ex.run()
    assert response.ok and response.stream_iter is not None and b'response.completed' in wire
    ex.assert_closed()
