"""Regression tests for docs/BUG-AUDIT-0.3.8.md (B01-B13)."""
from __future__ import annotations

import asyncio
import datetime
import json

import pytest

from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.ssrf_ip_policy import SsrfBlockedError, _check_ip_policy, _parse_ip_literal
from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure, next_reset_ts
from app.atoms.L2_domain.error_script_rules import _norm_step
from app.atoms.L3_protocol_bridge.log_event_codec import cap_json_bytes, redact_nested_secrets
from app.atoms.L3_protocol_bridge.outbound_wire_headers import extract_provider_headers
from app.atoms.L3_protocol_bridge.sse_event_hub import SseHub
from app.atoms.L3_protocol_bridge.upstream_exec_types import StreamConcurrencyError, acquire_stream_slot


def test_b01_escaped_quote_secret_not_leaked() -> None:
    out = redact_secrets('{"password":"p\\"ass"}')
    assert "ass" not in out.replace("password", "")


@pytest.mark.parametrize("raw,secret", [
    ("password=hunter2secret", "hunter2secret"),
    ("client_secret=abc123&x=1", "abc123"),
    ("https://u:pw123456@host/x", "pw123456"),
])
def test_b02_plain_kv_and_userinfo_redacted(raw: str, secret: str) -> None:
    assert secret not in redact_secrets(raw)


def test_b02_usage_counters_untouched() -> None:
    assert redact_secrets("max_tokens=5 ok") == "max_tokens=5 ok"


def test_b04_site_local_ipv6_blocked() -> None:
    ip = _parse_ip_literal("fec0::1")
    with pytest.raises(SsrfBlockedError):
        _check_ip_policy(ip, url="http://[fec0::1]/", hostname="fec0::1", allow_loopback=False, allowlisted=False)


def test_b05_sensitive_keys_by_name() -> None:
    out = redact_nested_secrets({
        "auth_token": "abc", "Cookie": "sid=1", "proxy-authorization": "Basic z", "api_key": 12345,
        "password": {"v": "hunter2"}, "max_tokens": 10,
    })
    assert out["max_tokens"] == 10
    assert all(out[k] == "[REDACTED]" for k in out if k != "max_tokens")


def test_b06_zero_wait_acquires_free_slot() -> None:
    async def _run() -> None:
        release = await acquire_stream_slot(1, 0.0)
        with pytest.raises(StreamConcurrencyError):
            await acquire_stream_slot(1, 0.0)
        release()
        (await acquire_stream_slot(1, 0.0))()

    asyncio.run(_run())


def test_b07_cap_json_bytes_respects_limit() -> None:
    assert len(cap_json_bytes({"a": '"' * 3000}, max_bytes=1000).encode()) <= 1000


def test_b08_unserializable_broadcast_keeps_stream_alive() -> None:
    async def _run() -> None:
        hub = SseHub()
        frames: list[bytes] = []

        async def _consume() -> None:
            async for chunk in hub.stream_events():
                frames.append(chunk)
                if len(frames) == 2:
                    return

        task = asyncio.create_task(_consume())
        await asyncio.sleep(0.05)
        hub.broadcast("request_logged", {"t": datetime.datetime.now()})
        await asyncio.wait_for(task, 2)
        assert b"request_logged" in frames[1]

    asyncio.run(_run())


def test_b09_invalid_header_name_dropped() -> None:
    out = extract_provider_headers({"extra": {"headers": {"X Bad:Name": "v", "X-Good": "ok"}}})
    assert "X Bad:Name" not in out and out["X-Good"] == "ok"


def test_b10_429_insufficient_quota_is_exhausted() -> None:
    body = json.dumps({"error": {"code": "insufficient_quota"}})
    c = classify_upstream_failure(status_code=429, body_text=body, billing_mode="topup")
    assert c.failure_kind == "key_exhausted"
    assert classify_upstream_failure(status_code=429, body_text="slow down").failure_kind == "429"


def test_b11_cooldown_zero_string_rejected() -> None:
    with pytest.raises(Exception, match="seconds"):
        _norm_step("cooldown_key(0s)")


def test_b13_non_numeric_reset_day_defaults() -> None:
    assert next_reset_ts("abc", now=0.0) == next_reset_ts(1, now=0.0)


def test_b03_bad_item_does_not_kill_log_writer(tmp_path) -> None:
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter

    db = tmp_path / "w.db"
    init_database(db)

    async def _run() -> None:
        loop = asyncio.get_running_loop()
        w = AsyncSqliteLogWriter(db, maxsize=20, batch_size=4, flush_interval_ms=20)
        await w.start()
        bad = loop.create_future()
        w.enqueue_request_bundle({"request_id": "bad"}, attempts=[{"attempt_no": "zz"}], done_fut=bad)
        await asyncio.wait_for(bad, 2)
        good = loop.create_future()
        w.enqueue_request_bundle({"request_id": "good", "trace_id": "t", "status_code": 200}, done_fut=good)
        assert isinstance(await asyncio.wait_for(good, 2), int)
        await w.flush_and_close()

    asyncio.run(_run())
