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


def test_prepare_attempt_wire_forwards_hook_ua_and_headers() -> None:
    key = "test-secret-attempt-hook"
    ct = encrypt_secret("sk-hook-secret", key=key)
    prov = {
        "id": "p1",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "auth_mode": "api_key",
        "extra": {"ua_mode": "fallback", "user_agent": "ProvUA/1.0", "extra_headers": {"X-Prov": "p"}},
    }
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    cred = {"id": "c1", "secret_ciphertext": ct, "cred_type": "api_key"}
    cand = type(
        "Cand",
        (),
        {
            "leg": leg,
            "provider": prov,
            "hook_ua_mode": "override",
            "hook_user_agent": "HookUA/2.0",
            "hook_headers": {"X-Prov": "hook", "X-Hook": "yes"},
        },
    )()
    rb = resolve_leg_capabilities(prov, leg)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={"User-Agent": "Cursor/0.45"},
        payload={"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli-1",
        request_id="req-hook-1",
    )
    opts = ExecutionOptions(aead_key=key, inbound_headers={"User-Agent": "Cursor/0.45"})
    _tr, _url, hdrs, _pay, _us, _dp, bh, _iid = prepare_attempt_wire(
        inbound=inbound, rb=rb, cand=cand, cred=cred, endpoint_path="/v1/chat/completions",
        media_payload=None, sc=None, opts=opts, secrets=[], warnings=[], eff_iid="l1:c1",
    )
    assert hdrs["User-Agent"] == "HookUA/2.0"
    assert bh["User-Agent"] == "HookUA/2.0"
    assert hdrs["X-Prov"] == "hook" and hdrs["X-Hook"] == "yes"

    _tr_m, _url_m, hdrs_m, _pay_m, _us_m, _dp_m, _bh_m, _iid_m = prepare_attempt_wire(
        inbound=None, rb=None, cand=cand, cred=cred, endpoint_path="/v1/images/generations",
        media_payload={"model": "alias", "prompt": "cat"}, sc=None, opts=opts, secrets=[], warnings=[], eff_iid="l1:c1",
    )
    assert hdrs_m["User-Agent"] == "HookUA/2.0"
    assert hdrs_m["X-Hook"] == "yes"


def test_turn_limit_session_scope_gate_filter_and_reactive_mark() -> None:
    from types import SimpleNamespace
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage, reset_turn_usage_store
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import (
        check_cand_turn_gate,
        classify_and_record_turn_failure,
        filter_cand_turn_creds,
    )

    reset_turn_usage_store()
    prov_sess = {"id": "p-sess", "allow_requests_per_turn": 5, "turn_limit_scope": "session"}
    leg_sess = {"id": "l-sess", "provider_id": "p-sess"}
    cred_sess = {"cred_id": "c-sess", "allow_requests_per_turn": 2, "turn_limit_scope": "session"}
    cand = SimpleNamespace(provider=prov_sess, leg=leg_sess, credentials=(cred_sess,))
    opts_fb = ExecutionOptions(session_id="sess-fb-1", turn_id="", turn_source="fallback")
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-sess-io"), collector=col):
        cls = classify_and_record_turn_failure(
            cand=cand, cid="c-sess", st=429, clean_err="session turn limit reached",
            net_exc=None, ctype="api_key", ts=100.0, opts=opts_fb,
        )
    assert cls.failure_kind == "turn_limit_reached"
    tu = get_turn_usage(None, "sess-fb-1", "any-other-turn", turn_source="header:x-turn-id", now=101.0)
    assert tu.is_provider_exhausted("p-sess", scope="session") is True
    assert any(e["event_code"] == "NH_TURN_LIMIT_REACTIVE" and e["context"]["limit_scope"] == "session" for e in col.snapshot())

    # Even with turn_source="fallback", session-scoped gate & cred filter still block
    ok_g, reason_g = check_cand_turn_gate(cand, opts_fb, 102.0)
    assert ok_g is False and "hết lượt phiên" in reason_g.lower()

    prov_cred_only = {"id": "p-c", "allow_requests_per_turn": None, "turn_limit_scope": "turn"}
    cand_c = SimpleNamespace(provider=prov_cred_only, leg={"id": "l-c"}, credentials=(cred_sess,))
    with bind_log_context(LogCorrelationContext(request_id="req-sess-cred")):
        classify_and_record_turn_failure(
            cand=cand_c, cid="c-sess", st=429, clean_err="session turn limit reached",
            net_exc=None, ctype="api_key", ts=100.0, opts=opts_fb,
        )
    assert filter_cand_turn_creds(cand_c, opts_fb, 102.0) == ()

    # Turn-scoped provider is NOT blocked when turn_source="fallback"
    cand_turn = SimpleNamespace(
        provider={"id": "p-t", "allow_requests_per_turn": 1, "turn_limit_scope": "turn"},
        leg={"id": "l-t"},
        credentials=({"cred_id": "c-t"},),
    )
    assert check_cand_turn_gate(cand_turn, opts_fb, 102.0) == (True, "")
    reset_turn_usage_store()
