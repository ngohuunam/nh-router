"""Unit tests for L3_protocol_bridge/upstream_attempt_io."""
from __future__ import annotations

import httpx
import pytest

from app.atoms.L0_foundation.crypto_aead import encrypt_secret
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import resolve_leg_capabilities
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.upstream_attempt_io import handle_non_stream_response, prepare_attempt_wire
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, StreamConsumerResult


def test_prepare_attempt_wire_chat_and_media() -> None:
    key = "test-secret-attempt-io"
    ct = encrypt_secret("sk-attempt-secret", key=key)
    prov = {"id": "p1", "protocol": "openai", "base_url": "https://api.openai.com/v1", "auth_mode": "api_key"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    cred = {"id": "c1", "secret_ciphertext": ct, "cred_type": "api_key"}
    cand = type("Cand", (), {"leg": leg, "provider": prov})()
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli-1",
        request_id="req-1",
    )
    secrets: list[str] = []
    warnings: list[object] = []
    tr, url, hdrs, pay, up_st, dst_p, _bh, iid = prepare_attempt_wire(
        inbound=inbound,
        rb=rb,
        cand=cand,
        cred=cred,
        endpoint_path="/v1/chat/completions",
        media_payload=None,
        sc=None,
        opts=ExecutionOptions(aead_key=key),
        secrets=secrets,
        warnings=warnings,  # type: ignore[arg-type]
        eff_iid="l1:c1",
    )
    assert tr is not None
    assert url == "https://api.openai.com/v1/chat/completions"
    assert hdrs["Authorization"] == "Bearer sk-attempt-secret"
    assert up_st is False
    assert dst_p == "openai"
    assert iid == "l1:c1"
    assert "sk-attempt-secret" in secrets

    tr_m, url_m, _hm, pay_m, up_m, _dp_m, _bh_m, _iid_m = prepare_attempt_wire(
        inbound=None,
        rb=None,
        cand=cand,
        cred=cred,
        endpoint_path="/v1/images/generations",
        media_payload={"model": "alias", "prompt": "cat"},
        sc=None,
        opts=ExecutionOptions(aead_key=key),
        secrets=secrets,
        warnings=warnings,  # type: ignore[arg-type]
        eff_iid="l1:c1",
    )
    assert tr_m is None
    assert url_m.endswith("/images/generations")
    assert pay_m["model"] == "gpt-5"
    assert up_m is False


def test_handle_non_stream_response_valid_and_invalid_json() -> None:
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    ok_resp = httpx.Response(200, json={"id": "cmpl-1", "choices": []}, request=req)
    ok, raw_d, bs, st, err, _exc, _eb = handle_non_stream_response(
        ok_resp,
        None,
        None,
        lambda d, _rb, _tx: StreamConsumerResult(True, 200, body=d),
    )
    assert ok is True
    assert st == 200
    assert raw_d == {"id": "cmpl-1", "choices": []}
    assert bs is None
    assert err == ""

    bad_resp = httpx.Response(200, content=b"not-json", request=req)
    ok2, raw2, _bs2, st2, err2, _exc2, _eb2 = handle_non_stream_response(bad_resp, None, None, None)
    assert ok2 is False
    assert raw2 is None
    assert st2 == 502
    assert "Invalid JSON" in err2
    assert isinstance(pytest.raises(Exception), object)


def test_m7_r2_bug8_handle_non_stream_response_redacts_err_body() -> None:
    from protocol_bridge import InvalidProtocolPayloadError

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    ok_resp = httpx.Response(200, json={"id": "bad"}, request=req)
    sec = "opaque-upstream-secret-42"

    def _boom(_d, _rb, _tx):
        raise InvalidProtocolPayloadError(
            f"bad shape using {sec}",
            details={"wire_shape": f"Authorization: Bearer {sec}"},
        )

    ok, _raw, _bs, st, err_txt, _exc, err_body = handle_non_stream_response(
        ok_resp,
        object(),  # type: ignore[arg-type]
        object(),  # type: ignore[arg-type]
        _boom,
        known_secrets=(sec,),
    )
    assert ok is False and st == 502
    assert sec not in err_txt
    assert err_body is not None and sec not in str(err_body)
    assert "[REDACTED]" in str(err_body["wire_shape"])


def test_handle_non_stream_response_html_text_and_json_array_redacted() -> None:
    import json

    sec = "opaque-html-canary-999"
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    html_resp = httpx.Response(200, content=f"<html>gateway error secret={sec}</html>".encode("utf-8"), request=req)
    ok_h, _r1, _b1, st_h, err_h, _e1, body_h = handle_non_stream_response(
        html_resp,
        None,
        None,
        None,
        known_secrets=(sec,),
    )
    assert ok_h is False and st_h == 502
    assert sec not in err_h
    assert body_h is not None and body_h["wire_shape"]["body_kind"] == "text"
    assert sec not in json.dumps(body_h)

    arr_resp = httpx.Response(
        200,
        json=[{"error": {"code": 400, "message": f"bad secret {sec}", "status": "INVALID_ARGUMENT"}}],
        request=req,
    )
    ok_a, _r2, _b2, st_a, err_a, _e2, body_a = handle_non_stream_response(
        arr_resp,
        None,
        None,
        None,
        known_secrets=(sec,),
    )
    assert ok_a is False and st_a == 502
    assert sec not in err_a
    assert body_a is not None and body_a["wire_shape"]["body_kind"] == "json_array"
    assert sec not in json.dumps(body_a)


def test_bug08_bind_attempt_log_context_populates_active_secrets() -> None:
    import json
    import logging

    from app.atoms.L0_foundation.log_correlation import get_active_secrets, get_log_context
    from app.atoms.L3_protocol_bridge.log_event_pipeline import BridgeJsonFormatter
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import bind_attempt_log_context

    key = "test-secret-attempt-ctx"
    custom_sec = "custom-opaque-cred-xyz987"
    cred = {"id": "c1", "secret_ciphertext": encrypt_secret(custom_sec, key=key)}
    secrets: list[str] = []

    with bind_attempt_log_context(1, "L1", "P1", cred, key, secrets):
        assert custom_sec in secrets
        assert custom_sec in get_active_secrets()
        ctx = get_log_context()
        assert ctx is not None and ctx.attempt_no == 1 and ctx.leg_id == "L1" and ctx.provider_id == "P1"
        rec = logging.LogRecord("app.test", logging.WARNING, __file__, 1, f"failed token={custom_sec}", (), None)
        formatted = json.loads(BridgeJsonFormatter().format(rec))
        assert custom_sec not in formatted["message"]
        assert "[REDACTED]" in formatted["message"]

    assert custom_sec not in get_active_secrets()


def test_rem13_sync_attempt_log_context_updates_and_resets() -> None:
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, bind_log_context, get_log_context
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import sync_attempt_log_context

    with sync_attempt_log_context(1) as ctx_none:
        assert ctx_none is None

    with bind_log_context(LogCorrelationContext(request_id="req-sync", trace_id="trc-sync", attempt_no=1, attempt_uid="req-sync:a1")):
        with sync_attempt_log_context(1) as ctx_same:
            assert ctx_same is not None and ctx_same.attempt_no == 1 and ctx_same.attempt_uid == "req-sync:a1"
        with sync_attempt_log_context(2) as ctx_upd:
            assert ctx_upd is not None and ctx_upd.attempt_no == 2 and ctx_upd.attempt_uid == "req-sync:a2"
            assert get_log_context() is ctx_upd
        restored = get_log_context()
        assert restored is not None and restored.attempt_no == 1 and restored.attempt_uid == "req-sync:a1"
