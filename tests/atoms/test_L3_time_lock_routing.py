"""Live executor time-lock regression: gate blocks before wire/credential processing."""
import asyncio
import copy
from dataclasses import replace
from datetime import datetime, timezone
from types import MappingProxyType

import httpx
import pytest
from cryptography.fernet import Fernet
from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L2_domain.routing_selector import select_candidate_legs
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions, execute_upstream_request
from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route


@pytest.mark.parametrize("with_fallback", [False, True])
def test_blocked_time_lock_has_zero_upstream_calls_and_no_key_penalty(with_fallback):
    key = Fernet.generate_key()
    specs = [{"leg_id": "blocked", "base_url": "https://93.184.216.34", "model_id": "gpt-4o"}]
    if with_fallback:
        specs.append({"leg_id": "fallback", "base_url": "https://93.184.216.35", "model_id": "gpt-4o"})
    snap, cli = _make_snapshot_route(aead_key=key, legs_spec=specs)
    hook = {"type": "hook", "hook_type": "time_lock", "id": "clock", "mode": "allow",
            "time_windows": [{"start_hour": 9, "end_hour": 11, "tz_offset": 7}]}
    hook = MappingProxyType({**hook, "time_windows": tuple(MappingProxyType(w) for w in hook["time_windows"])})
    tpl = replace(snap.templates[0], items=(hook, *({"type": "leg", "leg_id": s["leg_id"]} for s in specs)))
    snap = replace(snap, templates=(tpl,), templates_by_id={tpl.id: tpl})
    payload = {"model": "router", "messages": [{"role": "user", "content": "stable cache prefix"}]}
    original = copy.deepcopy(payload)
    inbound = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload,
                                    client_id=cli.id, request_id="req-time-lock")
    now = datetime(2026, 1, 1, 4, tzinfo=timezone.utc)
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id, at_utc=now)
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0,
            "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=False, now_ts=now.timestamp()))

    result = asyncio.run(run())
    assert len(seen) == int(with_fallback)
    assert all(req.url.host != "93.184.216.34" for req in seen)
    assert payload == original
    assert all(c.status == "active" and c.cooldown_until == 0 for c in snap.credentials_by_id.values())
    assert result.status_code == (200 if with_fallback else 503)
    if with_fallback:
        assert result.attempts[0].leg_id == "blocked" and result.attempts[0].attempt_kind == "gate_blocked"
        assert result.attempts[1].leg_id == "fallback" and result.attempts[1].attempt_kind == "upstream_call"
