"""Tests for L3_protocol_bridge/upstream_http_executor (Atom #26)."""
from __future__ import annotations

import asyncio
import json
import socket
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, mask_secret
from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import (
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
    RoutingSnapshot,
    get_current_snapshot,
    refresh_snapshot_from_db,
    reset_snapshot_store,
)
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L2_domain.capability_and_gate import GateResult
from app.atoms.L2_domain.error_script_engine import MAX_ATTEMPTS_PER_LEG, MAX_TOTAL_ATTEMPTS, PRESET_SCRIPTS
from app.atoms.L2_domain.routing_selector import CandidateLegDecision, RouteSelection, select_candidate_legs
from app.atoms.L3_protocol_bridge.bridge_client_pool import init_bridge_pool, reset_bridge_pool
from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
from app.atoms.L3_protocol_bridge.upstream_http_executor import (
    ExecutionOptions,
    OpenUpstreamStream,
    StreamConcurrencyError,
    StreamConsumerResult,
    build_pinned_request_args,
    execute_media_passthrough,
    execute_upstream_request,
    get_active_stream_count,
    prepare_pinned_target,
    reset_stream_semaphores,
)
from protocol_bridge import InMemoryLRUSidecar


def _make_snapshot_route(
    *,
    aead_key: bytes,
    legs_spec: list[dict[str, Any]],
    client_id: str = "cli-1",
    request_type: str = "TEXT_TOOL",
) -> tuple[RoutingSnapshot, Any]:
    provs: dict[str, SnapshotProvider] = {}
    legs: dict[str, SnapshotLeg] = {}
    creds_by_id: dict[str, SnapshotCredential] = {}
    leg_ids: list[str] = []
    for idx, spec in enumerate(legs_spec):
        pid = spec.get("provider_id", f"prov-{idx}")
        lid = spec.get("leg_id", f"leg-{idx}")
        proto = spec.get("protocol", "openai")
        if pid not in provs:
            provs[pid] = SnapshotProvider(
                id=pid,
                name=pid,
                prefix=f"P{idx}",
                base_url=spec.get("base_url", "https://api.example.com"),
                protocol=proto,
                auth_mode=spec.get("auth_mode", "api_key"),
                billing_mode=spec.get("billing_mode", "topup"),
                status="active",
                balance_api_path="",
                poll_interval_sec=300,
                last_balance_vnd=None,
                quota_unit="tokens",
                quota_limit=0.0,
                reset_day=spec.get("reset_day", 1),
                quota_exhausted_until=0.0,
                protocol_capabilities=spec.get("provider_pcaps", {}),
                extra=spec.get("provider_extra", {}),
            )
        cred_objs: list[SnapshotCredential] = []
        for c_idx, c_raw in enumerate(spec.get("secrets", ["sk-test-secret-12345"])):
            cid = f"{lid}-c{c_idx}"
            secret = c_raw["secret"] if isinstance(c_raw, dict) else str(c_raw)
            ctype = c_raw.get("cred_type", "api_key") if isinstance(c_raw, dict) else "api_key"
            gen = c_raw.get("key_generation", 1) if isinstance(c_raw, dict) else 1
            ct = encrypt_secret(secret, key=aead_key)
            sc = SnapshotCredential(
                cred_id=cid,
                leg_id=lid,
                cred_type=ctype,
                label=f"k{c_idx}",
                secret_ciphertext=ct,
                masked_value=mask_secret(secret),
                key_fingerprint=fingerprint_secret(secret),
                key_generation=gen,
                oauth_email="",
                oauth_refresh_ciphertext="",
                oauth_expires_at=0.0,
                status="active",
                cooldown_until=0.0,
                sort_order=c_idx,
            )
            cred_objs.append(sc)
            creds_by_id[cid] = sc
        legs[lid] = SnapshotLeg(
            id=lid,
            provider_id=pid,
            name=lid,
            model_id=spec.get("model_id", "gpt-4o"),
            enabled=True,
            entity_revision=1,
            key_generation=1,
            capabilities=spec.get("ui_caps", {"TEXT": {"supported": True, "mode": "allow"}, "TOOL": {"supported": True, "mode": "allow"}, "IMAGE": {"supported": True, "mode": "allow"}, "VIDEO": {"supported": True, "mode": "allow"}}),
            catalog_capabilities={},
            protocol_capabilities=spec.get("leg_pcaps", {}),
            max_context=128000,
            allow_context_up_to=128000,
            max_output=16384,
            allow_output_up_to=16384,
            time_windows=(),
            error_script_preset=spec.get("preset", "standard"),
            error_script=spec.get("error_script", PRESET_SCRIPTS[spec.get("preset", "standard")]),
            pricing={},
            credentials=tuple(cred_objs),
        )
        leg_ids.append(lid)
    tpl = SnapshotTemplate(id="tpl-1", name="Main", sort_order=0, leg_ids=tuple(leg_ids))
    cli = SnapshotClient(
        id=client_id,
        name="TestClient",
        token_hash="h",
        token_ciphertext="c",
        token_masked="m",
        enabled=True,
        is_internal=False,
        assignments={request_type: "tpl-1"},
    )
    snap = RoutingSnapshot(
        version=1,
        catalog_rev=1,
        built_at=1000.0,
        providers_by_id=provs,
        legs_by_id=legs,
        credentials_by_id=creds_by_id,
        templates=(tpl,),
        templates_by_id={"tpl-1": tpl},
        template_legs={"tpl-1": tuple(leg_ids)},
        clients_by_id={client_id: cli},
        token_hash_map={"h": client_id},
        assignments={(client_id, request_type): "tpl-1"},
    )
    return snap, cli


class _RawStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks

    async def __aiter__(self):
        for c in self._chunks:
            yield c


def test_ssrf_blocks_private_metadata_rebinding_and_disables_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-priv", "base_url": "http://169.254.169.254", "model_id": "gpt-4o"},
            {"leg_id": "leg-ok", "base_url": "https://93.184.216.34", "model_id": "gpt-4o"},
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-ssrf-1",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    seen_urls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_urls.append(str(req.url))
        if len(seen_urls) == 1:
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data"})
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=False),
            )

    outcome = asyncio.run(_run())
    # leg-priv blocked by SSRF before HTTP call; leg-ok gets 302 (not followed) -> retries once -> 200
    assert outcome.ok is True
    assert all("169.254.169.254" not in u for u in seen_urls)
    assert len(seen_urls) == 2


def test_dns_toctou_pinning_rewrites_url_host_and_sni(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    calls = {"count": 0}

    def fake_getaddrinfo(host: str, port: int, *_a: Any, **_kw: Any):
        calls["count"] += 1
        ip = "93.184.216.34" if calls["count"] == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    pinned = prepare_pinned_target("https://api.example.com:8443/v1/chat/completions", resolve_dns=True)
    assert pinned.pinned_url == "https://93.184.216.34:8443/v1/chat/completions"
    assert pinned.host_header == "api.example.com:8443"
    assert pinned.sni_hostname == "api.example.com"

    send_url, send_hdrs, ext = build_pinned_request_args(
        pinned, {"Authorization": "Bearer sk-1", "host": "stale.local"}, pin_dns_ip=True
    )
    assert send_url == "https://93.184.216.34:8443/v1/chat/completions"
    assert send_hdrs["Host"] == "api.example.com:8443"
    assert "host" not in send_hdrs
    assert ext == {"sni_hostname": "api.example.com"}

    # Verify MockTransport receives the pinned IP URL, Host header, and sni_hostname extension
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-pin", "base_url": "https://api.example.com", "model_id": "gpt-4o"}],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "pin"}]},
        client_id=cli.id,
        request_id="req-pin-1",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    captured: list[tuple[str, str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        captured.append((str(req.url), req.headers.get("Host", ""), req.extensions.get("sni_hostname")))
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "pinned"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    calls["count"] = 0

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=True, pin_dns_ip=True),
            )

    res = asyncio.run(_run())
    assert res.ok is True
    assert captured == [("https://93.184.216.34/v1/chat/completions", "api.example.com", "api.example.com")]


def test_rc11_non_stream_http_400_single_retry_and_unmatched_400(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-anth",
                "base_url": "http://127.0.0.1:9101",
                "protocol": "anthropic",
                "model_id": "claude-sonnet-4",
                "provider_pcaps": {"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive", "anthropic_api_version": "2026-10-21"},
            }
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={"anthropic-beta": "custom-beta-1"},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "thinking": {"type": "adaptive"},
            "messages": [
                {"role": "user", "content": "Go."},
                {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "bad"}, {"type": "text", "text": "x"}]},
                {"role": "user", "content": "Continue."},
            ],
        },
        client_id=cli.id,
        request_id="req-rc11-1",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    seen_hdrs: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_hdrs.append({k.decode(): v.decode() for k, v in req.headers.raw})
        if len(seen_hdrs) == 1:
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}})
        return httpx.Response(200, json={"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-4", "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 5, "output_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, inbound_headers={"anthropic-beta": "custom-beta-1"}),
            )

    res = asyncio.run(_run())
    assert res.ok is True and res.outcome_category == "recovered"
    assert len(res.attempts) == 2
    assert res.attempts[0].recovered is False and res.attempts[1].recovered is True
    assert "thinking-binding-controls-2026-08-01" in seen_hdrs[1].get("anthropic-beta", "")
    assert "custom-beta-1" in seen_hdrs[1].get("anthropic-beta", "")

    # Unmatched 400 emits recovery_unmatched_400 warning and stops without retry
    def handler_unmatched(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "completely unrelated invalid field"}})

    async def _run_unmatched():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_unmatched), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key)
            )

    res2 = asyncio.run(_run_unmatched())
    assert res2.ok is False and res2.status_code == 400
    assert any(w.code == "recovery_unmatched_400" for w in res2.warnings)
    assert len(res2.attempts) == 1


@pytest.mark.parametrize('cap, retry_fails', [(1, False), (2, False), (3, False), (3, True)])
def test_rc11_stream_http_400_pre_byte_single_retry_and_cleanup(monkeypatch: pytest.MonkeyPatch, cap: int, retry_fails: bool) -> None:
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    budget = RequestBudget(ContinuityPolicy(max_dispatches=cap), 0, lambda: 0)
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    reset_stream_semaphores()
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-anth-st",
                "base_url": "http://127.0.0.1:9102",
                "protocol": "anthropic",
                "model_id": "claude-sonnet-4",
                "provider_pcaps": {"origin_protocol": "anthropic", "thinking_api_style": "anthropic_between_tools", "anthropic_api_version": "2026-10-21"},
            }
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "stream": True,
            "thinking": {"type": "enabled", "budget_tokens": 512},
            "messages": [
                {"role": "user", "content": "Go."},
                {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "sig_bad"}, {"type": "text", "text": "x"}]},
                {"role": "user", "content": "Next."},
            ],
        },
        client_id=cli.id,
        request_id="req-rc11-st",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    calls = {"n": 0}

    def handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        assert budget.dispatches == calls['n']
        if retry_fails and calls['n'] > 1:
            return httpx.Response(502, json={'error': {'type': 'upstream_error'}})
        if calls["n"] == 1:
            err = json.dumps({"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}}).encode()
            return httpx.Response(400, headers={"content-type": "application/json"}, stream=_RawStream([err]))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RawStream([b"event: message_stop\ndata: {\"type\":\"message_stop\"}\n\n"]))

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            res = await execute_upstream_request(
                inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key, continuity=budget)
            )
            if cap == 1:
                assert not res.ok and res.error_body['error']['code'] == 'dispatch_limit'
                assert calls['n'] == len(res.attempts) == 1 and get_active_stream_count() == 0
                return res
            if retry_fails:
                assert not res.ok and res.status_code == 502 and get_active_stream_count() == 0
                assert [a.status_code for a in res.attempts] == [400, 502]
                return res
            assert res.ok is True and res.open_stream is not None
            assert get_active_stream_count() == 1
            await res.open_stream.aclose()
            await res.open_stream.aclose()  # idempotent
            assert get_active_stream_count() == 0
            return res

    res = asyncio.run(_run())
    assert budget.pair_retries[('leg-anth-st', 'leg-anth-st-c0')] == min(cap - 1, 1)
    assert calls['n'] == budget.dispatches == min(2, cap)
    if cap == 1:
        return
    assert calls["n"] == 2
    assert res.attempts[-1].recovered is True


def test_rc04_client_error_stops_immediately_and_leg_policy_error_fails_over(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    # Unsupported MCP tool on leg-1 (anthropic -> UnsupportedFeatureError) fails over to leg-2 (openai_responses)
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-1", "base_url": "http://127.0.0.1:9103", "protocol": "openai", "model_id": "gpt-4o", "provider_pcaps": {"origin_protocol": "openai", "native_tools_policy": "reject_400"}},
            {"leg_id": "leg-2", "base_url": "http://127.0.0.1:9104", "protocol": "openai_responses", "model_id": "gpt-5", "provider_pcaps": {"origin_protocol": "openai_responses", "native_tools_policy": "passthrough", "require_stream_for_responses": False}},
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/responses",
        headers={},
        payload={
            "model": "router",
            "store": False,
            "tools": [{"type": "mcp", "server_label": "docs", "server_url": "https://example.com/mcp"}],
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Use mcp"}]}],
        },
        client_id=cli.id,
        request_id="req-rc04-1",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(str(req.url))
        return httpx.Response(200, json={"id": "resp_1", "model": "gpt-5", "status": "completed", "output": [{"id": "m1", "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "leg2"}]}], "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    res = asyncio.run(_run())
    assert res.ok is True and res.leg.id == "leg-2"
    assert len(calls) == 1 and "9104" in calls[0]

    # OutboundClientError (invalid payload for translation) stops immediately with 0 HTTP calls
    bad_inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": "not-a-list"},
        client_id=cli.id,
        request_id="req-rc04-bad",
    )
    calls.clear()

    async def _run_bad():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(bad_inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    bad_res = asyncio.run(_run_bad())
    assert bad_res.ok is False and bad_res.status_code == 400 and bad_res.outcome_category == "client_4xx"
    assert calls == []


def test_error_script_key_rotation_db_persistence_quota_and_key_gen_drift(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    aead_key = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", aead_key)
    db_path = tmp_path / "router.db"
    reset_snapshot_store()
    init_database(db_path)
    with transaction(db_path) as conn:
        create_provider(conn, {"id": "p-top", "name": "Topup", "prefix": "PT", "base_url": "http://127.0.0.1:9110", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"})
        create_leg(conn, {"id": "PT-1", "provider_id": "p-top", "name": "L1", "model_id": "gpt-4o"})
        add_leg_credential(conn, "PT-1", {"id": "c1", "cred_type": "api_key", "label": "k1", "secret": "sk-secret-key-one-9999"})
        add_leg_credential(conn, "PT-1", {"id": "c2", "cred_type": "api_key", "label": "k2", "secret": "sk-secret-key-two-8888"})
        create_provider(conn, {"id": "p-sub", "name": "Sub", "prefix": "PS", "base_url": "http://127.0.0.1:9111", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "subscription", "reset_day": 15})
        create_leg(conn, {"id": "PS-1", "provider_id": "p-sub", "name": "L2", "model_id": "gpt-4o"})
        add_leg_credential(conn, "PS-1", {"id": "cs1", "cred_type": "api_key", "label": "ks1", "secret": "sk-secret-sub-one-7777"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T1", id="tpl-1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-1", leg_id="PT-1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-1", leg_id="PS-1")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-1")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap = refresh_snapshot_from_db(db_path, force=True)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]}, client_id="cli-assistant", request_id="req-db-1"
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id="cli-assistant")

    seq = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        seq["n"] += 1
        auth = req.headers.get("Authorization", "")
        if "9999" in auth:
            return httpx.Response(429, text="rate limit with sk-secret-key-one-9999")
        if "8888" in auth:
            return httpx.Response(402, text="insufficient_balance")
        return httpx.Response(200, json={"id": "c_ok", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "sub_ok"}}], "usage": {"prompt_tokens": 2, "completion_tokens": 2, "total_tokens": 4}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))

    res = asyncio.run(_run())
    assert res.ok is True and res.leg.id == "PS-1" and res.outcome_category == "recovered"
    assert "sk-secret-key-one-9999" not in repr(res.attempts)
    with sqlite3.connect(db_path) as rconn:
        st_c1 = rconn.execute("SELECT status, cooldown_until FROM leg_credentials WHERE id = 'c1'").fetchone()
        st_c2 = rconn.execute("SELECT status FROM leg_credentials WHERE id = 'c2'").fetchone()
        st_cs1 = rconn.execute("SELECT total_requests, last_used_at FROM leg_credentials WHERE id = 'cs1'").fetchone()
    assert st_c1[0] == "cooldown" and st_c1[1] > 0
    assert st_c2[0] == "dead"
    assert st_cs1[0] == 1 and st_cs1[1] is not None
    assert get_current_snapshot().credentials_by_id["c2"].status == "dead"

    # Key-generation drift protection + subscription 402 quota_exhausted_until
    with transaction(db_path) as conn:
        conn.execute("UPDATE leg_credentials SET status = 'active', cooldown_until = 0.0 WHERE id = 'c1'")
        conn.execute("UPDATE leg_credentials SET key_generation = 99 WHERE id = 'cs1'")
    snap2 = refresh_snapshot_from_db(db_path, force=True)
    # Build stale selection before key_gen bump on c1
    sel_stale = select_candidate_legs(snap2, inbound.profile, client_id="cli-assistant")
    with transaction(db_path) as conn:
        conn.execute("UPDATE leg_credentials SET key_generation = 55 WHERE id = 'c1'")

    def handler_drift(req: httpx.Request) -> httpx.Response:
        auth = req.headers.get("Authorization", "")
        if "9999" in auth:
            return httpx.Response(402, text="insufficient_balance")
        return httpx.Response(402, text="insufficient_balance")

    async def _run_drift():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_drift), follow_redirects=False) as client:
            return await execute_upstream_request(inbound, sel_stale, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))

    res_drift = asyncio.run(_run_drift())
    assert res_drift.ok is False
    with sqlite3.connect(db_path) as rconn:
        c1_after = rconn.execute("SELECT status FROM leg_credentials WHERE id = 'c1'").fetchone()
        sub_after = rconn.execute("SELECT quota_exhausted_until FROM providers WHERE id = 'p-sub'").fetchone()
    assert c1_after[0] == "active"  # skipped stale mutation due to key_generation drift!
    assert sub_after[0] > 0.0  # subscription quota persisted
    assert get_current_snapshot().providers_by_id["p-sub"].quota_exhausted_until > 0.0


def test_error_script_caps_max_attempts_per_leg_and_max_total(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    many_retry_script = {
        "5xx": [{"action": "retry", "times": 20}, {"action": "next_leg"}],
        "429": [{"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    }
    legs_spec = [{"leg_id": f"leg-{i}", "base_url": f"http://127.0.0.1:{9200 + i}", "error_script": many_retry_script} for i in range(6)]
    snap, cli = _make_snapshot_route(aead_key=key, legs_spec=legs_spec)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]}, client_id=cli.id, request_id="req-cap-1"
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    res = asyncio.run(_run())
    assert res.ok is False and res.outcome_category == "final_error"
    per_leg = {}
    for a in res.attempts:
        per_leg[a.leg_id] = per_leg.get(a.leg_id, 0) + 1
    assert max(per_leg.values()) <= MAX_ATTEMPTS_PER_LEG
    assert len(res.attempts) == MAX_TOTAL_ATTEMPTS


async def test_explicit_script_stop_on_last_allowed_send():
    from app.atoms.L2_domain.continuity_policy import ContinuityPolicy
    from app.atoms.L2_domain.session_continuity import RequestBudget
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(aead_key=key, legs_spec=[{'preset': 'fail_fast', 'base_url': 'https://93.184.216.34'}])
    inbound = adapt_inbound_request(endpoint_path='/v1/chat/completions', headers={}, client_id=cli.id,
        payload={'model': 'router', 'messages': [{'role': 'user', 'content': 'hi'}], 'stream': True}, request_id='req-stop')
    budget = RequestBudget(ContinuityPolicy(max_dispatches=1), 0, lambda: 0)
    opts = ExecutionOptions(aead_key=key, ssrf_resolve_dns=False, continuity=budget, unified_stream_errors=True)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503))) as client:
        result = await execute_upstream_request(inbound, select_candidate_legs(snap, inbound.profile, client_id=cli.id),
                                                http_client=client, options=opts)
    assert result.status_code == 502 and result.attempts[0].script_action == 'stop'
    assert budget.dispatches == 1 and budget.outcome == 'script_stop'


def test_stream_semaphore_timeout_and_guaranteed_release_on_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    reset_stream_semaphores()
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-st", "base_url": "http://127.0.0.1:9120", "model_id": "gpt-4o"}],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]}, client_id=cli.id, request_id="req-sem-1"
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    mode = {"val": "ok"}

    def handler(_req: httpx.Request) -> httpx.Response:
        if mode["val"] == "timeout":
            raise httpx.ReadTimeout("timed out")
        if mode["val"] == "500":
            return httpx.Response(500, stream=_RawStream([b"err"]))
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RawStream([b"data: [DONE]\n\n"]))

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            opts = ExecutionOptions(aead_key=key, stream_slot_limit=1, stream_slot_wait_sec=0.05)
            res1 = await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=opts)
            assert res1.ok and res1.open_stream is not None
            assert get_active_stream_count() == 1
            with pytest.raises(StreamConcurrencyError) as exc_info:
                await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=opts)
            assert exc_info.value.http_status == 503
            await res1.open_stream.aclose()
            assert get_active_stream_count() == 0

            mode["val"] = "500"
            res_err = await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=opts)
            assert not res_err.ok and get_active_stream_count() == 0

            mode["val"] = "timeout"
            res_to = await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=opts)
            assert not res_to.ok and get_active_stream_count() == 0

            mode["val"] = "ok"
            async def _bad_consumer(os: OpenUpstreamStream) -> StreamConsumerResult:
                return StreamConsumerResult(ok=False, status_code=502, error_message="truncated")
            res_cons = await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=opts, stream_consumer=_bad_consumer)
            assert not res_cons.ok and get_active_stream_count() == 0

    asyncio.run(_run())


def test_media_passthrough_images_and_videos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-img", "base_url": "http://127.0.0.1:9130", "protocol": "openai", "model_id": "gpt-image-1"}],
        request_type="IMAGE",
    )
    from app.atoms.L2_domain.request_classifier import classify_request
    prof = classify_request("/v1/images/generations", {"model": "gpt-image-1", "prompt": "cat"})
    sel = select_candidate_legs(snap, prof, client_id=cli.id)

    seen: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        return httpx.Response(200, json={"data": [{"url": "https://example.com/cat.png"}]})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_media_passthrough("/v1/images/generations", {"model": "gpt-image-1", "prompt": "cat"}, sel, http_client=client, options=ExecutionOptions(aead_key=key))

    res = asyncio.run(_run())
    assert res.ok and res.raw_json == {"data": [{"url": "https://example.com/cat.png"}]}
    assert seen == ["http://127.0.0.1:9130/v1/images/generations"]


def test_all_legs_policy_error_returns_400_and_ssrf_short_circuits_without_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    # 1) All legs reject via OutboundLegPolicyError -> 400 (NOT 503 gate_blocked_all)
    snap_pol, cli_pol = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-p1", "base_url": "http://127.0.0.1:9140", "protocol": "openai", "model_id": "gpt-4o", "provider_pcaps": {"origin_protocol": "openai", "native_tools_policy": "reject_400"}},
            {"leg_id": "leg-p2", "base_url": "http://127.0.0.1:9141", "protocol": "openai", "model_id": "gpt-4o-mini", "provider_pcaps": {"origin_protocol": "openai", "native_tools_policy": "reject_400"}},
        ],
    )
    inbound_pol = adapt_inbound_request(
        endpoint_path="/v1/responses",
        headers={},
        payload={"model": "router", "store": False, "tools": [{"type": "mcp", "server_label": "docs", "server_url": "https://example.com/mcp"}], "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Use mcp"}]}]},
        client_id=cli_pol.id,
        request_id="req-all-pol",
    )
    sel_pol = select_candidate_legs(snap_pol, inbound_pol.profile, client_id=cli_pol.id)

    async def _run_pol():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200)), follow_redirects=False) as client:
            return await execute_upstream_request(inbound_pol, sel_pol, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    res_pol = asyncio.run(_run_pol())
    assert res_pol.ok is False and res_pol.status_code == 400 and res_pol.outcome_category == "client_4xx"
    assert res_pol.error_body is not None and "error" in res_pol.error_body

    # 2) SsrfBlockedError short-circuits directly to next_leg with 0 retries even under "persistent" script
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    snap_ssrf, cli_ssrf = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-priv", "base_url": "http://169.254.169.254", "model_id": "gpt-4o", "preset": "persistent", "secrets": ["sk-s1", "sk-s2"]},
            {"leg_id": "leg-pub", "base_url": "https://93.184.216.34", "model_id": "gpt-4o", "preset": "standard"},
        ],
    )
    inbound_ssrf = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]}, client_id=cli_ssrf.id, request_id="req-ssrf-nr"
    )
    sel_ssrf = select_candidate_legs(snap_ssrf, inbound_ssrf.profile, client_id=cli_ssrf.id)

    async def _run_ssrf():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})), follow_redirects=False) as client:
            return await execute_upstream_request(inbound_ssrf, sel_ssrf, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=False))

    res_ssrf = asyncio.run(_run_ssrf())
    assert res_ssrf.ok is True and res_ssrf.leg.id == "leg-pub"
    leg_priv_attempts = [a for a in res_ssrf.attempts if a.leg_id == "leg-priv"]
    assert len(leg_priv_attempts) == 1 and leg_priv_attempts[0].error_class == "ssrf_blocked" and leg_priv_attempts[0].script_action == "next_leg"


def test_known_secrets_hidden_from_repr_and_cancelled_aread_closes_stream(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    reset_stream_semaphores()
    key = Fernet.generate_key()
    sk_secret = "sk-very-secret-token-alpha-9876"
    opaque_secret = "opaque_bearer_secret_zeta_54321"
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-sec", "base_url": "http://127.0.0.1:9150", "model_id": "gpt-4o", "secrets": [sk_secret, opaque_secret]}],
    )
    inbound_ns = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]}, client_id=cli.id, request_id="req-rep-1")
    inbound_st = adapt_inbound_request(endpoint_path="/v1/chat/completions", headers={}, payload={"model": "router", "stream": True, "messages": [{"role": "user", "content": "hi"}]}, client_id=cli.id, request_id="req-rep-2")
    sel = select_candidate_legs(snap, inbound_ns.profile, client_id=cli.id)

    class _SlowCloseStream(httpx.AsyncByteStream):
        def __init__(self) -> None:
            self.closed = False
        async def __aiter__(self):
            yield b'{"error":'
            await asyncio.sleep(5)
        async def aclose(self) -> None:
            self.closed = True

    slow_400 = _SlowCloseStream()

    def handler(req: httpx.Request) -> httpx.Response:
        if json.loads(req.content).get("stream"):
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RawStream([b"data: [DONE]\n\n"]))
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            r_ns = await execute_upstream_request(inbound_ns, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))
            assert sk_secret not in repr(r_ns) and opaque_secret not in repr(r_ns)
            r_st = await execute_upstream_request(inbound_st, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))
            assert r_st.open_stream is not None
            assert sk_secret not in repr(r_st) and sk_secret not in repr(r_st.open_stream)
            assert opaque_secret not in repr(r_st) and opaque_secret not in repr(r_st.open_stream)
            await r_st.open_stream.aclose()

        # CancelledError during streaming resp.aread() closes slow_400 and releases semaphore
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(400, stream=slow_400)), follow_redirects=False) as client2:
            task = asyncio.create_task(execute_upstream_request(inbound_st, sel, http_client=client2, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key)))
            await asyncio.sleep(0.02)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(_run())
    assert slow_400.closed is True
    assert get_active_stream_count() == 0


def test_open_upstream_stream_and_trace_use_effective_issuer_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    reset_stream_semaphores()
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "provider_id": "prov-resp",
            "leg_id": "leg-r1",
            "base_url": "http://127.0.0.1:9160",
            "protocol": "openai_responses",
            "model_id": "mock-resp-frontier",
            "provider_extra": {"issuer_scope": "provider"},
        }],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/responses",
        headers={"X-Mock-Org": "org-a"},
        payload={"model": "mock-resp-frontier", "store": False, "stream": True, "input": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-issuer-stream",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_RawStream([b'event: response.completed\ndata: {"type":"response.completed","response":{"id":"r1","status":"completed"}}\n\n']))

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            res = await execute_upstream_request(
                inbound,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, inbound_headers={"X-Mock-Org": "org-a"}, passthrough_mock_headers=True),
            )
            assert res.ok and res.open_stream is not None
            issuer_open = res.open_stream.issuer_id
            issuer_trace = res.attempts[-1].issuer_id
            await res.open_stream.aclose()
            return issuer_open, issuer_trace

    issuer_open, issuer_trace = asyncio.run(_run())
    assert issuer_open == "prov-resp:shared@org-a"
    assert issuer_trace == "prov-resp:shared@org-a"


def test_media_passthrough_strips_provider_extra_auth_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "leg-img",
            "base_url": "http://127.0.0.1:9131",
            "protocol": "openai",
            "model_id": "gpt-image-1",
            "provider_extra": {
                "extra_headers": {"x-api-key": "rogue-ant", "Authorization": "Bearer rogue"},
                "headers": {"x-goog-api-key": "rogue-goog", "X-Media-Keep": "yes"},
            },
        }],
        request_type="IMAGE",
    )
    from app.atoms.L2_domain.request_classifier import classify_request
    prof = classify_request("/v1/images/generations", {"model": "gpt-image-1", "prompt": "cat"})
    sel = select_candidate_legs(snap, prof, client_id=cli.id)
    seen_hdrs: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_hdrs.append({k.lower(): v for k, v in req.headers.items()})
        return httpx.Response(200, json={"data": [{"url": "https://example.com/cat.png"}]})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_media_passthrough("/v1/images/generations", {"model": "gpt-image-1", "prompt": "cat"}, sel, http_client=client, options=ExecutionOptions(aead_key=key))

    res = asyncio.run(_run())
    assert res.ok is True and len(seen_hdrs) == 1
    assert seen_hdrs[0]["x-media-keep"] == "yes"
    assert seen_hdrs[0]["authorization"].startswith("Bearer sk-")
    assert "x-api-key" not in seen_hdrs[0] and "x-goog-api-key" not in seen_hdrs[0]


def test_m7_r1_cap_violation_failover_media_model_rewrite_and_rc11_warnings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()

    # Bug 6: CapabilityViolationError on candidate 1 triggers AttemptTrace + failover to candidate 2
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-bad-cap",
                "base_url": "http://127.0.0.1:9141",
                "protocol": "other",
                "model_id": "gpt-4o",
                "provider_pcaps": {"origin_protocol": "bogus_proto"},
            },
            {
                "leg_id": "leg-good",
                "base_url": "http://127.0.0.1:9142",
                "protocol": "openai",
                "model_id": "gpt-4o",
            },
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-cap-fo",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    def _ok_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o-mini", "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}})

    async def _run_fo():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler), follow_redirects=False) as client:
            return await execute_upstream_request(inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    res_fo = asyncio.run(_run_fo())
    assert res_fo.ok is True and res_fo.outcome_category == "recovered"
    assert res_fo.leg.id == "leg-good"
    assert res_fo.attempts[0].leg_id == "leg-bad-cap"
    assert res_fo.attempts[0].script_action == "next_leg"

    # Bug 9: execute_media_passthrough rewrites "model" to leg.model_id without mutating caller payload
    from app.atoms.L2_domain.request_classifier import classify_request

    snap_img, cli_img = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-img-rw", "base_url": "http://127.0.0.1:9143", "protocol": "openai", "model_id": "dall-e-3"}],
        request_type="IMAGE",
    )
    caller_payload = {"model": "client-alias", "prompt": "draw a sunset"}
    seen_bodies: list[dict[str, Any]] = []

    def _img_handler(req: httpx.Request) -> httpx.Response:
        import json as _json
        seen_bodies.append(_json.loads(req.content.decode("utf-8")))
        return httpx.Response(200, json={"data": [{"url": "https://example.com/sun.png"}]})

    async def _run_img():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_img_handler), follow_redirects=False) as client:
            return await execute_media_passthrough("/v1/images/generations", caller_payload, select_candidate_legs(snap_img, classify_request("/v1/images/generations", caller_payload), client_id=cli_img.id), http_client=client, options=ExecutionOptions(aead_key=key))

    res_img = asyncio.run(_run_img())
    assert res_img.ok is True
    assert seen_bodies[0]["model"] == "dall-e-3"
    assert caller_payload["model"] == "client-alias"

    # Imp #5: rec.warnings propagated from build_recovery_request
    from protocol_bridge import DiagnosticWarning
    import app.atoms.L3_protocol_bridge.upstream_http_executor.atom as uhe_atom

    orig_recovery = uhe_atom.build_recovery_request

    def _warn_recovery(tx: Any, status: int, body: str, **kw: Any) -> Any:
        import dataclasses as _dc
        rec = orig_recovery(tx, status, body, **kw)
        if rec is not None:
            return _dc.replace(rec, warnings=(*rec.warnings, DiagnosticWarning(code="rc11_custom_warn", message="rec warning propagated")))
        return None

    monkeypatch.setattr(uhe_atom, "build_recovery_request", _warn_recovery)
    snap_rc11, cli_rc11 = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{"leg_id": "leg-rc11", "base_url": "http://127.0.0.1:9144", "protocol": "anthropic", "model_id": "claude-sonnet-4", "provider_pcaps": {"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive", "anthropic_api_version": "2026-10-21"}}],
    )
    inb_rc11 = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={},
        payload={
            "model": "claude-sonnet-4", "max_tokens": 256, "thinking": {"type": "adaptive"},
            "messages": [{"role": "user", "content": "Go."}, {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "bad"}, {"type": "text", "text": "x"}]}, {"role": "user", "content": "Next."}],
        },
        client_id=cli_rc11.id, request_id="req-rc11-w",
    )
    calls = {"n": 0}

    def _rc11_h(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}})
        return httpx.Response(200, json={"id": "m1", "type": "message", "role": "assistant", "model": "claude-sonnet-4", "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 5, "output_tokens": 2}})

    async def _run_rc11_w():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_rc11_h), follow_redirects=False) as client:
            return await execute_upstream_request(inb_rc11, select_candidate_legs(snap_rc11, inb_rc11.profile, client_id=cli_rc11.id), http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    res_w = asyncio.run(_run_rc11_w())
    assert res_w.ok is True and any(w.code == "rc11_custom_warn" for w in res_w.warnings)


def test_502_precedence_and_unmatched_400_redacted_wire_shape_in_executor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()

    # Part A: Leg 1 rejected by CapabilityViolationError (native_tools_policy="reject_400"),
    # Leg 2 dispatched and returns HTTP 200 missing container -> 502 must NOT be masked by Leg 1's 400.
    snap_prec, cli_prec = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-reject",
                "base_url": "http://127.0.0.1:9150",
                "protocol": "openai_responses",
                "model_id": "gpt-5",
                "provider_pcaps": {"origin_protocol": "openai_responses", "native_tools_policy": "reject_400"},
            },
            {
                "leg_id": "leg-missing-container",
                "base_url": "http://127.0.0.1:9151",
                "protocol": "openai",
                "model_id": "gpt-4o",
                "error_script": {
                    "5xx": [{"action": "next_leg"}],
                    "429": [{"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "next_leg"}],
                },
            },
        ],
    )
    inb_prec = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={
            "model": "router",
            "messages": [{"role": "user", "content": "search"}],
            "tools": [{"type": "web_search"}],
        },
        client_id=cli_prec.id,
        request_id="req-502-prec",
    )
    sel_prec = select_candidate_legs(snap_prec, inb_prec.profile, client_id=cli_prec.id)

    def _missing_container(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"unexpected_envelope": True})

    def _boom_missing(raw_d: dict[str, Any], rb: Any, eff_tx: Any) -> StreamConsumerResult:
        from protocol_bridge import translate_response

        translate_response(raw_d, rb.up_proto, inb_prec.src_proto, model_id=rb.model_id, capabilities=rb.capabilities)
        return StreamConsumerResult(True, 200, body=raw_d)

    async def _run_prec():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_missing_container), follow_redirects=False) as client:
            return await execute_upstream_request(
                inb_prec,
                sel_prec,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key),
                non_stream_translator=_boom_missing,
            )

    out_prec = asyncio.run(_run_prec())
    assert out_prec.ok is False
    assert out_prec.status_code == 502
    assert out_prec.outcome_category == "final_error"
    assert out_prec.error_wire_shape is not None
    assert out_prec.error_body is not None and "wire_shape" in out_prec.error_body

    # Part B: Unmatched HTTP 400 with plain-text HTML and Gemini JSON array preserves body_kind and leaks 0 secrets.
    sec_400 = "sk-unmatched-canary-secret-400"
    prompt_400 = "TOP-SECRET-USER-PROMPT-CANARY"
    snap_400, cli_400 = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-html-400",
                "base_url": "http://127.0.0.1:9152",
                "protocol": "openai",
                "model_id": "gpt-4o",
                "secrets": [sec_400],
            }
        ],
    )
    inb_400 = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": prompt_400}]},
        client_id=cli_400.id,
        request_id="req-unmatched-400",
    )
    sel_400 = select_candidate_legs(snap_400, inb_400.profile, client_id=cli_400.id)

    async def _run_400(handler_fn):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler_fn), follow_redirects=False) as client:
            return await execute_upstream_request(
                inb_400, sel_400, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key)
            )

    out_txt = asyncio.run(
        _run_400(lambda _r: httpx.Response(400, content=f"<html>proxy err {sec_400} {prompt_400}</html>".encode("utf-8")))
    )
    assert out_txt.ok is False and out_txt.status_code == 400
    assert any(w.code == "recovery_unmatched_400" for w in out_txt.warnings)
    att_txt = out_txt.attempts[-1]
    assert att_txt.error_wire_shape is not None and att_txt.error_wire_shape["body_kind"] == "text"
    assert att_txt.warnings and all("wire_shape" in w and "spec_ref" in w for w in att_txt.warnings)
    dumped_txt = json.dumps([att_txt.error_wire_shape, list(att_txt.warnings)])
    assert sec_400 not in dumped_txt and prompt_400 not in dumped_txt

    out_arr = asyncio.run(
        _run_400(
            lambda _r: httpx.Response(
                400,
                json=[{"error": {"code": 400, "message": f"bad {sec_400} {prompt_400}", "status": "INVALID_ARGUMENT"}}],
            )
        )
    )
    assert out_arr.ok is False and out_arr.status_code == 400
    att_arr = out_arr.attempts[-1]
    assert att_arr.error_wire_shape is not None and att_arr.error_wire_shape["body_kind"] == "json_array"
    assert att_arr.error_wire_shape.get("error_status") == "INVALID_ARGUMENT"
    dumped_arr = json.dumps([att_arr.error_wire_shape, list(att_arr.warnings)])
    assert sec_400 not in dumped_arr and prompt_400 not in dumped_arr


def test_attempt_trace_preserves_invalid_payload_error_code_on_failover(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    failover_script = {
        c: [{"action": "next_leg"}] for c in ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")
    }
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-bad-envelope",
                "base_url": "http://127.0.0.1:9161",
                "protocol": "openai",
                "model_id": "gpt-4o",
                "error_script": failover_script,
            },
            {
                "leg_id": "leg-good-backup",
                "base_url": "http://127.0.0.1:9162",
                "protocol": "openai",
                "model_id": "gpt-4o",
                "error_script": failover_script,
            },
        ],
    )
    inb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-err-code-fo",
    )
    sel = select_candidate_legs(snap, inb.profile, client_id=cli.id)

    def _handler(req: httpx.Request) -> httpx.Response:
        if req.url.port == 9161:
            return httpx.Response(200, json={"unexpected_envelope": True})
        return httpx.Response(
            200,
            json={
                "id": "ok-1",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )

    def _translate(raw_d: dict[str, Any], rb: Any, _eff_tx: Any) -> StreamConsumerResult:
        from protocol_bridge import translate_response

        out = translate_response(raw_d, rb.up_proto, inb.src_proto, model_id=rb.model_id, capabilities=rb.capabilities)
        return StreamConsumerResult(True, 200, body=out)

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inb,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key),
                non_stream_translator=_translate,
            )

    out = asyncio.run(_run())
    assert out.ok is True and len(out.attempts) == 2
    assert out.attempts[0].error_code == "missing_choices"
    assert out.attempts[0].error_wire_shape is not None
    assert out.attempts[1].error_code == ""


def test_bug08_executor_binds_active_secrets_for_jsonl_and_capture_redaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging

    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L3_protocol_bridge.log_event_pipeline import (
        BridgeRecordCaptureHandler,
        attach_runtime_file_handlers,
        detach_runtime_file_handlers,
    )

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    custom_sec = "custom-tok-99887766"
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "leg-b8",
            "base_url": "http://127.0.0.1:9175",
            "protocol": "openai",
            "model_id": "gpt-4o",
            "secrets": [custom_sec],
        }],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-b8-redact",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    def _handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "c1", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]})

    main_jsonl, _err_jsonl = attach_runtime_file_handlers(tmp_path, level="DEBUG")
    cap_handler = BridgeRecordCaptureHandler()
    app_logger = logging.getLogger("app")
    prev_level = app_logger.level
    app_logger.setLevel(logging.DEBUG)
    app_logger.addHandler(cap_handler)
    col = RequestEventCollector()

    def _warn_translator(raw_d: dict[str, Any], _rb: Any, _tx: Any) -> StreamConsumerResult:
        logging.getLogger("app.test_b8").warning("upstream echo %s", custom_sec)
        return StreamConsumerResult(True, 200, body=raw_d)

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            with bind_log_context(LogCorrelationContext(request_id="req-b8-redact", trace_id="trc-b8"), collector=col):
                return await execute_upstream_request(
                    inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                    options=ExecutionOptions(aead_key=key), non_stream_translator=_warn_translator,
                )

    try:
        out = asyncio.run(_run())
        assert out.ok is True
        jsonl_text = main_jsonl.read_text(encoding="utf-8")
        events_dump = json.dumps(col.snapshot())
        assert custom_sec not in jsonl_text and "[REDACTED]" in jsonl_text
        assert custom_sec not in events_dump and "[REDACTED]" in events_dump
    finally:
        app_logger.removeHandler(cap_handler)
        app_logger.setLevel(prev_level)
        detach_runtime_file_handlers()


def test_rem09_buffered_stream_timeout_includes_stream_duration_in_attempt_latency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_client_capabilities
    from app.atoms.L3_protocol_bridge.stream_sse_consumer import consume_upstream_stream

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "leg-slow-st",
            "base_url": "http://127.0.0.1:9181",
            "protocol": "openai",
            "model_id": "gpt-4o",
            "error_script": {c: [{"action": "stop"}] for c in ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")},
        }],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        client_id=cli.id,
        request_id="req-rem09-buf",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    class _DelayedTimeoutStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"id":"1","choices":[{"index":0,"delta":{"content":"hi"}}]}\n\n'
            await asyncio.sleep(0.035)
            raise httpx.ReadTimeout("stream body timed out")

    def _handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=_DelayedTimeoutStream())

    async def _buf(os_obj: OpenUpstreamStream) -> StreamConsumerResult:
        return await consume_upstream_stream(
            os_obj, src_proto="openai", session_id="s-rem09", sidecar=None,
            client_caps=resolve_client_capabilities("openai"), bridge_to_json=True,
        )

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key), stream_consumer=_buf,
            )

    out = asyncio.run(_run())
    assert out.ok is False and out.status_code == 504
    assert len(out.attempts) == 1
    assert out.attempts[0].status_code == 504
    assert out.attempts[0].error_class == "timeout"
    assert out.attempts[0].latency_ms >= 20.0
    assert out.stream_wire_trace is not None


def test_rem13_rc11_retry_followed_by_cap_reached_preserves_attempt_no(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "leg-rc11-cap",
            "base_url": "http://127.0.0.1:9182",
            "protocol": "anthropic",
            "model_id": "claude-sonnet-4",
            "provider_pcaps": {
                "origin_protocol": "anthropic",
                "thinking_api_style": "anthropic_between_tools",
                "anthropic_api_version": "2026-10-21",
            },
            "error_script": {
                "5xx": [{"action": "retry", "times": 10}, {"action": "stop"}],
                **{c: [{"action": "stop"}] for c in ("429", "timeout", "stream_error", "key_exhausted", "4xx")},
            },
        }],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "thinking": {"type": "enabled", "budget_tokens": 512},
            "messages": [
                {"role": "user", "content": "Go."},
                {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "sig_bad"}, {"type": "text", "text": "x"}]},
                {"role": "user", "content": "Next."},
            ],
        },
        client_id=cli.id,
        request_id="req-rem13-rc11",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    calls = {"n": 0}

    def _handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                400,
                json={"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}},
            )
        if calls["n"] == 2:
            # Post-RC11 retry returns HTTP 200 non-JSON -> handle_non_stream_response emits NH_UPSTREAM_INVALID_PAYLOAD
            return httpx.Response(200, content=b"<html>bad gateway</html>")
        return httpx.Response(500, json={"type": "error", "error": {"type": "api_error", "message": "upstream 500"}})

    col = RequestEventCollector()

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            with bind_log_context(LogCorrelationContext(request_id="req-rem13-rc11", trace_id="trc-rem13"), collector=col):
                return await execute_upstream_request(
                    inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                    options=ExecutionOptions(aead_key=key),
                )

    out = asyncio.run(_run())
    assert out.ok is False and out.status_code == 502
    assert len(out.attempts) == 7
    assert out.attempts[0].attempt_no == 1 and out.attempts[0].script_action == "rc11_retry"
    assert out.attempts[1].attempt_no == 2 and out.attempts[1].recovered is True
    assert out.attempts[-1].attempt_no == 7 and out.attempts[-1].cap_reached is True
    evs = col.snapshot()
    rc11_ev = next(e for e in evs if e["event_code"] == "NH_RC11_RECOVERY_APPLIED")
    inv_ev = next(e for e in evs if e["event_code"] == "NH_UPSTREAM_INVALID_PAYLOAD")
    cap_ev = next(e for e in evs if e["event_code"] == "NH_ES_CAP_REACHED")
    assert rc11_ev["attempt_no"] == 1 and rc11_ev["attempt_uid"] == "req-rem13-rc11:a1"
    assert inv_ev["attempt_no"] == 2 and inv_ev["attempt_uid"] == "req-rem13-rc11:a2"
    assert cap_ev["attempt_no"] == 7 and cap_ev["attempt_uid"] == "req-rem13-rc11:a7"


def test_turn_limit_reactive_provider_skip_and_no_cooldown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage, reset_turn_usage_store

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key.decode())
    reset_turn_usage_store()
    db_path = tmp_path / "l3_reactive_tl.db"
    init_database(db_path)
    with transaction(db_path) as conn:
        create_provider(conn, {
            "id": "p1", "name": "P1", "prefix": "P1", "base_url": "http://127.0.0.1:9191",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 20, "turn_limit_error_patterns": ["custom prompt cap"],
        })
        create_leg(conn, {"id": "P1-1", "provider_id": "p1", "name": "L1", "model_id": "gpt-4o"})
        add_leg_credential(conn, "P1-1", {"id": "c-p1-1", "cred_type": "api_key", "label": "k1", "secret": "sk-p1-1-secret"})
        create_leg(conn, {"id": "P1-2", "provider_id": "p1", "name": "L2", "model_id": "gpt-4o"})
        add_leg_credential(conn, "P1-2", {"id": "c-p1-2", "cred_type": "api_key", "label": "k2", "secret": "sk-p1-2-secret"})
        create_provider(conn, {
            "id": "p2", "name": "P2", "prefix": "P2", "base_url": "http://127.0.0.1:9192",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {"id": "P2-1", "provider_id": "p2", "name": "B1", "model_id": "gpt-4o"})
        add_leg_credential(conn, "P2-1", {"id": "c-p2-1", "cred_type": "api_key", "label": "k3", "secret": "sk-p2-1-secret"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T-TL", id="tpl-tl")
        for lid in ("P1-1", "P1-2", "P2-1"):
            add_leg(conn, ctx, d["draft_id"], template_id="tpl-tl", leg_id=lid)
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-tl")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])
    snap = refresh_snapshot_from_db(db_path, force=True)
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli-assistant", request_id="req-tl-react",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id="cli-assistant")
    ports: list[int] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        ports.append(req.url.port or 0)
        if req.url.port == 9191:
            return httpx.Response(400, json={"error": {"message": "Custom Prompt Cap hit on turn"}})
        return httpx.Response(200, json={
            "id": "c_ok", "model": "gpt-4o",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "backup ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    col = RequestEventCollector()

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            with bind_log_context(LogCorrelationContext(request_id="req-tl-react"), collector=col):
                return await execute_upstream_request(
                    inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                    options=ExecutionOptions(
                        db_path=db_path, aead_key=key, session_id="sess-react",
                        turn_id="turn-react-1", turn_source="payload:user_turn",
                    ),
                )

    out = asyncio.run(_run())
    assert out.ok is True and out.leg.id == "P2-1"
    # P1-1 failed reactive at provider level -> sibling leg P1-2 skipped as gate_blocked (never called port 9191 twice)
    assert ports == [9191, 9192]
    assert out.attempts[0].error_class == "turn_limit" and out.attempts[0].error_code == "turn_limit_reached"
    assert out.attempts[1].attempt_kind == "gate_blocked" and "Provider" in out.attempts[1].gate_reason
    tu = get_turn_usage(db_path, "sess-react", "turn-react-1", turn_source="payload:user_turn")
    assert tu.is_provider_exhausted("p1") and tu.provider_used("p2") == 1
    evs = col.snapshot()
    assert any(e["event_code"] == "NH_TURN_LIMIT_REACTIVE" and e["field"] == "provider" for e in evs)
    assert any(
        e["event_code"] == "NH_TURN_LIMIT_BLOCKED" and e["leg_id"] == "P1-2" and e["context"]["phase"] == "failover"
        for e in evs
    )
    with sqlite3.connect(db_path) as conn:
        st1 = conn.execute("SELECT status FROM leg_credentials WHERE id = 'c-p1-1'").fetchone()[0]
    assert st1 == "active"  # NEVER punished with global cooldown/dead
    reset_turn_usage_store()


def test_executor_hook_ua_override_and_rc11_continuity(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "leg-hk-rc11",
            "base_url": "http://127.0.0.1:9195",
            "protocol": "anthropic",
            "model_id": "claude-sonnet-4",
            "provider_extra": {"ua_mode": "fallback", "user_agent": "ProvFallback/1.0", "extra_headers": {"X-Layer": "prov"}},
            "provider_pcaps": {"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive", "anthropic_api_version": "2026-10-21"},
        }],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/messages",
        headers={"User-Agent": "python-httpx/0.27.0"},
        payload={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "thinking": {"type": "adaptive"},
            "messages": [
                {"role": "user", "content": "Go."},
                {"role": "assistant", "content": [{"type": "thinking", "thinking": "t", "signature": "bad"}, {"type": "text", "text": "x"}]},
                {"role": "user", "content": "Continue."},
            ],
        },
        client_id=cli.id,
        request_id="req-hk-rc11",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    hooked_cands = tuple(
        CandidateLegDecision(
            leg=c.leg, provider=c.provider, gate=c.gate, initial_cred=c.initial_cred, credentials=c.credentials,
            hook_ua_mode="override", hook_user_agent="ChainHookUA/3.0", hook_headers={"X-Layer": "hook"}, hook_ids=("hk-1",),
        )
        for c in sel.candidates
    )
    sel_hook = RouteSelection(template=sel.template, client=sel.client, candidates=hooked_cands)
    seen: list[dict[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append({k.lower(): v for k, v in req.headers.items()})
        if len(seen) == 1:
            return httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}})
        return httpx.Response(200, json={"id": "m_hk", "type": "message", "role": "assistant", "model": "claude-sonnet-4", "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 5, "output_tokens": 2}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound, sel_hook, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, inbound_headers={"User-Agent": "python-httpx/0.27.0"}),
            )

    out = asyncio.run(_run())
    assert out.ok is True and len(seen) == 2
    assert seen[0]["user-agent"] == "ChainHookUA/3.0" and seen[0]["x-layer"] == "hook"
    assert seen[1]["user-agent"] == "ChainHookUA/3.0" and seen[1]["x-layer"] == "hook"


def test_executor_per_leg_turn_limit_stop_vs_failover_and_session_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L1_persistence.turn_usage_tracker import reset_turn_usage_store

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    reset_turn_usage_store()

    # 1) Legacy template.stop_on_turn_limit=True does NOT stop when leg turn_limit is next_leg; per-leg stop DOES return 400
    snap_leg, cli_leg = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "provider_id": "p-tl1", "leg_id": "leg-tl1", "base_url": "http://127.0.0.1:9196",
                "provider_extra": {},
                "error_script": {**PRESET_SCRIPTS["standard"], "turn_limit": [{"action": "next_leg"}]},
            },
            {
                "provider_id": "p-tl2", "leg_id": "leg-tl2", "base_url": "http://127.0.0.1:9197",
                "error_script": {**PRESET_SCRIPTS["standard"], "turn_limit": [{"action": "stop"}]},
            },
        ],
    )
    tpl_legacy = SnapshotTemplate(
        id=snap_leg.templates[0].id, name=snap_leg.templates[0].name, sort_order=0,
        leg_ids=snap_leg.templates[0].leg_ids, stop_on_turn_limit=True,
    )
    inb1 = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli_leg.id, request_id="req-tl-leg",
    )
    sel_base = select_candidate_legs(snap_leg, inb1.profile, client_id=cli_leg.id)
    sel_legacy = RouteSelection(template=tpl_legacy, client=sel_base.client, candidates=sel_base.candidates)

    def _tl_handler(req: httpx.Request) -> httpx.Response:
        if req.url.port == 9196:
            return httpx.Response(429, json={"error": {"message": "turn limit reached on leg 1"}})
        return httpx.Response(429, json={"error": {"message": "turn limit reached on leg 2"}})

    async def _run_tl():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_tl_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inb1, sel_legacy, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, session_id="s-leg-stop", turn_id="t-1", turn_source="header"),
            )

    res_tl = asyncio.run(_run_tl())
    assert res_tl.ok is False and res_tl.status_code == 400
    assert res_tl.error_body is not None and res_tl.error_body["error"]["code"] == "session_turn_limit_exceeded"
    assert [a.leg_id for a in res_tl.attempts] == ["leg-tl1", "leg-tl2"]

    # 2) Session-scoped reactive exhaustion blocks across different turn_ids + proactive leg stop returns 400
    db_path = tmp_path / "sess_scope.db"
    init_database(db_path)
    with transaction(db_path) as conn:
        create_provider(conn, {
            "id": "ps1", "name": "PS1", "prefix": "PS1", "base_url": "http://127.0.0.1:9198",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 105, "turn_limit_scope": "session",
        })
        create_leg(conn, {
            "id": "PS1-1", "provider_id": "ps1", "name": "L1", "model_id": "gpt-4o",
            "error_script": {**PRESET_SCRIPTS["standard"], "turn_limit": [{"action": "stop"}]},
        })
        add_leg_credential(conn, "PS1-1", {"id": "c-ps1", "cred_type": "api_key", "label": "k1", "secret": "sk-ps1-secret"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T-S", id="tpl-s")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-s", leg_id="PS1-1")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-s")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap_s = refresh_snapshot_from_db(db_path, force=True)
    inb_s1 = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "1"}]},
        client_id="cli-assistant", request_id="req-s1",
    )
    sel_s1 = select_candidate_legs(snap_s, inb_s1.profile, client_id="cli-assistant")
    calls = {"n": 0}

    def _sess_handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, json={"error": {"message": "prompt turn limit exceeded"}})

    async def _run_s(sel_arg, tid):
        async with httpx.AsyncClient(transport=httpx.MockTransport(_sess_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inb_s1, sel_arg, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(db_path=db_path, session_id="sess-xc-1", turn_id=tid, turn_source="header"),
            )

    r1 = asyncio.run(_run_s(sel_s1, "t-1"))
    assert r1.status_code == 400 and calls["n"] == 1
    # Turn 2 in same session_id is blocked proactively by session scope (0 upstream calls)
    r2 = asyncio.run(_run_s(sel_s1, "t-2"))
    assert r2.status_code == 400 and calls["n"] == 1
    assert r2.attempts[0].attempt_kind == "gate_blocked" and "hết lượt phiên" in r2.attempts[0].gate_reason.lower()
    reset_turn_usage_store()


@pytest.mark.parametrize("next_leg", [False, True], ids=["standard-stop", "configured-next-leg"])
def test_executor_403_client_not_allowed_obeys_script_without_killing_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, next_leg: bool,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    aead_key = Fernet.generate_key().decode()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", aead_key)
    db_path = tmp_path / "client_not_allowed.db"
    reset_snapshot_store()
    init_database(db_path)
    with transaction(db_path) as conn:
        create_provider(conn, {
            "id": "p-xc", "name": "XC", "prefix": "XC", "base_url": "http://127.0.0.1:9199",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
        })
        leg_data = {"id": "XC-1", "provider_id": "p-xc", "name": "XC1", "model_id": "gpt-5"}
        if next_leg:
            leg_data["error_script"] = {**PRESET_SCRIPTS["standard"], "4xx": [{"action": "next_leg"}]}
        create_leg(conn, leg_data)
        add_leg_credential(conn, "XC-1", {"id": "k-xc-1", "cred_type": "api_key", "label": "k1", "secret": "sk-xc-key-one-1111"})
        add_leg_credential(conn, "XC-1", {"id": "k-xc-2", "cred_type": "api_key", "label": "k2", "secret": "sk-xc-key-two-2222"})
        create_provider(conn, {
            "id": "p-bak", "name": "BAK", "prefix": "BK", "base_url": "http://127.0.0.1:9200",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {"id": "BK-1", "provider_id": "p-bak", "name": "BK1", "model_id": "gpt-5"})
        add_leg_credential(conn, "BK-1", {"id": "k-bak-1", "cred_type": "api_key", "label": "bk", "secret": "sk-bak-key-3333"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T-403", id="tpl-403")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-403", leg_id="XC-1")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-403", leg_id="BK-1")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-403")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap = refresh_snapshot_from_db(db_path, force=True)
    inb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli-assistant", request_id="req-403-cna",
    )
    sel = select_candidate_legs(snap, inb.profile, client_id="cli-assistant")
    called: list[tuple[int, str]] = []

    def _handler(req: httpx.Request) -> httpx.Response:
        called.append((req.url.port or 0, req.headers.get("Authorization", "")))
        if req.url.port == 9199:
            return httpx.Response(403, json={"error": {"message": "client_not_allowed"}})
        return httpx.Response(200, json={
            "id": "ok-403", "model": "gpt-5",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "backup"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
            return await execute_upstream_request(inb, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))

    out = asyncio.run(_run())
    if next_leg:
        assert out.ok is True and out.leg.id == "BK-1"
        assert len(called) == 2 and called[0][0] == 9199 and called[1][0] == 9200
        assert "1111" in called[0][1] and "3333" in called[1][1]
    else:
        assert out.ok is False and out.status_code == 403 and out.outcome_category == "client_4xx"
        assert called == [(9199, "Bearer sk-xc-key-one-1111")]
        assert len(out.attempts) == 1
    assert out.attempts[0].error_class == "4xx" and out.attempts[0].status_code == 403
    assert "client_not_allowed" in out.attempts[0].error_message
    assert out.attempts[0].script_action == ("next_leg" if next_leg else "stop")
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT id, status, last_error FROM leg_credentials WHERE id IN ('k-xc-1', 'k-xc-2') ORDER BY id").fetchall()
    assert rows == [("k-xc-1", "active", ""), ("k-xc-2", "active", "")]
    assert get_current_snapshot().credentials_by_id["k-xc-1"].status == "active"
    assert get_current_snapshot().credentials_by_id["k-xc-2"].status == "active"


def test_diamond_dag_skips_dead_cred_across_branches_but_allows_403_cna_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {
                "leg_id": "leg-shared", "base_url": "http://127.0.0.1:9201", "model_id": "gpt-4o",
                "secrets": ["sk-shared-1111"],
                "error_script": {**PRESET_SCRIPTS["standard"], "4xx": [{"action": "next_leg"}]},
            },
            {
                "leg_id": "leg-bak", "base_url": "http://127.0.0.1:9202", "model_id": "gpt-4o",
                "secrets": ["sk-bak-2222"],
            },
        ],
    )
    cand_shared = CandidateLegDecision(
        snap.legs_by_id["leg-shared"], snap.providers_by_id["prov-0"], GateResult(True, ""),
        snap.legs_by_id["leg-shared"].credentials[0], snap.legs_by_id["leg-shared"].credentials,
        hook_ua_mode="override", hook_user_agent="BranchA/1.0",
    )
    cand_shared_b = CandidateLegDecision(
        snap.legs_by_id["leg-shared"], snap.providers_by_id["prov-0"], GateResult(True, ""),
        snap.legs_by_id["leg-shared"].credentials[0], snap.legs_by_id["leg-shared"].credentials,
        hook_ua_mode="override", hook_user_agent="BranchB/1.0",
    )
    cand_bak = CandidateLegDecision(
        snap.legs_by_id["leg-bak"], snap.providers_by_id["prov-1"], GateResult(True, ""),
        snap.legs_by_id["leg-bak"].credentials[0], snap.legs_by_id["leg-bak"].credentials,
    )
    sel = RouteSelection(
        template=snap.templates[0], client=cli, candidates=(cand_shared, cand_shared_b, cand_bak),
    )
    inb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id, request_id="req-dia-a2",
    )

    # 1) Branch A gets 401 (kills sk-shared-1111) -> Branch B skips sk-shared-1111 -> Branch C (sk-bak-2222) succeeds
    seen_dead: list[tuple[str, str]] = []

    def _h_dead(req: httpx.Request) -> httpx.Response:
        seen_dead.append((req.headers.get("Authorization", ""), req.headers.get("User-Agent", "")))
        if "1111" in req.headers.get("Authorization", ""):
            return httpx.Response(401, json={"error": {"message": "invalid api key"}})
        return httpx.Response(200, json={
            "id": "ok1", "model": "gpt-4o",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "bak"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async def _run_dead():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_h_dead), follow_redirects=False) as hc:
            return await execute_upstream_request(inb, sel, http_client=hc, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    out_dead = asyncio.run(_run_dead())
    assert out_dead.ok is True and out_dead.leg.id == "leg-bak"
    assert [a[0] for a in seen_dead] == ["Bearer sk-shared-1111", "Bearer sk-bak-2222"]
    assert seen_dead[0][1] == "BranchA/1.0"

    # 2) Branch A gets 403 client_not_allowed (key stays active!) -> Branch B with BranchB/1.0 STILL retries sk-shared-1111 -> 200
    seen_cna: list[tuple[str, str]] = []

    def _h_cna(req: httpx.Request) -> httpx.Response:
        ua = req.headers.get("User-Agent", "")
        seen_cna.append((req.headers.get("Authorization", ""), ua))
        if ua == "BranchA/1.0":
            return httpx.Response(403, json={"error": {"message": "client_not_allowed"}})
        return httpx.Response(200, json={
            "id": "ok2", "model": "gpt-4o",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "branch-b"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    async def _run_cna():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_h_cna), follow_redirects=False) as hc:
            return await execute_upstream_request(inb, sel, http_client=hc, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

    out_cna = asyncio.run(_run_cna())
    assert out_cna.ok is True and out_cna.leg.id == "leg-shared"
    assert seen_cna == [("Bearer sk-shared-1111", "BranchA/1.0"), ("Bearer sk-shared-1111", "BranchB/1.0")]


def test_executor_custom_rule_event_retry_after_delay_and_after_failures_filter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time as _time
    from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
    from app.atoms.L2_domain.error_script_custom_rules import clear_all_failure_streaks
    from app.atoms.L3_protocol_bridge import upstream_stream_outcome as uso_pkg

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", Fernet.generate_key().decode())
    clear_all_failure_streaks()
    db_path = tmp_path / "es_exec_full.db"
    reset_snapshot_store()
    init_database(db_path)

    es = {
        "5xx": [{"action": "retry", "times": 1, "delay_ms": 10}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15, "respect_retry_after": True, "after_failures": 2}, {"action": "next_key"}, {"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "next_leg"}],
        "key_exhausted": [{"action": "next_leg"}],
        "4xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "custom_rules": [{"id": "cr-waf", "name": "WAF451", "status_codes": [451], "body_pattern": "waf", "steps": [{"action": "next_leg"}]}],
    }
    with transaction(db_path) as conn:
        create_provider(conn, {
            "id": "p-es", "name": "PES", "prefix": "ES", "base_url": "http://127.0.0.1:9215",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {"id": "ES-1", "provider_id": "p-es", "name": "ES1", "model_id": "gpt-5", "error_script": es})
        add_leg_credential(conn, "ES-1", {"id": "k-es-1", "cred_type": "api_key", "label": "k1", "secret": "sk-es-1-1111"})
        add_leg_credential(conn, "ES-1", {"id": "k-es-2", "cred_type": "api_key", "label": "k2", "secret": "sk-es-2-2222"})
        ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")
        d = create_draft(conn, ctx)
        create_template(conn, ctx, d["draft_id"], name="T-ES", id="tpl-es")
        add_leg(conn, ctx, d["draft_id"], template_id="tpl-es", leg_id="ES-1")
        assign_template(conn, ctx, d["draft_id"], client_id="cli-assistant", request_type="TEXT_TOOL", template_id="tpl-es")
        commit_draft(conn, ctx, d["draft_id"], base_version=d["base_version"])

    snap = refresh_snapshot_from_db(db_path, force=True)
    inb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id="cli-assistant", request_id="req-es-e2e",
    )
    sel = select_candidate_legs(snap, inb.profile, client_id="cli-assistant")

    slept_ms: list[int] = []
    orig_sleep = uso_pkg.atom.maybe_sleep_retry

    async def _track_sleep(delay_ms: int) -> None:
        if delay_ms > 0:
            slept_ms.append(delay_ms)
        await orig_sleep(delay_ms)

    monkeypatch.setattr(uso_pkg.atom, "maybe_sleep_retry", _track_sleep)
    monkeypatch.setattr("app.atoms.L3_protocol_bridge.upstream_http_executor.atom.maybe_sleep_retry", _track_sleep)

    calls = {"n": 0}

    def _handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        n = calls["n"]
        # Req 1: k-es-1 -> 400 (client 4xx ignored for streak) -> retry -> k-es-1 -> 429 (streak=1 < 2, skip cooldown!) -> next_key k-es-2 -> 200
        if n == 1:
            return httpx.Response(400, json={"error": {"message": "bad_request"}})
        if n == 2:
            return httpx.Response(429, headers={"Retry-After": "45"}, json={"error": {"message": "rate limit 1"}})
        if n == 3:
            return httpx.Response(200, json={"id": "ok1", "model": "gpt-5", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "r1"}}]})
        # Req 2: k-es-1 still active -> 429 (streak=2 >= 2, cooldown Retry-After=45s!) -> next_key k-es-2 -> 500 (delay_ms=10) -> retry -> 200
        if n == 4:
            return httpx.Response(429, headers={"Retry-After": "45"}, json={"error": {"message": "rate limit 2"}})
        if n == 5:
            return httpx.Response(500, json={"error": {"message": "srv"}})
        if n == 6:
            return httpx.Response(200, json={"id": "ok2", "model": "gpt-5", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "r2"}}]})
        # Req 3: 451 custom rule WAF451
        return httpx.Response(451, text="Blocked by WAF firewall")

    async def _run(collector: RequestEventCollector):
        with bind_log_context(LogCorrelationContext(request_id="req-es-e2e"), collector=collector):
            async with httpx.AsyncClient(transport=httpx.MockTransport(_handler), follow_redirects=False) as client:
                r1 = await execute_upstream_request(inb, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))
                r2 = await execute_upstream_request(inb, sel, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))
                sel_waf = select_candidate_legs(refresh_snapshot_from_db(db_path, force=True), inb.profile, client_id="cli-assistant")
                r3 = await execute_upstream_request(inb, sel_waf, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(db_path=db_path))
                return r1, r2, r3

    col = RequestEventCollector()
    now_before = _time.time()
    out1, out2, out3 = asyncio.run(_run(col))
    assert out1.ok is True and out1.cred.cred_id == "k-es-2"
    assert slept_ms == [10]
    assert out2.ok is True and out2.cred.cred_id == "k-es-2"
    assert out3.ok is False and out3.status_code == 451 and out3.attempts[0].script_action == "next_leg"
    with sqlite3.connect(db_path) as conn:
        st1, cd1 = conn.execute("SELECT status, cooldown_until FROM leg_credentials WHERE id = 'k-es-1'").fetchone()
    assert st1 == "cooldown" and cd1 is not None and cd1 >= now_before + 35.0
    assert any(ev.get("event_code") == "NH_ES_CUSTOM_RULE_MATCHED" and ev["context"]["rule_id"] == "cr-waf" for ev in col.events)
    clear_all_failure_streaks()


def test_cooldown_starts_when_429_arrives_after_delay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """BUG-07: Retry-After delta cộng từ lúc nhận 429, không từ đầu request."""
    import time as _time
    from types import SimpleNamespace

    import app.atoms.L3_protocol_bridge.upstream_http_executor.atom as executor
    from app.atoms.L2_domain.error_script_rules import normalize_error_script, validate_error_script

    key = Fernet.generate_key()
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", key.decode())
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    db_path = tmp_path / "bug07.db"
    init_database(db_path)
    reset_snapshot_store()
    script = normalize_error_script({
        "429": [dict(action="cooldown_key", seconds=15, respect_retry_after=True), {"action": "stop"}],
    })
    assert not validate_error_script(script)[0]
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[{
            "leg_id": "A", "provider_id": "P", "protocol": "openai", "base_url": "https://93.184.216.34",
            "model_id": "gpt-4o", "error_script": script,
            "secrets": [dict(secret="synthetic-offline-a", key_generation=2)],
        }],
    )
    with transaction(db_path) as conn:
        create_provider(conn, {
            "id": "P", "name": "Provider", "prefix": "PX", "base_url": "https://93.184.216.34",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
        })
        create_leg(conn, {"id": "A", "provider_id": "P", "name": "A", "model_id": "gpt-4o"})
        add_leg_credential(conn, "A", {"id": "A-c0", "cred_type": "api_key", "label": "A", "secret": "synthetic-offline-a"})
        gen = conn.execute("SELECT key_generation FROM leg_credentials WHERE id='A-c0'").fetchone()[0]
        assert gen == snap.legs_by_id["A"].credentials[0].key_generation
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id, request_id="req-bug07",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)
    clock = [_time.time()]

    def handler(req: httpx.Request) -> httpx.Response:
        clock[0] += 50.0
        return httpx.Response(429, text="busy", headers={"Retry-After": "45"})

    monkeypatch.setattr(executor, "time", SimpleNamespace(time=lambda: clock[0]))

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound, sel, http_client=client, sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, db_path=db_path, ssrf_resolve_dns=False),
            )

    res = asyncio.run(_run())
    assert res.status_code == 429 and res.response_headers["retry-after"] == "45"
    with sqlite3.connect(db_path) as conn:
        state, until = conn.execute("SELECT status, cooldown_until FROM leg_credentials WHERE id='A-c0'").fetchone()
    assert (state, until - clock[0]) == ("cooldown", 45.0)


def test_paused_and_chain_disabled_legs_skipped_silently_without_gate_blocked_attempts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    key = Fernet.generate_key()
    base_url = "http://127.0.0.1:9199"
    snap_base, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "L-prov-paused", "provider_id": "p-paused", "base_url": base_url, "model_id": "gpt-4o"},
            {"leg_id": "L-disabled", "provider_id": "p-ok", "base_url": base_url, "model_id": "gpt-4o"},
            {"leg_id": "L-chain-off", "provider_id": "p-ok", "base_url": base_url, "model_id": "gpt-4o"},
            {"leg_id": "L-gate-real", "provider_id": "p-ok", "base_url": base_url, "model_id": "gpt-4o",
             "ui_caps": {"TEXT": {"supported": True, "mode": "block"}, "TOOL": {"supported": True, "mode": "allow"}}},
            {"leg_id": "L-ok", "provider_id": "p-ok", "base_url": base_url, "model_id": "gpt-4o"},
        ],
    )
    from dataclasses import replace as dc_replace
    provs = dict(snap_base.providers_by_id)
    provs["p-paused"] = dc_replace(provs["p-paused"], status="paused")
    legs = dict(snap_base.legs_by_id)
    legs["L-disabled"] = dc_replace(legs["L-disabled"], enabled=False)

    # 1. Chain with paused provider leg + disabled leg + chain-disabled leg before active leg -> 1 attempt only
    tpl_1 = SnapshotTemplate(
        id="tpl-1", name="Main", sort_order=0,
        leg_ids=("L-prov-paused", "L-disabled", "L-chain-off", "L-ok"),
        items=(
            {"type": "leg", "leg_id": "L-prov-paused"},
            {"type": "leg", "leg_id": "L-disabled"},
            {"type": "leg", "leg_id": "L-chain-off", "enabled": False},
            {"type": "leg", "leg_id": "L-ok"},
        ),
    )
    snap_1 = dc_replace(snap_base, providers_by_id=provs, legs_by_id=legs, templates=(tpl_1,), templates_by_id={"tpl-1": tpl_1})
    inb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions", headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id, request_id="req-paused-skip-1",
    )

    def _ok_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "ok", "model": "gpt-4o", "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]})

    async def _run_all():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler), follow_redirects=False) as client:
            sel_1 = select_candidate_legs(snap_1, inb.profile, client_id=cli.id)
            out_1 = await execute_upstream_request(inb, sel_1, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

            # 2. Chain with real gate-blocked leg + paused leg + active leg -> 2 attempts (paused omitted)
            tpl_2 = SnapshotTemplate(
                id="tpl-1", name="Main", sort_order=0,
                leg_ids=("L-gate-real", "L-prov-paused", "L-ok"),
                items=({"type": "leg", "leg_id": "L-gate-real"}, {"type": "leg", "leg_id": "L-prov-paused"}, {"type": "leg", "leg_id": "L-ok"}),
            )
            snap_2 = dc_replace(snap_base, providers_by_id=provs, legs_by_id=legs, templates=(tpl_2,), templates_by_id={"tpl-1": tpl_2})
            sel_2 = select_candidate_legs(snap_2, inb.profile, client_id=cli.id)
            out_2 = await execute_upstream_request(inb, sel_2, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))

            # 3. Chain where all legs are paused -> 503 gate_blocked_all, empty attempts, all-paused message
            tpl_3 = SnapshotTemplate(
                id="tpl-1", name="Main", sort_order=0,
                leg_ids=("L-prov-paused", "L-disabled", "L-chain-off"),
                items=(
                    {"type": "leg", "leg_id": "L-prov-paused"},
                    {"type": "leg", "leg_id": "L-disabled"},
                    {"type": "leg", "leg_id": "L-chain-off", "enabled": False},
                ),
            )
            snap_3 = dc_replace(snap_base, providers_by_id=provs, legs_by_id=legs, templates=(tpl_3,), templates_by_id={"tpl-1": tpl_3})
            sel_3 = select_candidate_legs(snap_3, inb.profile, client_id=cli.id)
            out_3 = await execute_upstream_request(inb, sel_3, http_client=client, sidecar=InMemoryLRUSidecar(), options=ExecutionOptions(aead_key=key))
            return out_1, out_2, out_3

    r1, r2, r3 = asyncio.run(_run_all())
    assert r1.ok and r1.status_code == 200
    assert len(r1.attempts) == 1
    assert r1.attempts[0].attempt_no == 1 and r1.attempts[0].leg_id == "L-ok" and r1.attempts[0].attempt_kind == "upstream_call"

    assert r2.ok and r2.status_code == 200
    assert len(r2.attempts) == 2
    assert r2.attempts[0].attempt_kind == "gate_blocked" and r2.attempts[0].leg_id == "L-gate-real"
    assert r2.attempts[1].attempt_kind == "upstream_call" and r2.attempts[1].leg_id == "L-ok"

    assert r3.ok is False and r3.status_code == 503 and r3.outcome_category == "gate_blocked_all"
    assert r3.attempts == ()
    assert "tạm dừng" in r3.final_error_message


def test_dns_resolution_failure_retries_same_leg_records_latency_and_keeps_loop_responsive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import time as _time

    key = Fernet.generate_key()
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-primary", "base_url": "https://primary.example.com", "model_id": "gpt-4o", "preset": "standard"},
            {"leg_id": "leg-backup", "base_url": "https://backup.example.com", "model_id": "gpt-4o", "preset": "standard"},
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-dns-retry-same-leg",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    dns_calls = 0

    def _flaky_dns(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        nonlocal dns_calls
        dns_calls += 1
        if dns_calls == 1:
            _time.sleep(0.05)
            raise socket.gaierror(11001, "DNS down")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", _flaky_dns)

    seen_hosts: list[str] = []

    def _ok_handler(req: httpx.Request) -> httpx.Response:
        seen_hosts.append(req.url.host)
        return httpx.Response(
            200,
            json={
                "id": "c1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
            },
        )

    async def _run_concurrent() -> tuple[Any, int]:
        ticks = 0
        done = asyncio.Event()

        async def _ticker() -> None:
            nonlocal ticks
            while not done.is_set():
                ticks += 1
                await asyncio.sleep(0.005)

        async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler), follow_redirects=False) as client:
            t_task = asyncio.create_task(_ticker())
            try:
                res = await execute_upstream_request(
                    inbound,
                    sel,
                    http_client=client,
                    sidecar=InMemoryLRUSidecar(),
                    options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=True, pin_dns_ip=False),
                )
            finally:
                done.set()
                await t_task
        return res, ticks

    res, ticks = asyncio.run(_run_concurrent())
    assert ticks >= 2
    assert dns_calls == 2
    assert seen_hosts == ["primary.example.com"]
    assert res.ok is True and res.status_code == 200 and res.outcome_category == "recovered"
    assert res.leg.id == "leg-primary"
    assert len(res.attempts) == 2
    a0, a1 = res.attempts
    assert a0.leg_id == "leg-primary" and a0.status_code == 502
    assert a0.error_class == "5xx" and a0.error_code == "dns_resolution_failed" and a0.script_action == "retry"
    assert a0.latency_ms >= 30.0
    assert a1.leg_id == "leg-primary" and a1.status_code == 200


def test_dns_failure_fail_closed_no_key_streak_and_real_ssrf_still_skips_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L2_domain.error_script_custom_rules import peek_cred_failures

    key = Fernet.generate_key()
    dns_script = {
        "5xx": [
            {"action": "cooldown_key", "seconds": 30, "after_failures": 2},
            {"action": "retry", "times": 1},
            {"action": "next_leg"},
        ],
        "429": [{"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "next_leg"}],
        "turn_limit": [{"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    }
    snap, cli = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-dns", "base_url": "https://down.example.com", "model_id": "gpt-4o", "error_script": dns_script},
            {"leg_id": "leg-ok", "base_url": "https://ok.example.com", "model_id": "gpt-4o", "preset": "standard"},
        ],
    )
    inbound = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli.id,
        request_id="req-dns-fail-closed",
    )
    sel = select_candidate_legs(snap, inbound.profile, client_id=cli.id)

    def _dns_always_fail_on_down(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        if host == "down.example.com":
            raise socket.gaierror(11001, "DNS down")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", _dns_always_fail_on_down)
    seen_hosts: list[str] = []

    def _ok_handler(req: httpx.Request) -> httpx.Response:
        seen_hosts.append(req.url.host)
        return httpx.Response(
            200,
            json={
                "id": "c1",
                "model": "gpt-4o",
                "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
            },
        )

    async def _run_dns_fail_closed():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound,
                sel,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=True, pin_dns_ip=False),
            )

    res = asyncio.run(_run_dns_fail_closed())
    assert res.ok is True and res.leg.id == "leg-ok"
    assert seen_hosts == ["ok.example.com"]
    assert peek_cred_failures("leg-dns-c0", "leg-dns") == 0
    dns_atts = [a for a in res.attempts if a.leg_id == "leg-dns"]
    assert len(dns_atts) == 2
    assert dns_atts[0].error_class == "5xx" and dns_atts[0].error_code == "dns_resolution_failed" and dns_atts[0].script_action == "retry"
    assert dns_atts[1].error_class == "5xx" and dns_atts[1].error_code == "dns_resolution_failed" and dns_atts[1].script_action == "next_leg"

    # Real SSRF (DNS returns private IP) must still classify as ssrf_blocked and short-circuit with 0 retries
    snap_reb, cli_reb = _make_snapshot_route(
        aead_key=key,
        legs_spec=[
            {"leg_id": "leg-rebind", "base_url": "https://rebind.example.com", "model_id": "gpt-4o", "preset": "persistent"},
            {"leg_id": "leg-ok", "base_url": "https://ok.example.com", "model_id": "gpt-4o", "preset": "standard"},
        ],
    )
    inbound_reb = adapt_inbound_request(
        endpoint_path="/v1/chat/completions",
        headers={},
        payload={"model": "router", "messages": [{"role": "user", "content": "hi"}]},
        client_id=cli_reb.id,
        request_id="req-dns-rebind",
    )
    sel_reb = select_candidate_legs(snap_reb, inbound_reb.profile, client_id=cli_reb.id)

    def _dns_private(host: str, port: int, *args: Any, **kwargs: Any) -> list[Any]:
        if host == "rebind.example.com":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", port))]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", _dns_private)
    seen_hosts.clear()

    async def _run_rebind():
        async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler), follow_redirects=False) as client:
            return await execute_upstream_request(
                inbound_reb,
                sel_reb,
                http_client=client,
                sidecar=InMemoryLRUSidecar(),
                options=ExecutionOptions(aead_key=key, ssrf_resolve_dns=True, pin_dns_ip=False),
            )

    res_reb = asyncio.run(_run_rebind())
    assert res_reb.ok is True and res_reb.leg.id == "leg-ok"
    assert seen_hosts == ["ok.example.com"]
    reb_atts = [a for a in res_reb.attempts if a.leg_id == "leg-rebind"]
    assert len(reb_atts) == 1 and reb_atts[0].error_class == "ssrf_blocked" and reb_atts[0].script_action == "next_leg"
