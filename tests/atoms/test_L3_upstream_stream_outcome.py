"""Unit tests for L3_protocol_bridge/upstream_stream_outcome."""
from __future__ import annotations

import asyncio

import httpx
from protocol_bridge import translate_request

from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_engine import PRESET_SCRIPTS, ErrorScriptCursor
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import resolve_leg_capabilities
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, StreamConsumerResult
from app.atoms.L3_protocol_bridge.upstream_stream_outcome import (
    handle_attempt_failure,
    handle_non_stream_success,
    handle_stream_success,
)


def test_handle_non_stream_success_and_attempt_failure() -> None:
    prov = {"id": "p1", "protocol": "openai", "billing_mode": "topup", "reset_day": 1}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    cred = {"id": "c1", "key_fingerprint": "fp1", "masked_value": "sk-•••1", "cred_type": "api_key"}
    cand = type("Cand", (), {"leg": leg, "provider": prov, "gate": GateResult(True), "credentials": [cred]})()
    attempts: list[object] = []
    out = handle_non_stream_success(
        st=200,
        raw_d={"id": "resp-1"},
        bs_res=None,
        cand=cand,
        cred=cred,
        rb=None,
        eff_tx=None,
        eff_iid="l1:c1",
        attempts=attempts,  # type: ignore[arg-type]
        secrets=[],
        warnings=[],
        had_err=False,
        rc11=False,
        e_url="https://api.openai.com/v1/chat/completions",
        e_hdrs={},
        pay={},
        rh={"x-request-id": "rid-1"},
        ms=12.5,
        dst_p="openai",
        cid="c1",
        kfp="fp1",
        kmask="sk-•••1",
        ts=1000.0,
        opts=ExecutionOptions(),
    )
    assert out.ok is True
    assert out.outcome_category == "success"
    assert len(out.attempts) == 1

    cur = ErrorScriptCursor("l1", "c1", 1, ("c1",), 0, 0, 0)
    dec, cls, clean_err, last_st, trace = handle_attempt_failure(
        attempt_no=1,
        cand=cand,
        cid="c1",
        eff_iid="l1:c1",
        kfp="fp1",
        kmask="sk-•••1",
        ctype="api_key",
        gen0=1,
        cur=cur,
        script=PRESET_SCRIPTS["standard"],
        st=429,
        err_txt="rate limit exceeded",
        net_exc=None,
        rh={},
        e_url="https://api.openai.com/v1/chat/completions",
        eff_tx=None,
        e_hdrs={},
        pay={},
        up_st=False,
        ms=5.0,
        dst_p="openai",
        ts=1000.0,
        secrets=[],
        opts=ExecutionOptions(),
        rc11=False,
    )
    assert cls.error_class == "429"
    assert last_st == 502
    assert trace.status_code == 429
    assert dec.directive in ("retry", "next_key", "next_leg", "stop")
    assert "rate limit" in clean_err


def test_handle_stream_success_buffered_consumer() -> None:
    prov = {"id": "p1", "protocol": "openai"}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5"}
    cred = {"id": "c1", "key_fingerprint": "fp1", "masked_value": "sk-•••1"}
    cand = type("Cand", (), {"leg": leg, "provider": prov, "gate": GateResult(True), "credentials": [cred]})()
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(
        {"model": "gpt-5", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        "openai",
        "openai",
        target_model="gpt-5",
        issuer_id="l1:c1",
        session_id="s1",
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    resp = httpx.Response(200, content=b"data: [DONE]\n\n", request=req)
    released = {"n": 0}

    async def _run() -> tuple[bool, object]:
        return (
            await handle_stream_success(
                resp=resp,
                cand=cand,
                cred=cred,
                rb=rb,
                eff_tx=tx,
                eff_iid="l1:c1",
                attempts=[],
                secrets=[],
                warnings=[],
                had_err=False,
                rc11=False,
                e_url="https://api.openai.com/v1/chat/completions",
                e_hdrs={},
                rh={},
                ms=1.0,
                dst_p="openai",
                cid="c1",
                kfp="fp1",
                kmask="sk-•••1",
                ts=1000.0,
                opts=ExecutionOptions(),
                rel=lambda: released.__setitem__("n", released["n"] + 1),
                stream_consumer=lambda _os: asyncio.sleep(0, result=StreamConsumerResult(True, 200, chunks=(b"ok",))),
            )
        )[:2]

    ok, out = asyncio.run(_run())
    assert ok is True
    assert out is not None and out.ok is True  # type: ignore[attr-defined]
    assert released["n"] == 1
