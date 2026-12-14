"""Unit tests for L3_protocol_bridge/upstream_exec_types."""
from __future__ import annotations

import asyncio

import httpx
import pytest

from app.atoms.L3_protocol_bridge.upstream_exec_types import (
    AttemptTrace,
    ExecutionOptions,
    StreamConcurrencyError,
    acquire_stream_slot,
    get_active_stream_count,
    reset_stream_semaphores,
)


def test_attempt_trace_and_execution_options_defaults() -> None:
    opts = ExecutionOptions()
    assert opts.unified_stream_errors is False
    assert opts.ssrf_resolve_dns is True
    assert opts.refresh_snapshot is True

    tr = AttemptTrace(
        attempt_no=1,
        leg_id="leg-1",
        provider_id="prov-1",
        model_id="gpt-5",
        status_code=200,
        headers={"X-Custom": "1"},
    )
    d = tr.to_attempt_dict()
    assert d["attempt_no"] == 1
    assert d["leg_id"] == "leg-1"
    assert "headers" not in d


def test_stream_slot_semaphore_acquire_timeout_and_release() -> None:
    reset_stream_semaphores()

    async def _run() -> None:
        assert get_active_stream_count() == 0
        rel = await acquire_stream_slot(limit=1, wait_sec=0.1)
        assert get_active_stream_count() == 1
        with pytest.raises(StreamConcurrencyError):
            await acquire_stream_slot(limit=1, wait_sec=0.02)
        rel()
        rel()
        assert get_active_stream_count() == 0

    asyncio.run(_run())
    reset_stream_semaphores()
    assert httpx.Headers({"x": "1"})["x"] == "1"


def test_m7_r2_imp2_safe_hdrs_strips_cookies_cors_auth_and_control_chars() -> None:
    from app.atoms.L3_protocol_bridge.upstream_exec_types.atom import _safe_hdrs

    hdrs = httpx.Headers(
        [
            ("Set-Cookie", "sid=secret"),
            ("Access-Control-Allow-Origin", "*"),
            ("WWW-Authenticate", "Bearer"),
            ("Location", "https://evil.example"),
            ("Clear-Site-Data", '"cookies"'),
            ("X-Auth-Token", "secret"),
            ("X-Custom-Ok", "hello"),
        ]
    )
    assert _safe_hdrs(hdrs) == {"x-custom-ok": "hello"} or _safe_hdrs(hdrs) == {"X-Custom-Ok": "hello"}


def test_rem08_stream_consumer_result_and_outcome_wire_trace_fields() -> None:
    from app.atoms.L3_protocol_bridge.upstream_exec_types import (
        StreamConsumerResult,
        UpstreamExecutionOutcome,
    )

    default_res = StreamConsumerResult(ok=False, status_code=502)
    assert default_res.error_class == ""
    assert default_res.terminal_error is None
    assert default_res.wire_trace is None

    pop_res = StreamConsumerResult(
        ok=False,
        status_code=502,
        error_class="stream_error",
        terminal_error={"type": "server_error", "message": "boom"},
        wire_trace={"upstream_stream": {"terminal_seen": True}},
    )
    assert pop_res.error_class == "stream_error"
    assert pop_res.terminal_error == {"type": "server_error", "message": "boom"}
    assert pop_res.wire_trace == {"upstream_stream": {"terminal_seen": True}}

    default_out = UpstreamExecutionOutcome(ok=False, status_code=502, outcome_category="final_error")
    assert default_out.stream_wire_trace is None
    pop_out = UpstreamExecutionOutcome(
        ok=False,
        status_code=502,
        outcome_category="final_error",
        stream_wire_trace={"upstream_stream": {"terminal_seen": True}},
    )
    assert pop_out.stream_wire_trace == {"upstream_stream": {"terminal_seen": True}}
