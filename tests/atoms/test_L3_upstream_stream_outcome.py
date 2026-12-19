"""Unit tests for L3_protocol_bridge/upstream_stream_outcome."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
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


@pytest.mark.parametrize('buffered', [True, False])
def test_unified_stream_preserves_script_and_skips_unrelated_streaks(buffered):
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures, reset_cred_failures
    from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget, StreamRecoveryLimit

    budget = StreamRecoveryBudget(StreamRecoveryPolicy('test', global_default=True)) if buffered else None
    opts = ExecutionOptions(stream_recovery_budget=budget, unified_stream_errors=True)
    cid = 'p06-key'
    cand = SimpleNamespace(leg={'id': 'l'}, provider={'id': 'p'}, credentials=({'id': cid}, {'id': 'other'}), gate=GateResult(True))
    custom = {'custom_rules': [{'id': 'rule', 'status_codes': ['4xx'], 'steps': [{'action': 'next_key'}]}]}

    def decide(status, body, script=custom, exc=None):
        reset_cred_failures(cid)
        return handle_attempt_failure(
            attempt_no=1, cand=cand, cid=cid, eff_iid='l:p06-key', kfp='', kmask='', ctype='api_key', gen0=1,
            cur=ErrorScriptCursor('l', cid, 1, (cid,)), script=script, st=status, err_txt=body, net_exc=exc,
            rh={}, e_url='https://example.com', eff_tx=None, e_hdrs={}, pay={}, up_st=True, ms=1, dst_p='openai',
            ts=1, secrets=[], opts=opts, rc11=False,
        )[0]

    inactive = json.dumps({'message': 'x' * 2100, 'code': 'USER_INACTIVE'})
    assert decide(401, inactive).matched_rule_id == 'rule'
    assert decide(401, inactive, PRESET_SCRIPTS['fail_fast']).directive == 'stop'
    assert decide(503, '', PRESET_SCRIPTS['fail_fast']).directive == 'stop'
    assert decide(503, '', {'5xx': [{'action': 'retry', 'delay_ms': 125}]}).retry_delay_ms == 125
    policy_decision = decide(403, 'client_not_allowed')
    assert policy_decision.directive == 'next_key' and policy_decision.matched_rule_id == 'rule'
    assert not policy_decision.mutations and peek_cred_failures(cid, 'l') == 0
    assert decide(403, 'client_not_allowed', PRESET_SCRIPTS['standard']).directive == 'stop'
    for status, body, action in [(401, 'USER_INACTIVE', 'stop'),
                                 (400, 'invalid payload', 'stop'),
                                 (403, 'content_policy_violation', 'stop'), (422, 'bad request', 'stop')]:
        dec = decide(status, body)
        assert dec.directive == action and not dec.mutations and not dec.matched_rule_id
        assert peek_cred_failures(cid, 'l') == 0
    assert decide(401, inactive, exc=httpx.ReadError(inactive)).directive == 'stop'
    if budget:
        budget.limit = StreamRecoveryLimit('byte')
        assert decide(502, 'server_error').directive == 'stop'
    assert peek_cred_failures(cid, 'l') == 0


@pytest.mark.parametrize('status', [404, 405])
@pytest.mark.parametrize('unified', [False, True])
@pytest.mark.parametrize('buffered', [False, True])
def test_http_404_405_preserves_configured_script(tmp_path, status, unified, buffered):
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
    from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget

    budget = StreamRecoveryBudget(StreamRecoveryPolicy('test', global_default=True)) if buffered else None
    opts = ExecutionOptions(db_path=tmp_path / 'unused.sqlite', stream_recovery_budget=budget,
                            unified_stream_errors=unified)
    init_database(opts.db_path)
    cand = SimpleNamespace(leg={'id': 'missing'}, provider={'id': 'p'},
                           credentials=({'id': 'missing-key'}, {'id': 'other'}), gate=GateResult(True))
    script = {'4xx': [{'action': 'next_key'}, {'action': 'next_leg'}]}
    dec, cls, _, last_status, trace = handle_attempt_failure(
        attempt_no=1, cand=cand, cid='missing-key', eff_iid='missing:missing-key', kfp='', kmask='',
        ctype='api_key', gen0=1, cur=ErrorScriptCursor('missing', 'missing-key', 1, ('missing-key',)),
        script=script, st=status, err_txt='model_not_found', net_exc=None, rh={}, e_url='https://example.com',
        eff_tx=None, e_hdrs={}, pay={}, up_st=True, ms=1, dst_p='openai', ts=1, secrets=[], opts=opts, rc11=False,
    )
    assert dec.directive == 'next_key' and dec.next_cred_id == 'other' and not dec.mutations
    assert cls.error_class == '4xx' and not cls.force_next_leg and not cls.force_stop
    assert last_status == trace.status_code == status and trace.script_action == 'next_key'
    assert peek_cred_failures('missing-key', 'missing') == 0


def test_custom_rule_matches_beyond_log_limit_within_4096_window():
    from app.atoms.L2_domain.error_script_engine import normalize_error_script

    cand = SimpleNamespace(leg={'id': 'l'}, provider={'id': 'p'}, credentials=({'id': 'k'},), gate=GateResult(True))
    script = normalize_error_script({'custom_rules': [
        {'id': 'busy', 'body_pattern': 'queue is full', 'status_codes': [503], 'steps': ['next_leg']}]})
    secret = 'sk-bug08-canary-secret'

    def decide(offset: int, *, secret_hit: bool = False, use_script=None):
        body = '.' * offset + secret + ' queue is full'
        dec, _cls, clean, _status, _trace = handle_attempt_failure(
            attempt_no=1, cand=cand, cid='k', eff_iid='l:k', kfp='', kmask='', ctype='api_key', gen0=1,
            cur=ErrorScriptCursor('l', 'k', 1, ('k',)), script=use_script or script, st=503, err_txt=body,
            net_exc=None, rh={}, e_url='https://example.com', eff_tx=None, e_hdrs={}, pay={}, up_st=False,
            ms=1, dst_p='openai', ts=1, secrets=[secret] if secret_hit else [], opts=ExecutionOptions(), rc11=False,
        )
        return dec, clean

    for offset in (1900, 2200, 4000):
        dec, clean = decide(offset)
        assert dec.directive == 'next_leg' and dec.matched_rule_id == 'busy', offset
        assert len(clean) <= 2000
    dec, _clean = decide(4100)
    assert dec.matched_rule_id == '' and dec.directive != 'next_leg'
    dec, clean = decide(1995)
    assert dec.matched_rule_id == 'busy' and len(clean) == 2000
    dec, _clean = decide(2200, secret_hit=True)
    assert dec.matched_rule_id == 'busy'
    regex_script = normalize_error_script({'custom_rules': [
        {'id': 'busy-re', 'body_pattern': 're:queue\\s+is\\s+full', 'status_codes': [503], 'steps': ['next_leg']}]})
    dec, _clean = decide(2200, use_script=regex_script)
    assert dec.matched_rule_id == 'busy-re'
    off_script = normalize_error_script({'custom_rules': [
        {'id': 'off', 'enabled': False, 'body_pattern': 'queue is full', 'status_codes': [503], 'steps': ['next_leg']}]})
    dec, _clean = decide(2200, use_script=off_script)
    assert dec.matched_rule_id == '' and dec.directive != 'next_leg'


def test_live_stream_custom_rule_matches_beyond_log_limit():
    from app.atoms.L2_domain.error_script_engine import normalize_error_script
    cand = SimpleNamespace(leg={'id': 'l'}, provider={'id': 'p'}, credentials=({'id': 'k'},), gate=GateResult(True))
    script = normalize_error_script({'custom_rules': [
        {'id': 'busy', 'body_pattern': 'queue is full', 'status_codes': [400], 'steps': ['next_leg']}]})
    body = json.dumps({'error': {'code': 'upstream_error', 'message': '.' * 2200 + ' queue is full'}})
    dec, _cls, clean, _status, _trace = handle_attempt_failure(
        attempt_no=1, cand=cand, cid='k', eff_iid='l:k', kfp='', kmask='', ctype='api_key', gen0=1,
        cur=ErrorScriptCursor('l', 'k', 1, ('k',)), script=script, st=400, err_txt=body,
        net_exc=None, rh={}, e_url='https://example.com', eff_tx=None, e_hdrs={}, pay={}, up_st=True,
        ms=1, dst_p='openai', ts=1, secrets=[], opts=ExecutionOptions(unified_stream_errors=True), rc11=False,
    )
    assert dec.directive == 'next_leg' and dec.matched_rule_id == 'busy'
    assert len(clean) <= 2000


def test_loop_classifies_before_log_truncation_without_streak():
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures
    from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy
    from app.atoms.L3_protocol_bridge.stream_recovery_budget import StreamRecoveryBudget
    cand = SimpleNamespace(leg={'id': 'loop'}, provider={'id': 'p'}, credentials=({'id': 'key'},), gate=GateResult(True))
    for budget in [None, StreamRecoveryBudget(StreamRecoveryPolicy('test', client_ids=('cli',)))]:
        dec, cls, clean, status, trace = handle_attempt_failure(
            attempt_no=1, cand=cand, cid='key', eff_iid='loop:key', kfp='', kmask='', ctype='api_key', gen0=1,
            cur=ErrorScriptCursor('loop', 'key', 1, ('key',)), script=PRESET_SCRIPTS['standard'], st=400,
            err_txt=json.dumps({'error': {'message': 'x' * 2400, 'code': 'request_loop_detected'}}), net_exc=None,
            rh={}, e_url='https://example.com', eff_tx=None, e_hdrs={}, pay={}, up_st=False, ms=1, dst_p='openai',
            ts=1, secrets=[], opts=ExecutionOptions(stream_recovery_budget=budget), rc11=False,
        )
        assert dec.directive == 'next_leg' and cls.failure_kind == 'upstream_route_loop'
        assert len(clean) <= 2000 and status == 502 and trace.status_code == 400
        assert trace.error_code == 'request_loop_detected' and not dec.mutations
        assert peek_cred_failures('key', 'loop') == 0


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
    assert last_st == 429 and cls.failure_kind == '429'
    assert trace.status_code == 429
    assert dec.directive == 'next_leg' and dec.mutations[0].target_status == 'cooldown'
    assert trace.error_code == 'rate_limit_exceeded'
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


def test_rem08_rem09_handle_stream_success_measures_stream_latency_and_preserves_wire_trace() -> None:
    import json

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
        session_id="s-rem08-09",
    )
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    sec = "sk-rem08-secret-canary-42"

    async def _slow_ok(_os):
        await asyncio.sleep(0.03)
        return StreamConsumerResult(True, 200, chunks=(b"ok",))

    async def _slow_err(_os):
        await asyncio.sleep(0.03)
        return StreamConsumerResult(
            False,
            504,
            error_message="read timeout",
            error_class="timeout",
            terminal_error={"error": {"type": "server_error", "message": f"bad {sec}"}},
            wire_trace={"upstream_stream": {"terminal_seen": True, "frame_count": 1}},
        )

    async def _run_ok():
        resp = httpx.Response(200, content=b"data: [DONE]\n\n", request=req)
        return await handle_stream_success(
            resp=resp, cand=cand, cred=cred, rb=rb, eff_tx=tx, eff_iid="l1:c1",
            attempts=[], secrets=[sec], warnings=[], had_err=False, rc11=False,
            e_url="https://api.openai.com/v1/chat/completions", e_hdrs={}, rh={}, ms=1.0,
            dst_p="openai", cid="c1", kfp="fp1", kmask="sk-•••1", ts=1000.0,
            opts=ExecutionOptions(), rel=lambda: None, stream_consumer=_slow_ok,
        )

    res_ok = asyncio.run(_run_ok())
    assert res_ok[0] is True and res_ok[1] is not None
    assert res_ok[1].attempts[-1].latency_ms >= 20.0
    assert res_ok[7] >= 20.0

    async def _run_err():
        resp = httpx.Response(200, content=b"", request=req)
        return await handle_stream_success(
            resp=resp, cand=cand, cred=cred, rb=rb, eff_tx=tx, eff_iid="l1:c1",
            attempts=[], secrets=[sec], warnings=[], had_err=False, rc11=False,
            e_url="https://api.openai.com/v1/chat/completions", e_hdrs={}, rh={}, ms=1.0,
            dst_p="openai", cid="c1", kfp="fp1", kmask="sk-•••1", ts=1000.0,
            opts=ExecutionOptions(), rel=lambda: None, stream_consumer=_slow_err,
        )

    ok_f, out_f, st_f, err_f, net_f, ew_f, wt_f, total_ms_f = asyncio.run(_run_err())
    assert ok_f is False and out_f is None and st_f == 504
    assert "timeout" in err_f
    assert isinstance(net_f, TimeoutError)
    assert wt_f == {"upstream_stream": {"terminal_seen": True, "frame_count": 1}}
    assert ew_f is not None and ew_f["body_kind"] == "json_object"
    assert sec not in json.dumps(ew_f)
    assert total_ms_f >= 20.0
