"""Unit tests for L3_protocol_bridge/upstream_http_probe."""
from __future__ import annotations

import asyncio
import httpx
import pytest

from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool, reset_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
from app.atoms.L3_protocol_bridge.upstream_http_probe import probe_http_get_json, probe_target_http, send_upstream_attempt


async def test_history_uses_actual_rc11_payload_before_send():
    from protocol_bridge import RequestTranslation
    from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context

    collector = RequestEventCollector()
    observed = []

    def handler(request):
        observed.append([e['context']['history_model_turns'] for e in collector.snapshot()])
        return httpx.Response(400 if len(observed) == 1 else 200, json={})

    tx = RequestTranslation({'input': [{'type': 'reasoning'}, {'role': 'user'}]}, 'openai_responses')
    recovered = RequestTranslation({'input': [{'role': 'user'}]}, 'openai_responses')
    base = 'https://93.184.216.34'
    with bind_log_context(collector=collector, request_id='req-one', attempt_no=1):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await send_upstream_attempt(client, base + '/v1/responses', {}, tx.payload, False,
                ExecutionOptions(ssrf_resolve_dns=False), tx=tx, base_url=base, base_headers={}, target_model='gpt-5',
                recovery_fn=lambda *args, **kwargs: recovered)
    assert result[1] == 200 and observed == [[1], [1, 0]]
    assert [e['attempt_no'] for e in collector.snapshot()] == [1, 2]


async def test_buffer_and_request_charge_only_actual_send_after_preparation():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget, bounded_send
    budget = RequestBudget(ContinuityPolicy(max_dispatches=1), 0, lambda: 0)
    budget.begin('p', 'l', False)
    recovery = StreamRecoveryBudget(StreamRecoveryPolicy('x', global_default=True, max_retries=0))
    opts = ExecutionOptions(continuity=budget, stream_recovery_budget=recovery, ssrf_resolve_dns=False)
    observed = []

    def handler(request):
        observed.append((budget.dispatches, recovery.attempts))
        raise httpx.ConnectError('offline', request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        blocked = await bounded_send(send_upstream_attempt, recovery, client, 'http://169.254.169.254', {}, {}, True, opts)
        assert blocked[1] == 0 and budget.dispatches == recovery.attempts == 0
        failed = await bounded_send(send_upstream_attempt, recovery, client, 'https://93.184.216.34', {}, {}, True, opts)
        assert isinstance(failed[4], httpx.ConnectError)
    assert observed == [(1, 1)]


@pytest.mark.parametrize('stream', [True, False])
@pytest.mark.parametrize('status', [400,401,403,429])
def test_http_client_error_headers_survive_read_failure(status, stream):
    closed = []

    class BrokenErrorBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{'
            raise httpx.ReadError('connection interrupted')

        async def aclose(self):
            closed.append(True)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda req: httpx.Response(status, stream=BrokenErrorBody()))) as client:
            return await send_upstream_attempt(client, 'https://93.184.216.34/v1/responses', {}, {}, stream,
                ExecutionOptions(ssrf_resolve_dns=False, pin_dns_ip=False))
    result = asyncio.run(run())
    assert result[1] == status and isinstance(result[4], httpx.ReadError)
    assert closed == [True]


def test_probe_http_get_json_and_probe_target_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
        if req.url.path.endswith("/balance"):
            return httpx.Response(200, json={"balance_vnd": 42000.0})
        return httpx.Response(404)

    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(_handler), reset_sidecar=True)
    try:
        async def _run() -> tuple[dict[str, object], dict[str, object]]:
            body, ms = await probe_http_get_json("http://127.0.0.1:9999/v1/models", {}, 5.0, "sk-1")
            assert ms >= 0.0
            res = await probe_target_http(
                {"base_url": "http://127.0.0.1:9999/v1", "protocol": "openai", "balance_api_path": "/balance"},
                "sk-1",
                "api_key",
                5.0,
                check_balance=True,
            )
            return body, res

        body, res = asyncio.run(_run())
        assert body["data"][0]["id"] == "gpt-5"
        assert res["ok"] is True
        assert res["models"] == ["gpt-5"]
        assert res["balance_vnd"] == 42000.0
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_send_upstream_attempt_success_and_ssrf_block(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")

    async def _run() -> tuple[int, int, float]:
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"id": "ok"}))
        async with httpx.AsyncClient(transport=transport) as client:
            res_ok = await send_upstream_attempt(
                client,
                "http://127.0.0.1:9999/v1/chat/completions",
                {"Authorization": "Bearer k"},
                {"model": "gpt-5"},
                False,
                ExecutionOptions(ssrf_resolve_dns=False),
            )
            if res_ok[0] is not None:
                await res_ok[0].aclose()

            res_ssrf = await send_upstream_attempt(
                client,
                "http://169.254.169.254/latest/meta-data",
                {},
                {},
                False,
                ExecutionOptions(ssrf_resolve_dns=False),
            )
            return res_ok[1], res_ssrf[1], res_ssrf[10]

    st_ok, st_ssrf, ms_ssrf = asyncio.run(_run())
    assert st_ok == 200
    assert st_ssrf == 0
    assert ms_ssrf == 0.0


def test_m7_r2_bug8_probe_http_get_json_redacts_before_slicing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    secret = "opaque-straddle-secret-999"
    body = ("z" * 290) + secret + ("w" * 50)
    init_bridge_pool(BridgePoolConfig(), transport=httpx.MockTransport(lambda _r: httpx.Response(401, text=body)), reset_sidecar=True)
    try:
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            asyncio.run(probe_http_get_json("http://127.0.0.1:9999/v1/models", {}, 5.0, secret))
        assert secret not in str(exc_info.value)
    finally:
        reset_bridge_pool(reset_sidecar=True)


def test_send_upstream_attempt_and_probe_record_elapsed_latency_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")

    class _SlowTimeoutTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.025)
            raise httpx.ReadTimeout("timed out", request=request)

    async def _run_attempt() -> tuple[int, BaseException | None, float]:
        async with httpx.AsyncClient(transport=_SlowTimeoutTransport()) as client:
            res = await send_upstream_attempt(
                client,
                "http://127.0.0.1:9999/v1/chat/completions",
                {"Authorization": "Bearer k"},
                {"model": "gpt-5"},
                False,
                ExecutionOptions(ssrf_resolve_dns=False),
            )
            return res[1], res[4], res[10]

    st, net_exc, att_ms = asyncio.run(_run_attempt())
    assert st == 0
    assert isinstance(net_exc, httpx.ReadTimeout)
    assert att_ms >= 10.0

    init_bridge_pool(BridgePoolConfig(), transport=_SlowTimeoutTransport(), reset_sidecar=True)
    try:
        probe_res = asyncio.run(
            probe_target_http(
                {"base_url": "http://127.0.0.1:9999/v1", "protocol": "openai"},
                "sk-1",
                "api_key",
                5.0,
            )
        )
        assert probe_res["ok"] is False
        assert probe_res["latency_ms"] >= 10.0
    finally:
        reset_bridge_pool(reset_sidecar=True)
