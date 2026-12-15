"""Integration tests running protocol-bridge RouterConformanceHarness (7/7) & RC11 against real L3 atoms."""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple, Union

import httpx
import pytest
from cryptography.fernet import Fernet

PB_TESTS_DIR = Path(os.environ.get("NH_PROTOCOL_BRIDGE_DIR") or (Path(__file__).resolve().parents[2].parent / "protocol-bridge")) / "tests"
if str(PB_TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(PB_TESTS_DIR))

from conformance_harness import RouterConformanceHarness, RouterTransport, UpstreamAttemptRecord  # noqa: E402
from protocol_bridge import InMemoryLRUSidecar  # noqa: E402
from protocol_bridge.types import CanonicalUsage, ProtocolName  # noqa: E402

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, mask_secret  # noqa: E402
from app.atoms.L1_persistence.snapshot_ram_cache import (  # noqa: E402
    RoutingSnapshot,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
)
from app.atoms.L2_domain.error_script_engine import PRESET_SCRIPTS  # noqa: E402
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request  # noqa: E402
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions  # noqa: E402


class _ChunkedByteStream(httpx.AsyncByteStream):
    def __init__(self, chunks: Sequence[bytes]) -> None:
        self._chunks = list(chunks)

    async def __aiter__(self):
        for chunk in self._chunks:
            yield chunk


class NhRouterL3Transport:
    """Real L3_protocol_bridge adapter satisfying protocol-bridge RouterTransport."""

    def __init__(self) -> None:
        self.sidecar = InMemoryLRUSidecar()
        self.recorded_attempts: List[UpstreamAttemptRecord] = []
        self.recorded_usage: List[CanonicalUsage] = []
        self._hop_counter = 0
        self._aead_key = Fernet.generate_key()

    def _build_snapshot(self, candidate_legs: Sequence[Dict[str, Any]]) -> RoutingSnapshot:
        provs: dict[str, SnapshotProvider] = {}
        legs: dict[str, SnapshotLeg] = {}
        creds_by_id: dict[str, SnapshotCredential] = {}
        leg_ids: list[str] = []

        for idx, leg in enumerate(candidate_legs):
            raw_issuer = str(leg["issuer_id"])
            leg_id, sep, cred_id = raw_issuer.partition(":")
            if not sep or not cred_id:
                leg_id, cred_id = raw_issuer, "default"
            prov_id = f"prov-{idx}"
            base_hdrs = dict(leg.get("base_headers", {}))
            secret = "sk-conformance"
            cred_type = "api_key"
            non_auth_hdrs: dict[str, str] = {}
            for k, v in base_hdrs.items():
                if k.lower() == "authorization":
                    val = str(v).strip()
                    secret = val[7:].strip() if val.lower().startswith("bearer ") else val
                    cred_type = "oauth"
                else:
                    non_auth_hdrs[k] = str(v)

            layers = list(leg.get("layers", ()))
            if len(layers) == 0:
                prov_caps, leg_caps = {}, {}
            elif len(layers) == 1:
                prov_caps, leg_caps = dict(layers[0]), {}
            else:
                prov_caps = {}
                for lyr in layers[:-1]:
                    prov_caps.update(lyr)
                leg_caps = dict(layers[-1])

            provs[prov_id] = SnapshotProvider(
                id=prov_id,
                name=prov_id,
                prefix=f"P{idx}",
                base_url=f"http://127.0.0.1:{9000 + idx}",
                protocol=str(leg["dst_proto"]),
                auth_mode="oauth" if cred_type == "oauth" else "api_key",
                billing_mode="topup",
                status="active",
                balance_api_path="",
                poll_interval_sec=300,
                last_balance_vnd=None,
                quota_unit="tokens",
                quota_limit=0.0,
                reset_day=1,
                quota_exhausted_until=0.0,
                protocol_capabilities=prov_caps,
                extra={"headers": non_auth_hdrs} if non_auth_hdrs else {},
            )
            cred_obj = SnapshotCredential(
                cred_id=cred_id,
                leg_id=leg_id,
                cred_type=cred_type,
                label="conformance",
                secret_ciphertext=encrypt_secret(secret, key=self._aead_key),
                masked_value=mask_secret(secret),
                key_fingerprint=fingerprint_secret(secret),
                key_generation=1,
                oauth_email="",
                oauth_refresh_ciphertext="",
                oauth_expires_at=0.0,
                status="active",
                cooldown_until=0.0,
                sort_order=0,
            )
            creds_by_id[cred_id] = cred_obj
            legs[leg_id] = SnapshotLeg(
                id=leg_id,
                provider_id=prov_id,
                name=leg_id,
                model_id=str(leg["target_model"]),
                enabled=True,
                entity_revision=1,
                key_generation=1,
                capabilities={
                    "TEXT": {"supported": True, "mode": "allow"},
                    "TOOL": {"supported": True, "mode": "allow"},
                    "VISION": {"supported": True, "mode": "allow"},
                },
                catalog_capabilities={},
                protocol_capabilities=leg_caps,
                max_context=1_000_000,
                allow_context_up_to=1_000_000,
                max_output=100_000,
                allow_output_up_to=100_000,
                time_windows=(),
                error_script_preset="standard",
                error_script=PRESET_SCRIPTS["standard"],
                pricing={},
                credentials=(cred_obj,),
            )
            leg_ids.append(leg_id)

        tpl = SnapshotTemplate(id="tpl-conf", name="Conformance", sort_order=0, leg_ids=tuple(leg_ids))
        cli = SnapshotClient(
            id="cli-conf",
            name="ConformanceClient",
            token_hash="h",
            token_ciphertext="c",
            token_masked="m",
            enabled=True,
            is_internal=False,
            assignments={"TEXT_TOOL": "tpl-conf", "VISION": "tpl-conf"},
        )
        return RoutingSnapshot(
            version=1,
            catalog_rev=1,
            built_at=1000.0,
            providers_by_id=provs,
            legs_by_id=legs,
            credentials_by_id=creds_by_id,
            templates=(tpl,),
            templates_by_id={"tpl-conf": tpl},
            template_legs={"tpl-conf": tuple(leg_ids)},
            clients_by_id={"cli-conf": cli},
            token_hash_map={"h": "cli-conf"},
            assignments={("cli-conf", "TEXT_TOOL"): "tpl-conf", ("cli-conf", "VISION"): "tpl-conf"},
        )

    def execute(
        self,
        *,
        client_proto: ProtocolName,
        payload: Dict[str, Any],
        session_id: str,
        stream: bool = False,
        candidate_legs: Sequence[Dict[str, Any]],
    ) -> Tuple[int, Dict[str, str], Union[Dict[str, Any], List[bytes]]]:
        self._hop_counter += 1
        hop_id = self._hop_counter
        snapshot = self._build_snapshot(candidate_legs)
        cli = snapshot.clients_by_id["cli-conf"]

        def mock_dispatch(request: httpx.Request) -> httpx.Response:
            leg_idx = int(request.url.port or 9000) - 9000
            hdrs = {k.decode("latin-1"): v.decode("latin-1") for k, v in request.headers.raw}
            body = json.loads(request.content.decode("utf-8"))
            is_stream = bool(body.get("stream") is True or ":streamGenerateContent" in request.url.path)
            action_suffix = ""
            if ":" in request.url.path:
                action_suffix = ":" + request.url.path.rsplit(":", 1)[1]
                if request.url.query:
                    action_suffix += f"?{request.url.query.decode('latin-1')}"
            status, resp_hdrs, raw_body = candidate_legs[leg_idx]["handler"](action_suffix, hdrs, body, is_stream)
            if isinstance(raw_body, list):
                return httpx.Response(
                    status,
                    headers={"content-type": "text/event-stream", **resp_hdrs},
                    stream=_ChunkedByteStream(raw_body),
                )
            return httpx.Response(status, headers=resp_hdrs, json=raw_body)

        if client_proto == "openai":
            endpoint_path = "/v1/chat/completions"
        elif client_proto == "anthropic":
            endpoint_path = "/v1/messages"
        elif client_proto == "openai_responses":
            endpoint_path = "/v1/responses"
        elif client_proto == "gemini_v1beta":
            model = str(payload.get("model") or "gemini-2.5-flash")
            action = "streamGenerateContent" if stream else "generateContent"
            endpoint_path = f"/v1beta/models/{model}:{action}"
        else:
            raise ValueError(f"Unsupported client_proto: {client_proto}")

        inbound_payload = (
            {**payload, "stream": True}
            if (stream and client_proto != "gemini_v1beta" and payload.get("stream") is not True)
            else payload
        )

        async def _run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(mock_dispatch), follow_redirects=False) as client:
                return await bridge_proxy_request(
                    endpoint_path=endpoint_path,
                    headers={"X-Session-Id": session_id},
                    payload=inbound_payload,
                    client=cli,
                    snapshot=snapshot,
                    request_id=f"req-conf-{hop_id}",
                    db_path=None,
                    http_client=client,
                    sidecar=self.sidecar,
                    buffer_stream=True,
                    options=ExecutionOptions(aead_key=self._aead_key, passthrough_mock_headers=False),
                )

        res = asyncio.run(_run())
        for a in res.attempts:
            if a.attempt_kind == "upstream_call":
                self.recorded_attempts.append(
                    UpstreamAttemptRecord(
                        hop=hop_id,
                        src_proto=client_proto,
                        dst_proto=a.dst_proto,  # type: ignore[arg-type]
                        model=a.model_id,
                        issuer_id=a.issuer_id,
                        headers=a.headers,
                        action_suffix=a.action_suffix,
                        payload=a.payload_wire,
                        stream=a.stream,
                        status_code=a.status_code,
                        recovered=a.recovered,
                    )
                )
        if res.ok and res.usage is not None:
            self.recorded_usage.append(res.usage)
        if stream:
            return res.status_code, res.headers, list(res.chunks)
        return res.status_code, res.headers, (res.body or {})


def test_l3_router_conformance_harness_all_7_mandatory_scenarios(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    transport = NhRouterL3Transport()
    assert isinstance(transport, RouterTransport)
    harness = RouterConformanceHarness(transport)
    harness.run_all()
    assert len(transport.recorded_usage) >= 6


def test_l3_rc11_single_retry_recovery_anthropic_adaptive_between_tools_and_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    transport = NhRouterL3Transport()
    payload = {
        "model": "m-anth",
        "max_tokens": 1024,
        "system": "Follow policy.",
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "high"},
        "messages": [
            {"role": "user", "content": "Go."},
            {
                "role": "assistant",
                "content": [
                    {"type": "thinking", "thinking": "bad", "signature": "sig_bad_prefix"},
                    {"type": "text", "text": "Previous"},
                ],
            },
            {"role": "user", "content": "Continue."},
        ],
    }

    attempts_adapt = 0

    def h_adaptive(_s: str, hdrs: Dict[str, str], body: Dict[str, Any], _st: bool) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        nonlocal attempts_adapt
        attempts_adapt += 1
        if attempts_adapt == 1:
            return 400, {}, {"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}}
        assert body["thinking"]["block_binding"] == {"prefix_mismatch_behavior": "drop_block"}
        assert "thinking-binding-controls-2026-08-01" in hdrs.get("anthropic-beta", "")
        return 200, {}, {"id": "msg_ok1", "type": "message", "role": "assistant", "model": body["model"], "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 3}}

    st1, _, b1 = transport.execute(
        client_proto="anthropic",
        payload=payload,
        session_id="sess_l3_rc11_adapt",
        stream=False,
        candidate_legs=[
            {
                "dst_proto": "anthropic",
                "target_model": "m-anth",
                "issuer_id": "leg:anth_adapt",
                "layers": [{"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive", "anthropic_api_version": "2026-10-21"}],
                "handler": h_adaptive,
            }
        ],
    )
    assert st1 == 200 and isinstance(b1, dict) and attempts_adapt == 2
    assert transport.recorded_attempts[-1].recovered is True

    attempts_bt = 0

    def h_between(_s: str, _hdrs: Dict[str, str], body: Dict[str, Any], _st: bool) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        nonlocal attempts_bt
        attempts_bt += 1
        if attempts_bt == 1:
            return 400, {}, {"type": "error", "error": {"type": "invalid_request_error", "message": "thinking or redacted_thinking blocks cannot be modified"}}
        for msg in body["messages"]:
            if msg["role"] == "assistant" and isinstance(msg.get("content"), list):
                assert all(b.get("type") not in {"thinking", "redacted_thinking"} for b in msg["content"])
        return 200, {}, {"id": "msg_ok2", "type": "message", "role": "assistant", "model": body["model"], "content": [{"type": "text", "text": "stripped"}], "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 3}}

    st2, _, b2 = transport.execute(
        client_proto="anthropic",
        payload=payload,
        session_id="sess_l3_rc11_bt",
        stream=False,
        candidate_legs=[
            {
                "dst_proto": "anthropic",
                "target_model": "m-anth-bt",
                "issuer_id": "leg:anth_bt",
                "layers": [{"origin_protocol": "anthropic", "thinking_api_style": "anthropic_between_tools", "anthropic_api_version": "2026-10-21"}],
                "handler": h_between,
            }
        ],
    )
    assert st2 == 200 and isinstance(b2, dict) and attempts_bt == 2
    assert transport.recorded_attempts[-1].recovered is True

    # Gemini missing thoughtSignature RC11 single-retry recovery
    attempts_gem = 0
    gem_payload = {
        "contents": [
            {"role": "user", "parts": [{"text": "Check"}]},
            {"role": "model", "parts": [{"functionCall": {"name": "ping", "args": {}}}]},
            {"role": "user", "parts": [{"functionResponse": {"name": "ping", "response": {"ok": True}}}]},
        ]
    }

    def h_gemini(_s: str, _h: Dict[str, str], body: Dict[str, Any], _st: bool) -> Tuple[int, Dict[str, str], Dict[str, Any]]:
        nonlocal attempts_gem
        attempts_gem += 1
        if attempts_gem == 1:
            return 400, {}, {"error": {"code": 400, "message": "Function call is missing a thought_signature in functionCall parts.", "status": "INVALID_ARGUMENT"}}
        return 200, {}, {
            "candidates": [{"index": 0, "finishReason": "STOP", "content": {"role": "model", "parts": [{"text": "gemini recovered"}]}}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 4, "totalTokenCount": 16},
        }

    st3, _, b3 = transport.execute(
        client_proto="gemini_v1beta",
        payload=gem_payload,
        session_id="sess_l3_rc11_gem",
        stream=False,
        candidate_legs=[
            {
                "dst_proto": "gemini_v1beta",
                "target_model": "gemini-2.5-flash",
                "issuer_id": "leg:gem_rc11",
                "layers": [{"origin_protocol": "gemini_v1beta"}],
                "handler": h_gemini,
            }
        ],
    )
    assert st3 == 200 and isinstance(b3, dict) and attempts_gem == 2
    assert transport.recorded_attempts[-1].recovered is True
