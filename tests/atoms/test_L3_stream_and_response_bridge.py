"""Tests for L3_protocol_bridge/stream_and_response_bridge (Atom #27)."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, mask_secret
from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_metrics import get_request_detail
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import (
    RoutingSnapshot,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
)
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_engine import PRESET_SCRIPTS
from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities, resolve_leg_capabilities
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.outbound_translator import translate_for_attempt
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import (
    BridgedResponse,
    ShieldedLogFlusher,
    StreamPreByteFailure,
    bridge_proxy_request,
    consume_upstream_stream,
    format_sse_error_event,
    iter_live_sse_stream,
    translate_non_stream_response,
)
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions, OpenUpstreamStream
from protocol_bridge import InMemoryLRUSidecar, InvalidProtocolPayloadError, translate_request
from protocol_bridge.sidecar import load_sidecar_record


class _AsyncChunkStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks

    async def __aiter__(self):
        for c in self._chunks:
            yield c


def _make_open_stream(
    *,
    chunks: list[bytes],
    up_proto: str,
    src_proto: str,
    payload: dict[str, Any],
    model_id: str = "gpt-5",
    leg_id: str = "leg-1",
    cred_id: str = "cred-1",
    pricing: dict[str, Any] | None = None,
    has_prior_error: bool = False,
) -> tuple[OpenUpstreamStream, Any, Any]:
    key = Fernet.generate_key()
    prov = SnapshotProvider(
        id="prov-1", name="Prov", prefix="P", base_url="http://127.0.0.1:9300", protocol=up_proto,
        auth_mode="api_key", billing_mode="topup", status="active", balance_api_path="", poll_interval_sec=300,
        last_balance_vnd=None, quota_unit="tokens", quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0,
        protocol_capabilities={"origin_protocol": up_proto, "require_stream_for_responses": True}, extra={},
    )
    cred = SnapshotCredential(
        cred_id=cred_id, leg_id=leg_id, cred_type="api_key", label="k1",
        secret_ciphertext=encrypt_secret("sk-bridge-secret-1234", key=key),
        masked_value=mask_secret("sk-bridge-secret-1234"), key_fingerprint=fingerprint_secret("sk-bridge-secret-1234"),
        key_generation=1, oauth_email="", oauth_refresh_ciphertext="", oauth_expires_at=0.0,
        status="active", cooldown_until=0.0, sort_order=0,
    )
    leg = SnapshotLeg(
        id=leg_id, provider_id="prov-1", name=leg_id, model_id=model_id, enabled=True, entity_revision=1,
        key_generation=1, capabilities={"TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"}},
        catalog_capabilities={}, protocol_capabilities={}, max_context=128000, allow_context_up_to=128000,
        max_output=16384, allow_output_up_to=16384, time_windows=(), error_script_preset="standard",
        error_script=PRESET_SCRIPTS["standard"], pricing=pricing or {"currency": "USD", "input_per_1m": 1.0, "output_per_1m": 2.0, "cached_per_1m": 0.25},
        credentials=(cred,),
    )
    rb = resolve_leg_capabilities(prov, leg)
    tx = translate_request(payload, src_proto, up_proto, target_model=model_id, issuer_id=f"{leg_id}:{cred_id}", session_id="sess-1", capabilities=rb.capabilities)  # type: ignore[arg-type]
    resp = httpx.Response(200, headers={"content-type": "text/event-stream", "x-request-id": "up-req-1"}, stream=_AsyncChunkStream(chunks))
    released = {"n": 0}
    os_obj = OpenUpstreamStream(
        response=resp, leg=leg, provider=prov, cred=cred, gate=GateResult(True, ""), resolved_bridge=rb,
        effective_tx=tx, issuer_id=f"{leg_id}:{cred_id}", attempts=(), known_secrets=("sk-bridge-secret-1234",),
        has_prior_error=has_prior_error, warnings=(), _release_fn=lambda: released.__setitem__("n", released["n"] + 1),
    )
    return os_obj, released, rb


@pytest.mark.parametrize('stream', [True, False])
async def test_bridge_selects_profile_only_for_streaming_requests(monkeypatch, stream):
    from app.atoms.L3_protocol_bridge import stream_and_response_bridge
    from tests.atoms.test_L3_upstream_http_executor import _make_snapshot_route
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"clients":{"cli-1":{"stream":{"mode":"buffered"}}}}')
    monkeypatch.setenv('NH_STREAM_RECOVERY_POLICIES', '[]')
    key = Fernet.generate_key()
    snapshot, client = _make_snapshot_route(aead_key=key, legs_spec=[{}])
    seen = []

    async def capture(inbound, selection, *, options, **kwargs):
        seen.append((options.unified_stream_errors, options.stream_recovery_budget is not None))
        raise RuntimeError('captured before dispatch')

    monkeypatch.setattr(stream_and_response_bridge.atom, 'execute_upstream_request', capture)
    with pytest.raises(RuntimeError, match='captured before dispatch'):
        await bridge_proxy_request(endpoint_path='/v1/chat/completions', headers={}, client=client, snapshot=snapshot,
            request_id='req-profile', payload={'messages': [{'role': 'user', 'content': 'test'}], 'stream': stream})
    assert seen == [(stream, stream)]


def test_rc08_non_stream_client_to_stream_only_responses_unaliases_and_commits() -> None:
    sidecar = InMemoryLRUSidecar()
    sse = [
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_1","model":"gpt-5","status":"in_progress"}}\n\n',
        b'event: response.output_item.added\ndata: {"type":"response.output_item.added","sequence_number":1,"output_index":0,"item":{"id":"rs_1","type":"reasoning","summary":[]}}\n\n',
        b'event: response.output_item.done\ndata: {"type":"response.output_item.done","sequence_number":2,"output_index":0,"item":{"id":"rs_1","type":"reasoning","encrypted_content":"ENC_SEC","summary":[]}}\n\n',
        b'event: response.output_item.added\ndata: {"type":"response.output_item.added","sequence_number":3,"output_index":1,"item":{"id":"fc_1","call_id":"call_1","type":"function_call","name":"pb_tool_web_search","arguments":""}}\n\n',
        b'event: response.output_item.done\ndata: {"type":"response.output_item.done","sequence_number":4,"output_index":1,"item":{"id":"fc_1","call_id":"call_1","type":"function_call","name":"pb_tool_web_search","arguments":"{\\"q\\":\\"x\\"}"}}\n\n',
        b'event: response.completed\ndata: {"type":"response.completed","sequence_number":5,"response":{"id":"r_1","model":"gpt-5","status":"completed","usage":{"input_tokens":20,"output_tokens":8,"total_tokens":28,"input_tokens_details":{"cached_tokens":0}}}}\n\n',
    ]
    payload = {
        "model": "router",
        "tools": [{"type": "function", "function": {"name": "web_search", "parameters": {"type": "object"}}}],
        "messages": [{"role": "user", "content": "search"}],
    }
    os_obj, released, _ = _make_open_stream(chunks=sse, up_proto="openai_responses", src_proto="openai", payload=payload)
    # Verify unaliasing via tool_alias_map
    assert "web_search" in os_obj.effective_tx.tool_alias_map.values()
    alias_name = next(k for k, v in os_obj.effective_tx.tool_alias_map.items() if v == "web_search")
    sse = [c.replace(b"pb_tool_web_search", alias_name.encode()) for c in sse]
    os_obj.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream(sse))

    res = asyncio.run(
        consume_upstream_stream(
            os_obj, src_proto="openai", session_id="sess-1", sidecar=sidecar,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=True,
        )
    )
    assert res.ok is True and res.body is not None and released["n"] == 1
    assert res.body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "web_search"
    assert res.usage is not None and res.usage.cached_tokens == 0
    assert load_sidecar_record(sidecar, session_id="sess-1", issuer_id="leg-1:cred-1", namespace="tool_crypto", step_key="call_1") is not None


def test_rc08_incomplete_or_error_stream_triggers_failover_without_sidecar_commit() -> None:
    # Truncated cross-protocol stream (openai_responses -> openai) must NOT commit sidecar or emit fake ok!
    sidecar = InMemoryLRUSidecar()
    truncated_sse = [
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_t","model":"gpt-5","status":"in_progress"}}\n\n',
        b'event: response.output_item.done\ndata: {"type":"response.output_item.done","sequence_number":1,"output_index":0,"item":{"id":"fc_t","call_id":"call_t","type":"function_call","name":"ping","arguments":"{}"}}\n\n',
    ]
    payload = {"model": "router", "tools": [{"type": "function", "function": {"name": "ping", "parameters": {"type": "object"}}}], "messages": [{"role": "user", "content": "hi"}]}
    os_obj, released, _ = _make_open_stream(chunks=truncated_sse, up_proto="openai_responses", src_proto="openai", payload=payload)
    res = asyncio.run(
        consume_upstream_stream(
            os_obj, src_proto="openai", session_id="sess-trunc", sidecar=sidecar,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=False,
        )
    )
    assert res.ok is False and res.status_code == 502 and res.chunks == ()
    assert released["n"] == 1
    assert load_sidecar_record(sidecar, session_id="sess-trunc", issuer_id="leg-1:cred-1", namespace="tool_crypto", step_key="call_t") is None


def test_rc09_tap_mode_same_proto_verbatim_across_utf8_split_and_commits() -> None:
    sidecar = InMemoryLRUSidecar()
    raw_sse = (
        'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_tap","model":"gpt-5","status":"in_progress"}}\n\n'
        'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"Xin ch\\u00e0o \\u2728"}\n\n'
        'event: response.completed\ndata: {"type":"response.completed","sequence_number":2,"response":{"id":"r_tap","model":"gpt-5","status":"completed","usage":{"input_tokens":15,"output_tokens":5,"total_tokens":20,"input_tokens_details":{"cached_tokens":0}}}}\n\n'
    ).encode("utf-8")
    # Split every 3 bytes across UTF-8 & JSON boundaries
    split_chunks = [raw_sse[i : i + 3] for i in range(0, len(raw_sse), 3)]
    payload = {"model": "gpt-5", "stream": True, "store": False, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "go"}]}]}
    os_obj, released, _ = _make_open_stream(chunks=split_chunks, up_proto="openai_responses", src_proto="openai_responses", payload=payload)
    inbound = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=payload, client_id="cli-1", request_id="req-tap-1")

    async def _collect():
        out: list[bytes] = []
        async for chunk in iter_live_sse_stream(
            os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai_responses"), sidecar=sidecar
        ):
            out.append(chunk)
        return b"".join(out)

    collected = asyncio.run(_collect())
    assert collected == raw_sse and released["n"] == 1


def test_rc09_pre_byte_failure_allows_failover_but_post_byte_never_failovers() -> None:
    sidecar = InMemoryLRUSidecar()
    payload = {"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]}
    inbound = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id="req-prepost")

    # Pre-byte failure: immediate error event -> StreamPreByteFailure
    pre_err = [b'event: error\ndata: {"type":"error","error":{"type":"server_error","message":"upstream boom"}}\n\n']
    os_pre, rel_pre, _ = _make_open_stream(chunks=pre_err, up_proto="openai_responses", src_proto="openai", payload=payload)

    async def _run_pre():
        out = []
        async for ch in iter_live_sse_stream(os_pre, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=sidecar):
            out.append(ch)
        return out

    with pytest.raises(StreamPreByteFailure):
        asyncio.run(_run_pre())
    assert rel_pre["n"] == 1

    # Post-byte truncated cross-protocol stream: MUST NOT emit [DONE], MUST emit SSE error frame
    post_trunc = [
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_p","model":"gpt-5","status":"in_progress"}}\n\n',
        b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"Hello"}\n\n',
    ]
    os_post, rel_post, _ = _make_open_stream(chunks=post_trunc, up_proto="openai_responses", src_proto="openai", payload=payload)

    async def _run_post():
        out = []
        async for ch in iter_live_sse_stream(os_post, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=sidecar):
            out.append(ch)
        return b"".join(out)

    raw_out = asyncio.run(_run_post())
    assert b"Hello" in raw_out
    assert b"[DONE]" not in raw_out
    assert b'"error"' in raw_out and rel_post["n"] == 1


def test_non_stream_json_rc07_unalias_and_rc12_inclusive_billing() -> None:
    sidecar = InMemoryLRUSidecar()
    anth_body = {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-4",
        "content": [{"type": "tool_use", "id": "call_a1", "name": "pb_alias_1", "input": {"q": "ok"}}],
        "stop_reason": "tool_use",
        "usage": {"input_tokens": 100, "cache_read_input_tokens": 20, "cache_creation_input_tokens": 10, "output_tokens": 15},
    }
    out_body, usage, _ = translate_non_stream_response(
        anth_body, up_proto="anthropic", src_proto="openai", target_model="claude-sonnet-4",
        issuer_id="leg-a:c1", session_id="sess-a", sidecar=sidecar,
        unalias_tools={"pb_alias_1": "web_search"},
        dst_caps=resolve_client_capabilities("anthropic"),
        client_caps=resolve_client_capabilities("openai"),
    )
    assert out_body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "web_search"
    # RC12 inclusive math: 100 + 20 + 10 = 130 input_tokens
    assert usage.input_tokens == 130 and usage.cached_tokens == 20 and usage.cache_write_tokens == 10 and usage.output_tokens == 15

    # HTTP 200 missing container raises InvalidProtocolPayloadError with wire_shape
    with pytest.raises(InvalidProtocolPayloadError) as exc_info:
        translate_non_stream_response(
            {"unexpected": True}, up_proto="openai", src_proto="openai", target_model="gpt-4o",
            issuer_id="leg-1:c1", session_id="s", sidecar=sidecar, unalias_tools=None,
            dst_caps=resolve_client_capabilities("openai"), client_caps=resolve_client_capabilities("openai"),
        )
    assert exc_info.value.details.get("wire_shape") is not None


def test_shielded_log_flush_exactly_once_on_disconnect_and_cancellation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db_path = tmp_path / "logs.db"
    init_database(db_path)

    sse_events: list[dict[str, Any]] = []

    async def on_logged(ev: dict[str, Any]) -> None:
        await asyncio.sleep(0.01)
        sse_events.append(ev)

    flusher = ShieldedLogFlusher(
        db_path=db_path,
        log_data={
            "request_id": "req-shield-1", "session_id": "sess-sh", "turn_id": "turn-sh",
            "client_id": "cli-assistant", "request_type": "TEXT_TOOL", "leg_id": "L1",
            "summary_hops": ["L1", "L2"], "outcome_category": "final_error", "status_code": 502,
            "final_error_class": "stream_error", "final_error_message": "failed with sk-secret-xyz-9999",
        },
        attempts=[{"attempt_no": 1, "leg_id": "L1", "status_code": 502, "error_class": "stream_error", "error_message": "boom sk-secret-xyz-9999"}],
        known_secrets=("sk-secret-xyz-9999",),
        on_request_logged=on_logged,
    )

    async def _run():
        pk1 = await flusher.flush_once()
        pk2 = await flusher.flush_once()  # idempotent
        assert pk1 == pk2 and pk1 is not None
        # Also verify cancellation safety on a fresh flusher
        flusher2 = ShieldedLogFlusher(
            db_path=db_path,
            log_data={"request_id": "req-shield-2", "session_id": "sess-sh2", "summary_hops": ["L1"], "outcome_category": "success", "status_code": 200},
            attempts=[],
            on_request_logged=on_logged,
        )
        t = asyncio.create_task(flusher2.flush_once())
        await asyncio.sleep(0)
        t.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t
        await asyncio.sleep(0.03)

    asyncio.run(_run())
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        d1 = get_request_detail(conn, "req-shield-1")
        d2 = get_request_detail(conn, "req-shield-2")
    assert d1 is not None and d1["path_summary"] == "L1 -> L2"
    assert "[REDACTED]" in d1["final_error_message"] and "sk-secret-xyz-9999" not in d1["final_error_message"]
    assert d2 is not None
    assert len(sse_events) == 2 and all(e["event"] == "request_logged" for e in sse_events)


def test_bridge_proxy_request_missing_container_200_and_media_passthrough(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    db_path = tmp_path / "proxy.db"
    init_database(db_path)

    prov = SnapshotProvider(
        id="p1", name="P1", prefix="P1", base_url="http://127.0.0.1:9350", protocol="openai",
        auth_mode="api_key", billing_mode="topup", status="active", balance_api_path="", poll_interval_sec=300,
        last_balance_vnd=None, quota_unit="tokens", quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0,
        protocol_capabilities={}, extra={},
    )
    cred = SnapshotCredential(
        cred_id="c1", leg_id="P1-1", cred_type="api_key", label="k", secret_ciphertext=encrypt_secret("sk-proxy-1234", key=key),
        masked_value="sk-••••••••1234", key_fingerprint="fp1", key_generation=1, oauth_email="", oauth_refresh_ciphertext="",
        oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0,
    )
    leg = SnapshotLeg(
        id="P1-1", provider_id="p1", name="L1", model_id="gpt-4o", enabled=True, entity_revision=1, key_generation=1,
        capabilities={"TEXT": {"supported": True, "mode": "allow"}, "IMAGE": {"supported": True, "mode": "allow"}},
        catalog_capabilities={}, protocol_capabilities={}, max_context=128000, allow_context_up_to=128000,
        max_output=16384, allow_output_up_to=16384, time_windows=(), error_script_preset="standard",
        error_script=PRESET_SCRIPTS["standard"], pricing={}, credentials=(cred,),
    )
    tpl = SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("P1-1",))
    cli = SnapshotClient(id="cli-1", name="C1", token_hash="h", token_ciphertext="c", token_masked="m", enabled=True, is_internal=False, assignments={"TEXT_TOOL": "tpl-1", "IMAGE": "tpl-1"})
    snap = RoutingSnapshot(
        version=1, catalog_rev=1, built_at=1000.0, providers_by_id={"p1": prov}, legs_by_id={"P1-1": leg},
        credentials_by_id={"c1": cred}, templates=(tpl,), templates_by_id={"tpl-1": tpl}, template_legs={"tpl-1": ("P1-1",)},
        clients_by_id={"cli-1": cli}, token_hash_map={"h": "cli-1"}, assignments={("cli-1", "TEXT_TOOL"): "tpl-1", ("cli-1", "IMAGE"): "tpl-1"},
    )

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/images/generations"):
            return httpx.Response(200, json={"data": [{"url": "https://example.com/img.png"}]})
        return httpx.Response(200, json={"unexpected_container": True})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            bad = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap, request_id="req-bad-200", db_path=db_path, http_client=client,
                options=ExecutionOptions(aead_key=key),
            )
            img = await bridge_proxy_request(
                endpoint_path="/v1/images/generations", headers={}, payload={"model": "gpt-image-1", "prompt": "cat"},
                client=cli, snapshot=snap, request_id="req-img-200", db_path=db_path, http_client=client,
                options=ExecutionOptions(aead_key=key),
            )
            return bad, img

    bad_res, img_res = asyncio.run(_run())
    assert isinstance(bad_res, BridgedResponse) and bad_res.ok is False and bad_res.status_code == 502
    assert bad_res.outcome_category == "final_error" and "wire_shape" in json.dumps(bad_res.body)
    assert img_res.ok is True and img_res.status_code == 200 and img_res.body == {"data": [{"url": "https://example.com/img.png"}]}
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        d_bad = get_request_detail(rconn, "req-bad-200")
    assert d_bad is not None and "(5xx)" in d_bad["path_summary"] and "(gate)" not in d_bad["path_summary"]


def _build_two_leg_db_snapshot(db_path: Path, aead_key_str: str, *, leg1_proto: str = "openai", leg2_proto: str = "openai") -> RoutingSnapshot:
    init_database(db_path)
    from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, mask_secret
    from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
    from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
    from app.atoms.L2_domain.draft_verify_commit import commit_draft
    from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
    with transaction(db_path) as conn:
        create_provider(conn, {"id": "p1", "name": "P1", "prefix": "P1", "base_url": "http://127.0.0.1:9400", "protocol": leg1_proto, "auth_mode": "api_key", "billing_mode": "topup", "protocol_capabilities": {"origin_protocol": leg1_proto}})
        create_leg(conn, {"id": "L1", "provider_id": "p1", "name": "L1", "model_id": "gpt-4o" if leg1_proto == "openai" else "claude-sonnet-4"})
        add_leg_credential(conn, "L1", {"id": "c1", "cred_type": "api_key", "label": "k1", "secret": "sk-leg1-secret-1111"})
        create_provider(conn, {"id": "p2", "name": "P2", "prefix": "P2", "base_url": "http://127.0.0.1:9401", "protocol": leg2_proto, "auth_mode": "api_key", "billing_mode": "topup", "protocol_capabilities": {"origin_protocol": leg2_proto}})
        create_leg(conn, {"id": "L2", "provider_id": "p2", "name": "L2", "model_id": "gpt-4o" if leg2_proto == "openai" else "claude-sonnet-4"})
        add_leg_credential(conn, "L2", {"id": "c2", "cred_type": "api_key", "label": "k2", "secret": "sk-leg2-secret-2222"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T1", id="tpl-1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-1", leg_id="L1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-1", leg_id="L2")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-1")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])
    _ = (encrypt_secret, fingerprint_secret, mask_secret, aead_key_str)
    return refresh_snapshot_from_db(db_path, force=True)


def test_two_leg_non_stream_200_missing_container_failover_and_header_db_propagation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "failover_200.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai", leg2_proto="anthropic")
    cli = snap.clients_by_id["cli-assistant"]

    seen: list[tuple[int, dict[str, str]]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        hdrs = {k.decode().lower(): v.decode() for k, v in req.headers.raw}
        seen.append((req.url.port or 0, hdrs))
        if req.url.port == 9400:
            return httpx.Response(200, json={"unexpected": True})
        return httpx.Response(
            200,
            headers={"Content-Type": "Application/JSON"},
            json={"id": "msg_ok", "type": "message", "role": "assistant", "model": "claude-sonnet-4", "content": [{"type": "text", "text": "leg2 ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 4, "output_tokens": 2}},
        )

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            # options=None MUST forward headers (X-Mock-Org, anthropic-beta) and db_path
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={"X-Mock-Org": "org-alpha", "anthropic-beta": "beta-from-client"},
                payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
                client=cli,
                snapshot=snap,
                request_id="req-2leg-200",
                db_path=db_path,
                http_client=client,
                options=None,
            )

    res = asyncio.run(_run())
    assert res.ok is True and res.status_code == 200 and res.outcome_category == "recovered"
    assert res.body is not None and res.body["choices"][0]["message"]["content"] == "leg2 ok"
    assert [k for k in res.headers if k.lower() == "content-type"] == ["content-type"]
    assert any(p == 9400 for p, _ in seen) and any(p == 9401 for p, _ in seen)
    l2_hdrs = next(h for p, h in seen if p == 9401)
    assert l2_hdrs.get("x-mock-org") == "org-alpha" and "beta-from-client" in l2_hdrs.get("anthropic-beta", "")
    with sqlite3.connect(db_path) as rconn:
        c1_req = rconn.execute("SELECT total_requests FROM leg_credentials WHERE id = 'c1'").fetchone()[0]
        c2_req = rconn.execute("SELECT total_requests FROM leg_credentials WHERE id = 'c2'").fetchone()[0]
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-2leg-200")
    assert c1_req == 0 and c2_req == 1
    assert det is not None and det["outcome_category"] == "recovered" and det["path_summary"] == "L1 (5xx) -> L1 (5xx) -> L2"

    # Also verify options=ExecutionOptions(aead_key=...) preserves db_path
    db_path2 = tmp_path / "opts_db.db"
    key2 = Fernet.generate_key()
    snap2 = _build_two_leg_db_snapshot(db_path2, key2.decode(), leg1_proto="openai", leg2_proto="openai")
    # Update c1/c2 ciphertext with key2 via env? _build_two_leg_db_snapshot used NH_ROUTER_SECRET_KEY (key_str)
    async def _run_opts():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"id": "c", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={"X-Mock-Org": "org-beta"}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
                client=snap2.clients_by_id["cli-assistant"], snapshot=snap2, request_id="req-opts-db", db_path=db_path2, http_client=client,
                options=ExecutionOptions(aead_key=key_str.encode()),
            )
    res_opts = asyncio.run(_run_opts())
    assert res_opts.ok is True
    with sqlite3.connect(db_path2) as rconn:
        assert rconn.execute("SELECT total_requests FROM leg_credentials WHERE id = 'c1'").fetchone()[0] == 1
        assert rconn.execute("SELECT COUNT(*) FROM request_logs WHERE request_id = 'req-opts-db'").fetchone()[0] == 1


def test_live_sse_pre_byte_failover_single_leg_db_log_and_post_200_path_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "live_sse.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai", leg2_proto="openai")
    cli = snap.clients_by_id["cli-assistant"]

    # 1) Two-leg live SSE (buffer_stream=False): Leg 1 sends 200 + immediate event: error -> fails over to Leg 2
    def handler_two(req: httpx.Request) -> httpx.Response:
        if req.url.port == 9400:
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([b'event: error\ndata: {"error":{"type":"server_error","message":"boom pre-byte"}}\n\n']))
        return httpx.Response(200, headers={"Content-Type": "text/event-stream", "Cache-Control": "public"}, stream=_AsyncChunkStream([b'data: {"id":"c2","choices":[{"index":0,"delta":{"content":"live-ok"}}]}\n\n', b"data: [DONE]\n\n"]))

    async def _run_two():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_two), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap, request_id="req-live-2leg", db_path=db_path, http_client=client, buffer_stream=False, options=None,
            )
            assert res.ok is True and res.status_code == 200 and res.outcome_category == "recovered" and res.stream_iter is not None
            assert [k for k in res.headers if k.lower() == "content-type"] == ["content-type"]
            body = b"".join([ch async for ch in res.stream_iter])
            return res, body

    res2, raw2 = asyncio.run(_run_two())
    assert b"live-ok" in raw2 and res2.attempts[-1].leg_id == "L2"
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det2 = get_request_detail(rconn, "req-live-2leg")
        assert rconn.execute("SELECT total_requests FROM leg_credentials WHERE id = 'c1'").fetchone()[0] == 0
        assert rconn.execute("SELECT total_requests FROM leg_credentials WHERE id = 'c2'").fetchone()[0] == 1
    assert det2 is not None and det2["outcome_category"] == "recovered" and det2["path_summary"] == "L1 (5xx) -> L1 (5xx) -> L2"

    # 2) Single-leg live SSE pre-byte failure -> returns clean 502 (never raises StreamPreByteFailure) + persists 1 DB row
    snap_single = RoutingSnapshot(
        version=snap.version, catalog_rev=snap.catalog_rev, built_at=snap.built_at,
        providers_by_id={"p1": snap.providers_by_id["p1"]}, legs_by_id={"L1": snap.legs_by_id["L1"]},
        credentials_by_id={"c1": snap.credentials_by_id["c1"]},
        templates=(SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("L1",)),),
        templates_by_id={"tpl-1": SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("L1",))},
        template_legs={"tpl-1": ("L1",)}, clients_by_id=snap.clients_by_id, token_hash_map=snap.token_hash_map, assignments=snap.assignments,
    )

    async def _run_one():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([b'event: error\ndata: {"error":{"type":"server_error","message":"only leg pre-byte fail"}}\n\n']))), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap_single, request_id="req-live-1leg-fail", db_path=db_path, http_client=client, buffer_stream=False, options=None,
            )

    res1 = asyncio.run(_run_one())
    assert res1.ok is False and res1.status_code == 502 and res1.outcome_category == "final_error" and res1.stream_iter is None
    with sqlite3.connect(db_path) as rconn:
        rows = rconn.execute("SELECT outcome_category, status_code, path_summary FROM request_logs WHERE request_id = 'req-live-1leg-fail'").fetchall()
    assert len(rows) == 1 and rows[0][0] == "final_error" and rows[0][1] == 502 and "(gate)" not in rows[0][2]

    # 3) Post-200 mid-stream failure (bytes already yielded) -> RC09 NO failover, logs path_summary '(stream_error)' NOT '(gate)'
    async def _run_mid():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([b'data: {"id":"c1","choices":[{"index":0,"delta":{"content":"partial"}}]}\n\n', b'event: error\ndata: {"error":{"type":"server_error","message":"mid boom"}}\n\n']))), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap, request_id="req-live-mid-fail", db_path=db_path, http_client=client, buffer_stream=False, options=None,
            )
            assert res.ok is True and res.stream_iter is not None
            return b"".join([ch async for ch in res.stream_iter])

    raw_mid = asyncio.run(_run_mid())
    assert b"partial" in raw_mid and b"[DONE]" not in raw_mid
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det_mid = get_request_detail(rconn, "req-live-mid-fail")
    assert det_mid is not None and det_mid["outcome_category"] == "final_error" and det_mid["path_summary"] == "L1 (stream_error)"

    # 4) Immediate aclose() on primed stream_iter releases semaphore and flushes DB row
    from app.atoms.L3_protocol_bridge.upstream_http_executor import get_active_stream_count, reset_stream_semaphores
    reset_stream_semaphores()

    async def _run_aclose():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([b'data: {"id":"c1","choices":[{"index":0,"delta":{"content":"hi"}}]}\n\n', b"data: [DONE]\n\n"]))), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap, request_id="req-live-aclose", db_path=db_path, http_client=client, buffer_stream=False, options=None,
            )
            assert res.ok is True and res.stream_iter is not None and get_active_stream_count() == 1
            await res.stream_iter.aclose()  # type: ignore[attr-defined]
            assert get_active_stream_count() == 0

    asyncio.run(_run_aclose())
    with sqlite3.connect(db_path) as rconn:
        assert rconn.execute("SELECT COUNT(*) FROM request_logs WHERE request_id = 'req-live-aclose'").fetchone()[0] == 1


def test_iter_live_sse_stream_flushes_log_even_if_aclose_raises_under_cancellation(tmp_path: Path) -> None:
    import anyio
    db_path = tmp_path / "aclose_fail.db"
    init_database(db_path)
    sse = [
        b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":null}]}\n\n',
        b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n',
        b"data: [DONE]\n\n",
    ]
    payload = {"model": "gpt-5", "stream": True, "messages": [{"role": "user", "content": "hi"}]}
    os_obj, released, _ = _make_open_stream(chunks=sse, up_proto="openai", src_proto="openai", payload=payload)
    inbound = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id="req-aclose-err")

    class _BoomCloseStream(_AsyncChunkStream):
        async def aclose(self) -> None:
            await asyncio.sleep(0)
            raise RuntimeError("socket close failed")

    os_obj.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_BoomCloseStream(sse))
    events: list[dict[str, Any]] = []

    async def _run() -> None:
        agen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai"),
            sidecar=InMemoryLRUSidecar(),
            db_path=db_path,
            on_request_logged=events.append,
        )
        first = await anext(agen)
        assert b"hi" in first
        with anyio.CancelScope() as scope:
            scope.cancel()
            with anyio.CancelScope(shield=True):
                with pytest.raises(RuntimeError, match="socket close failed"):
                    await agen.aclose()

    asyncio.run(_run())
    assert released["n"] == 1
    assert len(events) == 1 and events[0]["event"] == "request_logged"
    assert events[0]["data"]["outcome_category"] == "final_error" and events[0]["data"]["status_code"] == 499
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-aclose-err")
    assert det is not None and det["outcome_category"] == "final_error" and det["status_code"] == 499
    assert det["final_error_class"] == "client_disconnected"


def test_bridge_proxy_request_prioritizes_requested_model_leg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    db_path = tmp_path / "model_route.db"
    init_database(db_path)
    prov = SnapshotProvider(
        id="p1", name="P1", prefix="P1", base_url="http://127.0.0.1:9360", protocol="openai",
        auth_mode="api_key", billing_mode="topup", status="active", balance_api_path="", poll_interval_sec=300,
        last_balance_vnd=None, quota_unit="tokens", quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0,
        protocol_capabilities={}, extra={},
    )
    c1 = SnapshotCredential(cred_id="c1", leg_id="L-a", cred_type="api_key", label="k1", secret_ciphertext=encrypt_secret("sk-1", key=key), masked_value="sk-1", key_fingerprint="fp1", key_generation=1, oauth_email="", oauth_refresh_ciphertext="", oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0)
    c2 = SnapshotCredential(cred_id="c2", leg_id="L-b", cred_type="api_key", label="k2", secret_ciphertext=encrypt_secret("sk-2", key=key), masked_value="sk-2", key_fingerprint="fp2", key_generation=1, oauth_email="", oauth_refresh_ciphertext="", oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0)
    caps = {"TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"}}
    l1 = SnapshotLeg(id="L-a", provider_id="p1", name="La", model_id="model-alpha", enabled=True, entity_revision=1, key_generation=1, capabilities=caps, catalog_capabilities={}, protocol_capabilities={}, max_context=128000, allow_context_up_to=128000, max_output=8192, allow_output_up_to=8192, time_windows=(), error_script_preset="standard", error_script=PRESET_SCRIPTS["standard"], pricing={}, credentials=(c1,))
    l2 = SnapshotLeg(id="L-b", provider_id="p1", name="Lb", model_id="model-beta", enabled=True, entity_revision=1, key_generation=1, capabilities=caps, catalog_capabilities={}, protocol_capabilities={}, max_context=128000, allow_context_up_to=128000, max_output=8192, allow_output_up_to=8192, time_windows=(), error_script_preset="standard", error_script=PRESET_SCRIPTS["standard"], pricing={}, credentials=(c2,))
    tpl = SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("L-a", "L-b"))
    cli = SnapshotClient(id="cli-1", name="C1", token_hash="h", token_ciphertext="c", token_masked="m", enabled=True, is_internal=False, assignments={"TEXT_TOOL": "tpl-1"})
    snap = RoutingSnapshot(
        version=1, catalog_rev=1, built_at=1000.0, providers_by_id={"p1": prov},
        legs_by_id={"L-a": l1, "L-b": l2}, credentials_by_id={"c1": c1, "c2": c2},
        templates=(tpl,), templates_by_id={"tpl-1": tpl}, template_legs={"tpl-1": ("L-a", "L-b")},
        clients_by_id={"cli-1": cli}, token_hash_map={"h": "cli-1"}, assignments={("cli-1", "TEXT_TOOL"): "tpl-1"},
    )
    seen_models: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        seen_models.append(body["model"])
        return httpx.Response(200, json={"id": "c1", "model": body["model"], "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "model-beta", "messages": [{"role": "user", "content": "hi"}]},
                client=cli,
                snapshot=snap,
                request_id="req-model-beta",
                db_path=db_path,
                http_client=client,
                options=ExecutionOptions(aead_key=key),
            )

    res = asyncio.run(_run())
    assert res.ok is True and seen_models == ["model-beta"]
    assert res.attempts[-1].leg_id == "L-b"


def test_iter_live_sse_stream_catches_value_error_mid_stream(tmp_path: Path) -> None:
    db_path = tmp_path / "sse_val_err.db"
    init_database(db_path)
    payload = {"model": "gpt-5", "stream": True, "messages": [{"role": "user", "content": "hi"}]}
    first_chunk = b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":null}]}\n\n'

    class _RaiseValueStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield first_chunk
            raise ValueError("corrupt frame")

    os_obj, released, _ = _make_open_stream(chunks=[first_chunk], up_proto="openai", src_proto="openai", payload=payload)
    os_obj.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RaiseValueStream())
    inbound = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id="req-sse-valerr")

    async def _run() -> list[bytes]:
        agen = iter_live_sse_stream(
            os_obj,
            inbound=inbound,
            selection=None,
            client_caps=resolve_client_capabilities("openai"),
            sidecar=InMemoryLRUSidecar(),
            db_path=db_path,
        )
        return [ch async for ch in agen]

    chunks = asyncio.run(_run())
    assert released["n"] == 1
    joined = b"".join(chunks)
    assert b"hi" in joined and b"corrupt frame" in joined
    with sqlite3.connect(db_path) as rconn:
        row = rconn.execute("SELECT outcome_category, status_code FROM request_logs WHERE request_id = 'req-sse-valerr'").fetchone()
    assert row == ("final_error", 502)


def test_m7_r1_sse_midstream_attempt_502_protocol_bridge_error_media_prompt_and_flusher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from protocol_bridge import DiagnosticWarning, ProtocolBridgeError
    from app.atoms.L3_protocol_bridge.stream_and_response_bridge import (
        ShieldedLogFlusher, StreamPreByteFailure, consume_upstream_stream,
    )
    from app.atoms.L3_protocol_bridge.upstream_http_executor import AttemptTrace

    # Bug 7 + Imp #5: Mid-stream SSE failure updates trailing AttemptTrace to 502 + error details & logs warnings
    db_path = tmp_path / "sse_m7.db"
    init_database(db_path)
    payload = {"model": "gpt-5", "stream": True, "messages": [{"role": "user", "content": "hi"}]}
    first_chunk = b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-5","choices":[{"index":0,"delta":{"content":"hi"},"finish_reason":null}]}\n\n'

    class _RaisePBStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield first_chunk
            raise ProtocolBridgeError("bridge chunk boom")

    os_obj, released, _ = _make_open_stream(chunks=[first_chunk], up_proto="openai", src_proto="openai", payload=payload)
    os_obj.attempts = (AttemptTrace(attempt_no=1, leg_id="L-1", provider_id="prov-1", model_id="gpt-5", status_code=200),)
    os_obj.warnings = (DiagnosticWarning(code="drift_warn_rc12", message="drift_warn_rc12"),)
    os_obj.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RaisePBStream())
    inbound = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id="req-m7-bug7")

    class _FakeSidecar(InMemoryLRUSidecar):
        def drain_warnings(self) -> tuple[Any, ...]:
            return (DiagnosticWarning(code="drift_warn_rc12", message="drift_warn_rc12"),)

    caplog.set_level("WARNING")

    async def _run_mid() -> list[bytes]:
        agen = iter_live_sse_stream(
            os_obj, inbound=inbound, selection=None, client_caps=resolve_client_capabilities("openai"),
            sidecar=_FakeSidecar(), db_path=db_path,
        )
        return [ch async for ch in agen]

    chunks = asyncio.run(_run_mid())
    assert released["n"] == 1
    assert b"bridge chunk boom" in b"".join(chunks)
    assert any("drift_warn_rc12" in rec.message for rec in caplog.records)
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-m7-bug7")
    assert det is not None and det["status_code"] == 502
    assert len(det["attempts"]) == 1
    assert det["attempts"][0]["status_code"] == 502
    assert "bridge chunk boom" in det["attempts"][0]["error_message"]

    # Bug 8: Pre-byte ProtocolBridgeError in iter_live_sse_stream raises StreamPreByteFailure, and consume_upstream_stream returns ok=False 502
    class _PreBytePBStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            raise ProtocolBridgeError("pre-byte bridge fail")
            yield b""  # pragma: no cover

    os_pre, rel_pre, _ = _make_open_stream(chunks=[], up_proto="openai", src_proto="openai", payload=payload)
    os_pre.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_PreBytePBStream())
    inbound_pre = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload=payload, client_id="cli-1", request_id="req-m7-pre")
    with pytest.raises(StreamPreByteFailure):
        asyncio.run(anext(iter_live_sse_stream(os_pre, inbound=inbound_pre, selection=None, client_caps=resolve_client_capabilities("openai"), sidecar=InMemoryLRUSidecar())))
    assert rel_pre["n"] == 1

    os_cons, _, _ = _make_open_stream(chunks=[], up_proto="openai", src_proto="openai", payload=payload)
    os_cons.response = httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_PreBytePBStream())
    cons_res = asyncio.run(
        consume_upstream_stream(
            os_cons, src_proto="openai", session_id="s-cons", sidecar=InMemoryLRUSidecar(),
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=True,
        )
    )
    assert cons_res.ok is False and cons_res.status_code == 502 and "pre-byte bridge fail" in cons_res.error_message

    # Imp #9: ShieldedLogFlusher keeps swallowing sqlite3.Error in best-effort mode, but as of
    # 0.7.1 the live bundle is published only AFTER a successful commit, so an uncommitted or
    # missing database must produce no fan-out at all instead of a legacy (unpersisted) event.
    logged_cb: list[dict[str, Any]] = []
    flusher = ShieldedLogFlusher(
        db_path=tmp_path / "missing_dir" / "nonexistent.db",
        log_data={"request_id": "req-missing", "timestamp": 1.0, "session_id": "s", "turn_id": "t", "request_type": "TEXT_TOOL", "outcome_category": "success"},
        attempts=[],
        on_request_logged=lambda item: logged_cb.append(item),
        _best_effort=True,
    )
    assert asyncio.run(flusher.flush_once()) is None
    assert flusher.log_pk is None
    assert logged_cb == []

    # ... and with a real committed row the same flusher publishes exactly one schema-v1 bundle.
    db_live = tmp_path / "flusher_live.db"
    init_database(db_live)
    logged_live: list[dict[str, Any]] = []
    flusher_live = ShieldedLogFlusher(
        db_path=db_live,
        log_data={
            "request_id": "req-committed", "timestamp": 1.0, "session_id": "s", "turn_id": "t",
            "request_type": "TEXT_TOOL", "outcome_category": "success", "status_code": 200,
        },
        attempts=[],
        on_request_logged=lambda item: logged_live.append(item),
        _best_effort=True,
    )
    pk = asyncio.run(flusher_live.flush_once())
    assert isinstance(pk, int) and pk > 0
    assert len(logged_live) == 1
    live_event = logged_live[0]
    assert live_event["event"] == "request_logged"
    live_data = live_event["data"]
    assert live_data["request_id"] == "req-committed"
    assert live_data["id"] == pk
    assert live_data["schema_version"] == 1
    for key in ("published_at", "request", "prompt", "session"):
        assert key in live_data
    assert live_data["request"]["revision"] == pk

    # Imp #8: Media prompt preview extracted in bridge_proxy_request
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    db_media = tmp_path / "media_prompt.db"
    init_database(db_media)
    prov = SnapshotProvider(
        id="pm", name="PM", prefix="PM", base_url="http://127.0.0.1:9390", protocol="openai",
        auth_mode="api_key", billing_mode="topup", status="active", balance_api_path="", poll_interval_sec=300,
        last_balance_vnd=None, quota_unit="tokens", quota_limit=0.0, reset_day=1, quota_exhausted_until=0.0,
        protocol_capabilities={}, extra={},
    )
    cm = SnapshotCredential(cred_id="cm1", leg_id="L-img", cred_type="api_key", label="k", secret_ciphertext=encrypt_secret("sk-m", key=key), masked_value="sk-m", key_fingerprint="fpm", key_generation=1, oauth_email="", oauth_refresh_ciphertext="", oauth_expires_at=0.0, status="active", cooldown_until=0.0, sort_order=0)
    lm = SnapshotLeg(id="L-img", provider_id="pm", name="Limg", model_id="gpt-image-1", enabled=True, entity_revision=1, key_generation=1, capabilities={"TEXT": {"supported": True, "mode": "allow"}, "IMAGE": {"supported": True, "mode": "allow"}}, catalog_capabilities={}, protocol_capabilities={}, max_context=128000, allow_context_up_to=128000, max_output=8192, allow_output_up_to=8192, time_windows=(), error_script_preset="standard", error_script=PRESET_SCRIPTS["standard"], pricing={}, credentials=(cm,))
    tm = SnapshotTemplate(id="tpl-img", name="TI", sort_order=0, leg_ids=("L-img",))
    clim = SnapshotClient(id="cli-img", name="CI", token_hash="hm", token_ciphertext="c", token_masked="m", enabled=True, is_internal=False, assignments={"IMAGE": "tpl-img"})
    snap_m = RoutingSnapshot(
        version=1, catalog_rev=1, built_at=1.0, providers_by_id={"pm": prov}, legs_by_id={"L-img": lm},
        credentials_by_id={"cm1": cm}, templates=(tm,), templates_by_id={"tpl-img": tm}, template_legs={"tpl-img": ("L-img",)},
        clients_by_id={"cli-img": clim}, token_hash_map={"hm": "cli-img"}, assignments={("cli-img", "IMAGE"): "tpl-img"},
    )

    async def _run_media():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"data": [{"url": "https://example.com/a.png"}]})), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/images/generations",
                headers={},
                payload={"model": "gpt-image-1", "prompt": "paint a blue whale"},
                client=clim,
                snapshot=snap_m,
                request_id="req-m7-media",
                db_path=db_media,
                http_client=client,
                options=ExecutionOptions(aead_key=key),
            )

    res_m = asyncio.run(_run_media())
    assert res_m.ok is True
    with sqlite3.connect(db_media) as rconn:
        up_row = rconn.execute("SELECT user_prompt FROM request_logs WHERE request_id = 'req-m7-media'").fetchone()
    assert up_row is not None and up_row[0] == ""


def test_m7_r2_imp10_media_rejects_non_string_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    snap_m = RoutingSnapshot(
        version=1, catalog_rev=1, built_at=1.0, providers_by_id={}, legs_by_id={},
        credentials_by_id={}, templates=(), templates_by_id={}, template_legs={},
        clients_by_id={}, token_hash_map={}, assignments={},
    )
    res = asyncio.run(
        bridge_proxy_request(
            endpoint_path="/v1/images/generations",
            headers={},
            payload={"model": 123, "prompt": "cat"},
            client={"id": "cli-img"},
            snapshot=snap_m,
            request_id="req-m7-bad-model",
        )
    )
    assert res.ok is False and res.status_code == 400
    assert res.body is not None and res.body["error"]["code"] == "invalid_model"


def test_coalesced_single_chunk_midstream_error_no_retry_or_failover_rc09(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "coalesced_bridge.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai_responses", leg2_proto="openai")
    cli = snap.clients_by_id["cli-assistant"]
    sec = "sk-leg1-secret-1111"
    coalesced = (
        b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_c9","model":"gpt-5","status":"in_progress"}}\n\n'
        b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":1,"output_index":0,"delta":"Partial before fail"}\n\n'
        + f'event: error\ndata: {{"type":"error","error":{{"type":"server_error","message":"mid fail {sec}"}}}}\n\n'.encode("utf-8")
    )
    requests_seen: list[int] = []

    def handler(req: httpx.Request) -> httpx.Response:
        requests_seen.append(req.url.port or 0)
        if req.url.port == 9400:
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([coalesced]))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([b'data: {"id":"c2","choices":[{"index":0,"delta":{"content":"LEG2_MUST_NOT_RUN"}}]}\n\n', b"data: [DONE]\n\n"]))

    async def _run() -> tuple[BridgedResponse, str]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/responses",
                headers={},
                payload={"model": "router", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hi"}]}]},
                client=cli,
                snapshot=snap,
                request_id="req-rc09-coalesced",
                db_path=db_path,
                http_client=client,
                buffer_stream=False,
            )
            assert res.ok is True and res.stream_iter is not None
            raw = b"".join([ch async for ch in res.stream_iter]).decode("utf-8")
            return res, raw

    _, raw_out = asyncio.run(_run())
    assert len(requests_seen) == 1 and requests_seen == [9400]
    assert "Partial before fail" in raw_out
    assert "LEG2_MUST_NOT_RUN" not in raw_out
    assert sec not in raw_out and "[REDACTED]" in raw_out
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-rc09-coalesced")
    assert det is not None
    assert det["outcome_category"] == "final_error"
    assert det["final_error_class"] == "stream_error"
    assert det["path_summary"] == "L1 (stream_error)"
    assert det["total_tokens"] == 0 and det["cost_vnd"] == 0.0


def test_bridge_proxy_drift_diagnostics_rc08_sidecar_eviction_and_non_sse_failover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "drift_bridge.db"
    init_database(db_path)

    from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
    from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
    from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    with transaction(db_path) as conn:
        create_provider(
            conn,
            {
                "id": "p-gem", "name": "PGem", "prefix": "PG", "base_url": "http://127.0.0.1:9410",
                "protocol": "gemini_v1beta", "auth_mode": "api_key", "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "gemini_v1beta"},
            },
        )
        create_leg(conn, {"id": "L-GEM", "provider_id": "p-gem", "name": "LGem", "model_id": "gemini-3-pro"})
        add_leg_credential(conn, "L-GEM", {"id": "cg1", "cred_type": "api_key", "label": "k1", "secret": "sk-gem-canary-1111"})

        create_provider(
            conn,
            {
                "id": "p-rsp", "name": "PRsp", "prefix": "PR", "base_url": "http://127.0.0.1:9411",
                "protocol": "openai_responses", "auth_mode": "api_key", "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "openai_responses", "require_stream_for_responses": True},
            },
        )
        create_leg(conn, {"id": "L-RSP", "provider_id": "p-rsp", "name": "LRsp", "model_id": "gpt-5"})
        add_leg_credential(conn, "L-RSP", {"id": "cr1", "cred_type": "api_key", "label": "k1", "secret": "sk-rsp-canary-2222"})

        create_provider(
            conn,
            {
                "id": "p-oai", "name": "POai", "prefix": "PO", "base_url": "http://127.0.0.1:9412",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "openai"},
            },
        )
        create_leg(conn, {"id": "L-OAI", "provider_id": "p-oai", "name": "LOai", "model_id": "gpt-4o"})
        add_leg_credential(conn, "L-OAI", {"id": "co1", "cred_type": "api_key", "label": "k1", "secret": "sk-oai-canary-3333"})

        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="TGem", id="tpl-gem")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-gem", leg_id="L-GEM")
        create_template(conn, ctx, d["draft_id"], name="TRsp", id="tpl-rsp")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-rsp", leg_id="L-RSP")
        create_template(conn, ctx, d["draft_id"], name="TFail", id="tpl-failover")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-failover", leg_id="L-GEM")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-failover", leg_id="L-OAI")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-gem")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap_gem = refresh_snapshot_from_db(db_path, force=True)
    cli = snap_gem.clients_by_id["cli-assistant"]
    prompt_canary = "BRIDGE-CANARY-PROMPT-TEXT"
    sig_canary = "sig_bridge_secret_xyz"
    sidecar = InMemoryLRUSidecar(max_entries=1, max_total_bytes=4096)
    sidecar.set_bytes("pb:sc:evict1", b'{"a":1}')
    sidecar.set_bytes("pb:sc:evict2", b'{"b":2}')

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.port == 9410:
            if "streamGenerateContent" in req.url.path:
                return httpx.Response(200, headers={"content-type": "application/json"}, json=[{"error": {"code": 400, "message": f"bad {prompt_canary}", "status": "INVALID_ARGUMENT"}}])
            return httpx.Response(
                200,
                json={
                    "responseId": "r_g_drift",
                    "candidates": [
                        {
                            "index": 0,
                            "finishReason": "CUSTOM_GATEWAY_STOP",
                            "content": {"role": "model", "parts": [{"text": prompt_canary, "thought_signature": sig_canary}]},
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2, "totalTokenCount": 7},
                },
            )
        if req.url.port == 9411:
            sse_rsp = [
                b'event: response.created\ndata: {"type":"response.created","sequence_number":0,"response":{"id":"r_rc08","model":"gpt-5","status":"in_progress"}}\n\n',
                b'event: response.custom_vendor_step\ndata: {"type":"response.custom_vendor_step","secret_field":"CANARY_HIDDEN"}\n\n',
                b'event: response.output_item.added\ndata: {"type":"response.output_item.added","sequence_number":1,"output_index":0,"item":{"id":"m1","type":"message","role":"assistant","content":[]}}\n\n',
                b'event: response.output_text.delta\ndata: {"type":"response.output_text.delta","sequence_number":2,"output_index":0,"content_index":0,"delta":"rc08 ok"}\n\n',
                b'event: response.output_item.done\ndata: {"type":"response.output_item.done","sequence_number":3,"output_index":0,"item":{"id":"m1","type":"message","role":"assistant","content":[{"type":"output_text","text":"rc08 ok"}]}}\n\n',
                b'event: response.completed\ndata: {"type":"response.completed","sequence_number":4,"response":{"id":"r_rc08","model":"gpt-5","status":"completed","usage":{"input_tokens":5,"output_tokens":2,"total_tokens":7}}}\n\n',
            ]
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream(sse_rsp))
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            stream=_AsyncChunkStream([b'data: {"id":"c2","choices":[{"index":0,"delta":{"content":"recovered stream"},"finish_reason":"stop"}]}\n\n', b"data: [DONE]\n\n"]),
        )

    async def _run_gem() -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "messages": [{"role": "user", "content": prompt_canary}]},
                client=cli,
                snapshot=snap_gem,
                request_id="req-drift-gem",
                db_path=db_path,
                http_client=client,
                sidecar=sidecar,
            )

    with caplog.at_level("WARNING", logger="app.atoms.L3_protocol_bridge.stream_and_response_bridge.atom"):
        res_gem = asyncio.run(_run_gem())
    assert res_gem.ok is True and res_gem.status_code == 200
    gem_codes = [w.code for w in res_gem.warnings]
    assert "response_unknown_part_shape" in gem_codes
    assert "response_unmapped_finish_reason" in gem_codes
    assert "sidecar_lru_evicted" not in gem_codes
    assert "sidecar_lru_evicted" in {w.code for w in sidecar.drain_warnings()}
    ser_gem = res_gem.serialized_warnings()
    assert all("wire_shape" in item and "spec_ref" in item for item in ser_gem)
    dumped_gem = json.dumps(ser_gem)
    assert prompt_canary not in dumped_gem and sig_canary not in dumped_gem
    assert any(hasattr(r, "pb_drift") for r in caplog.records)

    # Subcase 2: RC08 non-stream client -> stream-only Responses with unknown SSE event (no duplicate warnings)
    with transaction(db_path) as conn:
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d2 = create_draft(conn, ctx)
        assign_template(conn, ctx, d2["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-rsp")
        commit_draft(conn, ctx, d2["draft_id"], base_version=d2["base_version"])
    snap_rsp = refresh_snapshot_from_db(db_path, force=True)

    async def _run_rsp() -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "messages": [{"role": "user", "content": prompt_canary}]},
                client=cli,
                snapshot=snap_rsp,
                request_id="req-drift-rc08",
                db_path=db_path,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
            )

    res_rsp = asyncio.run(_run_rsp())
    assert res_rsp.ok is True
    rc08_unknown = [w for w in res_rsp.warnings if w.code == "sse_unknown_event_type"]
    assert len(rc08_unknown) == 1
    assert rc08_unknown[0].wire_shape is not None
    assert "CANARY_HIDDEN" not in json.dumps(res_rsp.serialized_warnings())

    # Subcase 3: Live streaming non-SSE HTTP 200 JSON array on Leg 1 -> pre-byte failover -> Leg 2 stream
    with transaction(db_path) as conn:
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d3 = create_draft(conn, ctx)
        assign_template(conn, ctx, d3["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-failover")
        commit_draft(conn, ctx, d3["draft_id"], base_version=d3["base_version"])
    snap_fo = refresh_snapshot_from_db(db_path, force=True)

    async def _run_fo() -> tuple[BridgedResponse, bytes]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": prompt_canary}]},
                client=cli,
                snapshot=snap_fo,
                request_id="req-non-sse-fo",
                db_path=db_path,
                http_client=client,
                buffer_stream=False,
            )
            assert res.ok is True and res.stream_iter is not None
            data = b"".join([ch async for ch in res.stream_iter])
            return res, data

    res_fo, raw_fo = asyncio.run(_run_fo())
    assert res_fo.outcome_category == "recovered"
    assert b"recovered stream" in raw_fo
    assert any(w.code == "sse_non_sse_content_type" for w in res_fo.warnings)


def test_wire_trace_persisted_for_non_stream_and_timeout_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", Fernet.generate_key().decode())
    db_path = tmp_path / "wire_bridge.db"
    init_database(db_path)

    from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
    from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    with transaction(db_path) as conn:
        create_provider(
            conn,
            {
                "id": "p-w1", "name": "PW1", "prefix": "PW", "base_url": "http://127.0.0.1:9455",
                "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "openai"},
            },
        )
        create_leg(conn, {"id": "L-W1", "provider_id": "p-w1", "name": "LW1", "model_id": "gpt-4o"})
        add_leg_credential(conn, "L-W1", {"id": "cw1", "cred_type": "api_key", "label": "k1", "secret": "sk-wire-secret-777"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="TW1", id="tpl-w1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-w1", leg_id="L-W1")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-w1")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap = refresh_snapshot_from_db(db_path, force=True)
    cli = snap.clients_by_id["cli-assistant"]
    prompt_canary = "ZERO_CONTENT_CANARY_WIRE_XYZ"
    mode = {"fail": False}

    def _handler(req: httpx.Request) -> httpx.Response:
        if mode["fail"]:
            raise httpx.ReadTimeout("upstream slow read timeout", request=req)
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-w1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": prompt_canary}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16},
            },
        )

    async def _call(req_id: str) -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as hc:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "messages": [{"role": "user", "content": prompt_canary}]},
                client=cli,
                snapshot=snap,
                request_id=req_id,
                db_path=db_path,
                http_client=hc,
            )

    res_ok = asyncio.run(_call("req-wire-ok"))
    assert res_ok.ok is True and res_ok.status_code == 200
    mode["fail"] = True
    res_to = asyncio.run(_call("req-wire-timeout"))
    assert res_to.ok is False and res_to.status_code == 504

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        b_ok = get_request_diagnostics_bundle(rconn, "req-wire-ok")
        b_to = get_request_diagnostics_bundle(rconn, "req-wire-timeout")

    ev_ok = next(e for e in b_ok["diagnostics"] if e["event_code"] == "NH_WIRE_TRACE")
    ws_ok = ev_ok["wire_shape"] if isinstance(ev_ok["wire_shape"], dict) else json.loads(ev_ok["wire_shape"])
    assert ws_ok["error_stage"]["code"] == "ok"
    assert set(ws_ok["stages"]) == {"client_req", "upstream_req", "upstream_res", "client_res"}
    assert prompt_canary not in json.dumps(ws_ok)
    assert "sk-wire-secret-777" not in json.dumps(ws_ok)

    ev_to = next(e for e in b_to["diagnostics"] if e["event_code"] == "NH_WIRE_TRACE")
    ws_to = ev_to["wire_shape"] if isinstance(ev_to["wire_shape"], dict) else json.loads(ev_to["wire_shape"])
    assert ws_to["error_stage"]["code"] == "upstream_timeout_pre_byte"
    assert set(ws_to["stages"]) == {"client_req", "upstream_req", "upstream_res", "client_res"}
    assert prompt_canary not in json.dumps(ws_to)


def test_bug07_live_sse_midstream_disconnect_499_retains_wire_trace_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "b7_499.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai", leg2_proto="openai")
    cli = snap.clients_by_id["cli-assistant"]

    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle

    class _TwoEventStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{"content":"first"},"finish_reason":null}]}\n\n'
            yield b'data: {"id":"c1","object":"chat.completion.chunk","model":"gpt-4o","choices":[{"index":0,"delta":{"content":"second"},"finish_reason":"stop"}]}\n\n'
            yield b"data: [DONE]\n\n"

    async def _run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _r: httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_TwoEventStream())
            ),
            follow_redirects=False,
        ) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                client=cli,
                snapshot=snap,
                request_id="req-b7-499",
                db_path=db_path,
                http_client=client,
                buffer_stream=False,
            )
            assert res.ok is True and res.stream_iter is not None
            first = await anext(res.stream_iter)
            assert b"first" in first
            # Disconnect after bridge_proxy_request returned and exited its bind_log_context
            await res.stream_iter.aclose()

    asyncio.run(_run())
    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        bundle = get_request_diagnostics_bundle(rconn, "req-b7-499")
    assert bundle["request"]["status_code"] == 499
    ev_wt = next(e for e in bundle["diagnostics"] if e["event_code"] in ("NH_WIRE_TRACE", "NH_WIRE_ANOMALY"))
    ws = ev_wt["wire_shape"] if isinstance(ev_wt["wire_shape"], dict) else json.loads(ev_wt["wire_shape"])
    assert ws["error_stage"]["code"] == "client_disconnect"


def test_bug11_selector_not_found_logs_resolved_request_type_and_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "b11_unassigned.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai", leg2_proto="openai")
    # cli-assistant has TEXT_TOOL assigned, NOT VISION
    cli = snap.clients_by_id["cli-assistant"]

    res = asyncio.run(
        bridge_proxy_request(
            endpoint_path="/v1/chat/completions",
            headers={"X-Session-Id": "sess-vision-99"},
            payload={
                "model": "router",
                "stream": True,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "describe"},
                        {"type": "image_url", "image_url": {"url": "https://example.com/pic.png"}},
                    ],
                }],
            },
            client=cli,
            snapshot=snap,
            request_id="req-b11-vision",
            db_path=db_path,
        )
    )
    assert res.ok is False and res.status_code == 422 and res.outcome_category == "unassigned_type"
    assert res.session_id == "sess-vision-99"
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        det = get_request_detail(rconn, "req-b11-vision")
        bundle = get_request_diagnostics_bundle(rconn, "req-b11-vision")
    assert det is not None
    assert det["request_type"] == "VISION"
    assert det["session_id"] == "sess-vision-99"
    assert det["session_source"] != ""
    assert det["prefix_hash"] != ""
    wt = next(e for e in bundle["diagnostics"] if e["event_code"] == "NH_WIRE_TRACE")
    ws = wt["wire_shape"] if isinstance(wt["wire_shape"], dict) else json.loads(wt["wire_shape"])
    assert ws["mode"] == "stream_sse"


def test_rem08_buffered_and_live_prebyte_stream_errors_preserve_wire_trace_and_terminal_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "rem08_bridge.db"
    snap = _build_two_leg_db_snapshot(db_path, key_str, leg1_proto="openai", leg2_proto="openai")
    snap_one = RoutingSnapshot(
        version=snap.version, catalog_rev=snap.catalog_rev, built_at=snap.built_at,
        providers_by_id={"p1": snap.providers_by_id["p1"]}, legs_by_id={"L1": snap.legs_by_id["L1"]},
        credentials_by_id={"c1": snap.credentials_by_id["c1"]},
        templates=(SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("L1",)),),
        templates_by_id={"tpl-1": SnapshotTemplate(id="tpl-1", name="T1", sort_order=0, leg_ids=("L1",))},
        template_legs={"tpl-1": ("L1",)}, clients_by_id=snap.clients_by_id,
        token_hash_map=snap.token_hash_map, assignments=snap.assignments,
    )
    cli = snap_one.clients_by_id["cli-assistant"]
    sec_canary = "sk-rem08-bridge-secret-123"

    def _handler(_req: httpx.Request) -> httpx.Response:
        err_ev = f'event: error\ndata: {{"error":{{"type":"server_error","message":"boom {sec_canary} sk-leg1-secret-1111"}}}}\n\n'.encode("utf-8")
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream([err_ev]))

    async def _run(req_id: str, buf: bool) -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": f"hi {sec_canary}"}]},
                client=cli,
                snapshot=snap_one,
                request_id=req_id,
                db_path=db_path,
                http_client=client,
                buffer_stream=buf,
            )

    res_buf = asyncio.run(_run("req-rem08-buf", True))
    res_live = asyncio.run(_run("req-rem08-live", False))
    assert res_buf.ok is False and res_buf.status_code == 502
    assert res_live.ok is False and res_live.status_code == 502

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        for rid in ("req-rem08-buf", "req-rem08-live"):
            bundle = get_request_diagnostics_bundle(rconn, rid)
            wt = next(e for e in bundle["diagnostics"] if e["event_code"] in ("NH_WIRE_TRACE", "NH_WIRE_ANOMALY"))
            ws = wt["wire_shape"] if isinstance(wt["wire_shape"], dict) else json.loads(wt["wire_shape"])
            assert ws["stages"]["upstream_res"].get("skipped") is not True
            assert ws["stages"]["upstream_res"].get("terminal_seen") is True
            assert sec_canary not in json.dumps(ws)
            att_ws = bundle["attempts"][-1]["error_wire_shape"]
            assert att_ws["body_kind"] == "json_object" and att_ws["error_type"] == "server_error"
            assert sec_canary not in json.dumps(att_ws)


def test_rem13_two_leg_failover_preserves_per_attempt_bridge_warnings_and_no_dedupe_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
    from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
    from app.atoms.L2_domain.draft_verify_commit import commit_draft

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    db_path = tmp_path / "rem13_bridge.db"
    init_database(db_path)
    failover_script = {c: [{"action": "next_leg"}] for c in ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")}

    with transaction(db_path) as conn:
        for pid, lid, port in (("p-a1", "L-A1", 9471), ("p-a2", "L-A2", 9472)):
            create_provider(conn, {
                "id": pid, "name": pid, "prefix": pid, "base_url": f"http://127.0.0.1:{port}",
                "protocol": "anthropic", "auth_mode": "api_key", "billing_mode": "topup",
                "protocol_capabilities": {"origin_protocol": "anthropic", "supported_efforts": ["low", "medium", "high"]},
            })
            create_leg(conn, {"id": lid, "provider_id": pid, "name": lid, "model_id": "claude-sonnet-4-6", "error_script": failover_script})
            add_leg_credential(conn, lid, {"id": f"c-{lid}", "cred_type": "api_key", "label": "k", "secret": f"sk-{lid}-secret-1234"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="TAnth", id="tpl-anth")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-anth", leg_id="L-A1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-anth", leg_id="L-A2")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-anth")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap = refresh_snapshot_from_db(db_path, force=True)
    cli = snap.clients_by_id["cli-assistant"]

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.port == 9471:
            return httpx.Response(502, json={"type": "error", "error": {"type": "api_error", "message": "leg1 fail"}})
        if b'"stream":true' in req.content or b'"stream": true' in req.content:
            anth_sse = [
                b'event: message_start\ndata: {"type":"message_start","message":{"id":"m1","type":"message","role":"assistant","model":"claude-sonnet-4-6","content":[],"usage":{"input_tokens":5,"output_tokens":0}}}\n\n',
                b'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n',
                b'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"ok"}}\n\n',
                b'event: content_block_stop\ndata: {"type":"content_block_stop","index":0}\n\n',
                b'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":2}}\n\n',
                b'event: message_stop\ndata: {"type":"message_stop"}\n\n',
            ]
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_AsyncChunkStream(anth_sse))
        return httpx.Response(
            200,
            json={
                "id": "msg_ok", "type": "message", "role": "assistant", "model": "claude-sonnet-4-6",
                "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
                "usage": {"input_tokens": 5, "output_tokens": 2},
            },
        )

    async def _run(req_id: str, stream_flag: bool) -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            res = await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers={},
                payload={"model": "router", "stream": stream_flag, "reasoning_effort": "max", "messages": [{"role": "user", "content": "hi"}]},
                client=cli, snapshot=snap, request_id=req_id, db_path=db_path, http_client=client, buffer_stream=False,
            )
            if res.stream_iter is not None:
                _ = b"".join([ch async for ch in res.stream_iter])
            return res

    with caplog.at_level("DEBUG", logger="app.atoms.L3_protocol_bridge.stream_and_response_bridge.atom"):
        res_ns = asyncio.run(_run("req-rem13-ns", False))
    with caplog.at_level("DEBUG", logger="app.atoms.L3_protocol_bridge.stream_live_sse.atom"):
        res_live = asyncio.run(_run("req-rem13-live", True))
    assert res_ns.ok is True and res_live.ok is True

    with sqlite3.connect(db_path) as rconn:
        rconn.row_factory = sqlite3.Row
        for rid in ("req-rem13-ns", "req-rem13-live"):
            bundle = get_request_diagnostics_bundle(rconn, rid)
            clamped = [e for e in bundle["diagnostics"] if e["event_code"] == "effort_clamped"]
            assert len(clamped) == 2
            assert {(e["attempt_no"], e["leg_id"]) for e in clamped} == {(1, "L-A1"), (2, "L-A2")}


def test_bridge_turn_limit_proactive_rotation_and_fallback_skip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L1_persistence.repo_catalog_clients import update_leg
    from app.atoms.L1_persistence.snapshot_ram_cache import refresh_snapshot_from_db
    from app.atoms.L1_persistence.turn_usage_tracker import reset_turn_usage_store

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key_str = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key_str)
    reset_turn_usage_store()
    db_path = tmp_path / "bridge_tl.db"
    _ = _build_two_leg_db_snapshot(db_path, key_str)
    with transaction(db_path) as conn:
        update_leg(conn, "L1", {"max_requests_per_turn": 4, "allow_requests_per_turn": 2})
    snap = refresh_snapshot_from_db(db_path, force=True)
    cli = snap.clients_by_id["cli-assistant"]
    ports: list[int] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        ports.append(req.url.port or 0)
        return httpx.Response(200, json={
            "id": "c", "model": "gpt-4o",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async def _call(req_id: str, hdrs: dict[str, str], msg: str) -> BridgedResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await bridge_proxy_request(
                endpoint_path="/v1/chat/completions",
                headers=hdrs,
                payload={"model": "router", "messages": [{"role": "user", "content": msg}]},
                client=cli, snapshot=snap, request_id=req_id, db_path=db_path, http_client=client,
            )

    async def _seq():
        h_t1 = {"x-session-id": "s-tl", "x-turn-id": "turn-a"}
        r1 = await _call("r1", h_t1, "p1")
        r2 = await _call("r2", h_t1, "p1")
        r3 = await _call("r3", h_t1, "p1")
        r4 = await _call("r4", {"x-session-id": "s-tl", "x-turn-id": "turn-b"}, "p2")
        # Fallback (no turn_id header & distinct stateless single call) does not hit turn limit
        fb = [await _call(f"fb-{i}", {"x-session-id": "s-tl"}, f"m-{i}") for i in range(3)]
        return r1, r2, r3, r4, fb

    r1, r2, r3, r4, fb = asyncio.run(_seq())
    assert all(r.ok for r in (r1, r2, r3, r4, *fb))
    # First 2 on L1 (9400), 3rd proactively rotates to L2 (9401), turn-b resets to L1 (9400), 3x fallback all on L1 (9400)
    assert ports == [9400, 9400, 9401, 9400, 9400, 9400, 9400]
    reset_turn_usage_store()
