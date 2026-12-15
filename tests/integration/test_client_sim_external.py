"""Integration test running D:\\Code\\protocol-bridge client_sim (22/22) through nh-router L2+L3 atoms."""
from __future__ import annotations

import asyncio
import base64
import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from urllib.parse import urlsplit

import httpx
import pytest

PB_ROOT = Path(os.environ.get("NH_PROTOCOL_BRIDGE_DIR") or (Path(__file__).resolve().parents[2].parent / "protocol-bridge"))
PB_SRC = PB_ROOT / "src"
for _p in (str(PB_SRC), str(PB_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from client_sim import ClientSimulatorEngine  # noqa: E402
from client_sim.harness import HopTrace, SimContext, StrictMockUpstream  # noqa: E402
from client_sim.mock_upstream import extract_tool_names as _extract_tool_names, has_leaked_internal_fields  # noqa: E402
from protocol_bridge import (  # noqa: E402
    CanonicalUsage,
    InMemoryLRUSidecar,
    RequestTranslation,
    resolve_capabilities,
)
from protocol_bridge.types import ProtocolName, SidecarStore  # noqa: E402

from app.atoms.L0_foundation.crypto_aead import encrypt_secret, fingerprint_secret, mask_secret  # noqa: E402
from app.atoms.L1_persistence.schema_ddl import init_database  # noqa: E402
from app.atoms.L1_persistence.snapshot_ram_cache import (  # noqa: E402
    RoutingSnapshot,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
)
from app.atoms.L1_persistence.sqlite_tx import read_transaction  # noqa: E402
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request  # noqa: E402
from app.atoms.L3_protocol_bridge.upstream_http_executor import ExecutionOptions  # noqa: E402

_DETERMINISTIC_KEY = base64.urlsafe_b64encode(b"nh-router-client-sim-key-32bytes").decode("ascii")
_SIM_FAILOVER_SCRIPT: dict[str, list[dict[str, Any]]] = {
    cls_name: [{"action": "next_leg"}]
    for cls_name in ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")
}


class _ChunkedByteStream(httpx.AsyncByteStream):
    def __init__(self, chunks: Sequence[bytes]) -> None:
        self._chunks = list(chunks)

    async def __aiter__(self):
        for chunk in self._chunks:
            yield chunk


def _usage_to_dict(u: CanonicalUsage) -> Dict[str, Any]:
    return {
        "input_tokens": u.input_tokens,
        "cached_tokens": u.cached_tokens,
        "cache_write_tokens": u.cache_write_tokens,
        "tool_use_prompt_tokens": u.tool_use_prompt_tokens,
        "output_tokens": u.output_tokens,
        "reasoning_tokens": u.reasoning_tokens,
        "total_tokens": u.total_tokens,
    }


def _extract_wire_path(url: str) -> str:
    parsed = urlsplit(url)
    return f"{parsed.path}?{parsed.query}" if parsed.query else parsed.path


def _merge_warning_dicts(
    attempt_warnings: Sequence[Mapping[str, Any]],
    extra_warnings: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = [dict(w) for w in attempt_warnings]
    seen = {
        (
            str(w.get("code") or ""),
            str(w.get("field") or ""),
            str(w.get("message") or ""),
            json.dumps(w.get("wire_shape"), sort_keys=True, default=str),
        )
        for w in merged
    }
    for w in extra_warnings:
        sig = (
            str(w.get("code") or ""),
            str(w.get("field") or ""),
            str(w.get("message") or ""),
            json.dumps(w.get("wire_shape"), sort_keys=True, default=str),
        )
        if sig not in seen:
            seen.add(sig)
            merged.append(dict(w))
    return merged


class NhRouterClientSimAdapter:
    """In-process adapter dispatching client_sim scenarios through real nh-router L2+L3 atoms."""

    def __init__(
        self,
        *,
        db_path: Path | None = None,
        buffer_stream: bool = True,
        aead_key: str | bytes = _DETERMINISTIC_KEY,
    ) -> None:
        os.environ.setdefault("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
        os.environ.setdefault("NH_ROUTER_SECRET_KEY", _DETERMINISTIC_KEY)
        self.db_path = db_path
        self.buffer_stream = buffer_stream
        self._aead_key = aead_key
        self._upstream = StrictMockUpstream()
        self.last_raw_bridged_status: int = 200

    def _build_snapshot(self, candidate_legs: Sequence[Mapping[str, Any]]) -> RoutingSnapshot:
        provs: dict[str, SnapshotProvider] = {}
        legs: dict[str, SnapshotLeg] = {}
        creds_by_id: dict[str, SnapshotCredential] = {}
        leg_ids: list[str] = []

        for idx, leg in enumerate(candidate_legs):
            raw_issuer = str(leg["issuer_id"])
            base_lid, sep, cred_id = raw_issuer.partition(":")
            if not sep or not cred_id:
                base_lid, cred_id = raw_issuer, "default"
            leg_id = base_lid if base_lid not in legs else f"{base_lid}__{idx}"
            prov_id = f"prov-{idx}"
            dst_proto = str(leg["dst_proto"])
            target_model = str(leg.get("target_model", f"sim-{dst_proto}"))
            base_hdrs = dict(leg.get("base_headers", {}))
            secret = "sk-sim-upstream"
            cred_type = "api_key"
            non_auth_hdrs: dict[str, str] = {}
            for k, v in base_hdrs.items():
                lk = k.lower()
                if lk == "authorization":
                    val = str(v).strip()
                    secret = val[7:].strip() if val.lower().startswith("bearer ") else val
                    cred_type = "oauth"
                elif lk in ("x-api-key", "x-goog-api-key"):
                    secret = str(v).strip()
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
                prefix=f"S{idx}",
                base_url=f"http://127.0.0.1:{9500 + idx}",
                protocol=dst_proto,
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
                label="sim",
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
            creds_by_id[f"{leg_id}:{cred_id}"] = cred_obj
            legs[leg_id] = SnapshotLeg(
                id=leg_id,
                provider_id=prov_id,
                name=leg_id,
                model_id=target_model,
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
                error_script_preset="custom",
                error_script=_SIM_FAILOVER_SCRIPT,
                pricing={},
                credentials=(cred_obj,),
            )
            leg_ids.append(leg_id)

        tpl = SnapshotTemplate(id="tpl-sim", name="SimTemplate", sort_order=0, leg_ids=tuple(leg_ids))
        cli = SnapshotClient(
            id="cli-sim",
            name="SimClient",
            token_hash="h",
            token_ciphertext="c",
            token_masked="m",
            enabled=True,
            is_internal=False,
            assignments={"TEXT_TOOL": "tpl-sim", "VISION": "tpl-sim"},
        )
        return RoutingSnapshot(
            version=1,
            catalog_rev=1,
            built_at=1000.0,
            providers_by_id=provs,
            legs_by_id=legs,
            credentials_by_id=creds_by_id,
            templates=(tpl,),
            templates_by_id={"tpl-sim": tpl},
            template_legs={"tpl-sim": tuple(leg_ids)},
            clients_by_id={"cli-sim": cli},
            token_hash_map={"h": "cli-sim"},
            assignments={("cli-sim", "TEXT_TOOL"): "tpl-sim", ("cli-sim", "VISION"): "tpl-sim"},
        )

    def dispatch(
        self,
        ctx: SimContext,
        *,
        src_proto: str,
        payload: Dict[str, Any],
        session_id: str,
        candidate_legs: Sequence[Mapping[str, Any]],
        client_stream: bool = False,
        client_caps: Any = None,
        sidecar_override: Optional[SidecarStore] = None,
    ) -> Tuple[int, Any, Optional[CanonicalUsage], Optional[RequestTranslation], None]:
        _ = client_caps
        eff_sidecar: SidecarStore = sidecar_override if sidecar_override is not None else ctx.sidecar
        hop_num = ctx.next_hop_number()
        snapshot_payload = copy.deepcopy(payload)
        orig_tools = _extract_tool_names(payload)
        snap = self._build_snapshot(candidate_legs)
        cli = snap.clients_by_id["cli-sim"]
        leg_attempt_counts: dict[int, int] = {}

        def _mock_dispatch(request: httpx.Request) -> httpx.Response:
            leg_idx = int(request.url.port or 9500) - 9500
            attempt = leg_attempt_counts.get(leg_idx, 0)
            leg_attempt_counts[leg_idx] = attempt + 1
            leg = candidate_legs[leg_idx]
            dst_proto = str(leg["dst_proto"])
            target_model = str(leg.get("target_model", f"sim-{dst_proto}"))
            layers = leg.get("layers", ())
            dst_caps = resolve_capabilities(*layers, model_id=target_model, dst_proto=dst_proto)
            hdrs = {k.decode("latin-1"): v.decode("latin-1") for k, v in request.headers.raw}
            body = json.loads(request.content.decode("utf-8"))
            is_stream = bool(body.get("stream") is True or ":streamGenerateContent" in request.url.path)
            custom_handler = leg.get("handler")
            if callable(custom_handler):
                mres = custom_handler(_extract_wire_path(str(request.url)), hdrs, body, is_stream, attempt)
            else:
                mres = self._upstream.handle(
                    dst_proto=dst_proto,
                    url=str(request.url),
                    headers=hdrs,
                    payload=body,
                    caps=dst_caps,
                    is_stream=is_stream,
                    attempt=attempt,
                )
            if mres.sse_chunks and mres.status < 400:
                resp_hdrs = {"content-type": "text/event-stream", **mres.headers}
                return httpx.Response(mres.status, headers=resp_hdrs, stream=_ChunkedByteStream(mres.sse_chunks))
            if isinstance(mres.body, (bytes, bytearray)):
                return httpx.Response(mres.status, headers=mres.headers, content=bytes(mres.body))
            if isinstance(mres.body, str):
                return httpx.Response(mres.status, headers=mres.headers, content=mres.body.encode("utf-8"))
            return httpx.Response(mres.status, headers=mres.headers, json=mres.body)

        if src_proto == "openai":
            endpoint_path = "/v1/chat/completions"
        elif src_proto == "anthropic":
            endpoint_path = "/v1/messages"
        elif src_proto == "openai_responses":
            endpoint_path = "/v1/responses"
        elif src_proto == "gemini_v1beta":
            g_model = str(payload.get("model") or "gemini-2.5-flash")
            action = "streamGenerateContent" if client_stream else "generateContent"
            endpoint_path = f"/v1beta/models/{g_model}:{action}"
        else:
            raise ValueError(f"Unsupported src_proto: {src_proto!r}")

        inbound_payload: Mapping[str, Any] = (
            {**payload, "stream": True}
            if (client_stream and src_proto != "gemini_v1beta" and payload.get("stream") is not True)
            else payload
        )

        async def _run() -> tuple[Any, list[bytes]]:
            opts = ExecutionOptions(
                db_path=self.db_path,
                aead_key=self._aead_key,
                passthrough_mock_headers=False,
                ssrf_resolve_dns=False,
                stream_slot_limit=max(64, ctx.threads * 4),
                refresh_snapshot=False,
            )
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(_mock_dispatch),
                follow_redirects=False,
                trust_env=False,
            ) as client:
                bridged = await bridge_proxy_request(
                    endpoint_path=endpoint_path,
                    headers={"X-Session-Id": session_id},
                    payload=inbound_payload,
                    client=cli,
                    snapshot=snap,
                    request_id=f"req-sim-{ctx.run_id}-{hop_num}",
                    db_path=self.db_path,
                    http_client=client,
                    sidecar=eff_sidecar,
                    buffer_stream=self.buffer_stream,
                    options=opts,
                )
                streamed_bytes: list[bytes] = []
                if bridged.ok and bridged.is_stream and not self.buffer_stream and bridged.stream_iter is not None:
                    async for ch in bridged.stream_iter:
                        streamed_bytes.append(ch)
                return bridged, streamed_bytes

        res, live_bytes = asyncio.run(_run())
        self.last_raw_bridged_status = int(res.status_code)
        eff_usage = res.usage
        if eff_usage is None and res.ok and res.is_stream and not self.buffer_stream and self.db_path is not None:
            req_id = f"req-sim-{ctx.run_id}-{hop_num}"
            with read_transaction(self.db_path) as conn:
                row = conn.execute(
                    "SELECT input_tokens, cached_tokens, cache_write_tokens, reasoning_tokens, output_tokens, total_tokens "
                    "FROM request_logs WHERE request_id = ?",
                    (req_id,),
                ).fetchone()
            if row is not None and int(row["total_tokens"]) > 0:
                eff_usage = CanonicalUsage(
                    input_tokens=int(row["input_tokens"]),
                    cached_tokens=int(row["cached_tokens"]),
                    cache_write_tokens=int(row["cache_write_tokens"]),
                    output_tokens=int(row["output_tokens"]),
                    reasoning_tokens=int(row["reasoning_tokens"]),
                    total_tokens=int(row["total_tokens"]),
                )

        sc_entries = len(eff_sidecar) if isinstance(eff_sidecar, InMemoryLRUSidecar) else 0
        sc_bytes = eff_sidecar.total_bytes if isinstance(eff_sidecar, InMemoryLRUSidecar) else 0
        extra_sc_warns: list[dict[str, Any]] = []
        if isinstance(eff_sidecar, InMemoryLRUSidecar):
            extra_sc_warns.extend(w.to_dict() for w in eff_sidecar.drain_warnings())
        res_warn_dicts = [*res.serialized_warnings(), *extra_sc_warns]
        if sc_bytes > 0:
            ctx.track_sidecar_bytes(sc_bytes)

        mutated = payload != snapshot_payload
        reordered = _extract_tool_names(payload) != orig_tools
        up_attempts = [a for a in res.attempts if a.attempt_kind == "upstream_call"]

        if not up_attempts:
            first_leg = candidate_legs[0] if candidate_legs else {}
            dst_p = str(first_leg.get("dst_proto") or "")
            tgt_m = str(first_leg.get("target_model") or f"sim-{dst_p}")
            iss = str(first_leg.get("issuer_id") or "")
            err_body = res.body if isinstance(res.body, Mapping) else {}
            err_sub = err_body.get("error") if isinstance(err_body.get("error"), Mapping) else {}
            ctx.add_event(
                HopTrace(
                    run_id=ctx.run_id,
                    scenario_id=ctx.current_scenario_id,
                    tier=ctx.current_tier,
                    hop_index=hop_num,
                    attempt_index=1,
                    mode="stream" if client_stream else "non_stream",
                    src_proto=src_proto,
                    dst_proto=dst_p,
                    model=tgt_m,
                    session_id=session_id,
                    issuer_id=iss,
                    http_status=res.status_code,
                    tap_mode=False,
                    upstream_stream_required=False,
                    is_complete=None,
                    terminal_error={
                        "code": str(err_sub.get("code") or res.outcome_category),
                        "message": str(err_sub.get("message") or ""),
                    },
                    recovery_triggered=False,
                    recovery_action="",
                    payload_mutated=mutated,
                    tools_reordered=reordered,
                    leaked_internal_fields=False,
                    warnings=res_warn_dicts,
                    usage=None,
                    latency_ms={"translate_req_ms": 0.0, "upstream_ms": 0.0, "translate_resp_ms": 0.0, "total_ms": 0.0},
                    sidecar_entries=sc_entries,
                    sidecar_bytes=sc_bytes,
                )
            )
            return res.status_code, res.body, None, None, None

        rc11_seen = False
        for a_idx, a in enumerate(up_attempts):
            is_last = a_idx == (len(up_attempts) - 1)
            if a.script_action == "rc11_retry":
                rc11_seen = True
                rec_trig, rec_act = True, "recovery_planned"
            elif a.recovered or rc11_seen:
                rec_trig, rec_act = True, "single_retry_400_recovery"
            else:
                rec_trig, rec_act = False, ""

            if a.stream and not client_stream:
                mode = "bridge_stream_to_json"
                up_req = True
            elif a.stream:
                mode = "stream"
                up_req = False
            else:
                mode = "non_stream"
                up_req = False

            is_complete: Optional[bool] = None
            if a.stream and a.status_code != 400:
                is_complete = bool(res.ok and is_last and a.status_code == 200)

            term_err: Optional[Dict[str, Any]] = None
            if a.status_code >= 400 or (a.stream and a.status_code != 200):
                if a.error_code:
                    term_err = {"code": a.error_code, "message": a.error_message}
                    if a.error_wire_shape is not None:
                        term_err["wire_shape"] = a.error_wire_shape
                elif isinstance(a.error_wire_shape, Mapping):
                    term_err = dict(a.error_wire_shape)
                elif a.error_wire_shape is not None:
                    term_err = {"wire_shape": a.error_wire_shape, "message": a.error_message}
                elif a.error_message:
                    term_err = {"message": a.error_message}

            att_warns = list(a.warnings)
            if is_last:
                att_warns = _merge_warning_dicts(att_warns, res_warn_dicts)

            has_alias = False
            if (
                a.status_code == 200
                and a.stream
                and isinstance(a.payload_wire, Mapping)
                and orig_tools
            ):
                wire_names = _extract_tool_names(dict(a.payload_wire))
                has_alias = bool(wire_names and wire_names != orig_tools)
            tap_mode = bool(a.stream and a.status_code == 200 and src_proto == a.dst_proto and not has_alias)

            if res.ok and is_last and a.status_code == 200:
                if a.stream:
                    ctx.record_pair("stream", a.dst_proto, src_proto)
                ctx.record_pair("request", src_proto, a.dst_proto)

            usage_d = _usage_to_dict(eff_usage) if (res.ok and is_last and eff_usage is not None) else None
            ctx.add_event(
                HopTrace(
                    run_id=ctx.run_id,
                    scenario_id=ctx.current_scenario_id,
                    tier=ctx.current_tier,
                    hop_index=hop_num,
                    attempt_index=a_idx + 1,
                    mode=mode,
                    src_proto=src_proto,
                    dst_proto=a.dst_proto,
                    model=a.model_id,
                    session_id=session_id,
                    issuer_id=a.issuer_id,
                    http_status=a.status_code,
                    tap_mode=tap_mode,
                    upstream_stream_required=up_req,
                    is_complete=is_complete,
                    terminal_error=term_err,
                    recovery_triggered=rec_trig,
                    recovery_action=rec_act,
                    payload_mutated=mutated,
                    tools_reordered=reordered,
                    leaked_internal_fields=has_leaked_internal_fields(a.payload_wire),
                    warnings=att_warns,
                    usage=usage_d,
                    latency_ms={
                        "translate_req_ms": 0.0,
                        "upstream_ms": round(a.latency_ms, 4),
                        "translate_resp_ms": 0.0,
                        "total_ms": round(a.latency_ms, 4),
                    },
                    sidecar_entries=sc_entries,
                    sidecar_bytes=sc_bytes,
                )
            )

        last_att = up_attempts[-1]
        reconstructed_tx = RequestTranslation(
            payload=copy.deepcopy(last_att.payload_wire),
            dst_proto=last_att.dst_proto,  # type: ignore[arg-type]
            issuer_id=last_att.issuer_id,
            action_suffix=last_att.action_suffix,
            warnings=list(res.warnings),
            upstream_stream_required=bool(last_att.stream and not client_stream),
        )
        if not res.ok:
            # Align exhausted-leg HTTP status with SimulatedBridgeRouter (502 when upstream was contacted)
            eff_status = 502 if up_attempts else int(res.status_code)
            return eff_status, res.body, None, reconstructed_tx, None

        if client_stream:
            raw_chunks = res.chunks if self.buffer_stream else tuple(live_bytes)
            out_obj: Any = [c.decode("utf-8", errors="replace") for c in raw_chunks]
        else:
            out_obj = res.body
        return 200, out_obj, eff_usage, reconstructed_tx, None


def create_nh_router_sim_adapter() -> NhRouterClientSimAdapter:
    """Factory entrypoint for `python -m client_sim --router-adapter`."""
    return NhRouterClientSimAdapter()


def test_client_sim_all_22_scenarios_through_nh_router(tmp_path: Path) -> None:
    adapter = NhRouterClientSimAdapter()
    engine = ClientSimulatorEngine(seed=20261122, threads=8, router=adapter)
    report = engine.run_all(output_dir=tmp_path / "sim_ram")

    assert report.verdict == "PASS", f"client_sim through nh-router failed: {report.anomalies}"
    assert report.total_scenarios == 23
    assert report.passed_scenarios == 23
    assert report.failed_scenarios == 0
    assert report.failed_assertions == 0
    assert report.total_assertions == 252
    assert report.request_pairs_covered == 16
    assert report.stream_pairs_covered == 16
    assert len(report.vendor_rules_covered) == 20
    assert len(report.rc_rules_covered) == 12
    assert report.anomalies == []
    assert report.warnings_with_wire_shape > 0
    assert report.sdk_logs_captured > 0
    assert (tmp_path / "sim_ram" / "report.json").is_file()
    assert (tmp_path / "sim_ram" / "events.jsonl").is_file()
    assert (tmp_path / "sim_ram" / "EVALUATION-REPORT.md").is_file()


def test_client_sim_nh_router_sqlite_logs_and_live_sse(tmp_path: Path) -> None:
    os.environ.setdefault("NH_ROUTER_SECRET_KEY", _DETERMINISTIC_KEY)
    db_path = tmp_path / "client_sim_nh.db"
    init_database(db_path)

    adapter = NhRouterClientSimAdapter(db_path=db_path, buffer_stream=True)
    report = ClientSimulatorEngine(seed=20261122, threads=4, router=adapter).run_all(
        scenario_ids=["L1-01", "L1-02", "L3-01", "L4-01", "L5-04", "L6-03"],
        output_dir=tmp_path / "sim_sqlite",
    )
    assert report.verdict == "PASS", report.anomalies
    assert report.passed_scenarios == 6

    with read_transaction(db_path) as conn:
        logs = conn.execute("SELECT * FROM request_logs").fetchall()
        attempts = conn.execute("SELECT * FROM request_attempts").fetchall()
    assert len(logs) >= 60
    assert len(attempts) >= len(logs)
    omni_logs = [dict(r) for r in logs if r["session_id"] == "l6_03_omni_marathon"]
    assert len(omni_logs) == 20
    expected_protos = {"openai", "anthropic", "openai_responses", "gemini_v1beta"}
    assert {str(r["protocol"]) for r in omni_logs} == expected_protos
    assert all(int(r["status_code"]) == 200 and str(r["outcome_category"]) == "success" for r in omni_logs)
    dumped_db = json.dumps([dict(r) for r in logs] + [dict(a) for a in attempts], ensure_ascii=False)
    for secret_canary in (
        "sk-live-L504SECRETKEY998877",
        "PRIVATE_REASONING_L504_OMEGA",
        "SIG_RAW_BLOB_L504_999999",
    ):
        assert secret_canary not in dumped_db
    # Diagnostics artifacts (events.jsonl & report.json) must remain 0/5 leaked across all canaries
    diag_dump = (tmp_path / "sim_sqlite" / "events.jsonl").read_text(encoding="utf-8") + (
        tmp_path / "sim_sqlite" / "report.json"
    ).read_text(encoding="utf-8")
    for canary in (
        "USER_SECRET_PROMPT_L504_ALPHA",
        "sk-live-L504SECRETKEY998877",
        "PRIVATE_REASONING_L504_OMEGA",
        "SIG_RAW_BLOB_L504_999999",
        "SQL_TOKEN_LEAK_L504_BEARER_XYZ",
    ):
        assert canary not in diag_dump

    # Also verify live SSE streaming mode (buffer_stream=False -> iter_live_sse_stream) across 4x4 L1-02 & L6-03
    live_db = tmp_path / "client_sim_live_sse.db"
    init_database(live_db)
    live_adapter = NhRouterClientSimAdapter(db_path=live_db, buffer_stream=False)
    live_rep = ClientSimulatorEngine(seed=20261122, threads=2, router=live_adapter).run_all(
        scenario_ids=["L1-02", "L6-03"],
        output_dir=tmp_path / "sim_live_sse",
    )
    assert live_rep.verdict == "PASS", live_rep.anomalies
    assert live_rep.passed_scenarios == 2
    assert live_rep.stream_pairs_covered == 16
    assert live_rep.request_pairs_covered == 16


def test_client_sim_cli_router_adapter_subprocess(tmp_path: Path) -> None:
    import subprocess

    nh_root = Path(__file__).resolve().parent.parent.parent
    sub_env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([str(PB_ROOT), str(PB_SRC), str(nh_root)]),
        "NH_ALLOW_LOOPBACK_UPSTREAM": "1",
        "NH_ROUTER_SECRET_KEY": _DETERMINISTIC_KEY,
    }
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "client_sim",
            "--router-adapter",
            "tests.integration.test_client_sim_external:create_nh_router_sim_adapter",
            "--scenario",
            "L3-01",
            "--output-dir",
            str(tmp_path / "cli_sim"),
            "--json",
        ],
        cwd=str(PB_ROOT),
        env=sub_env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, f"CLI --router-adapter failed: {proc.stderr}\n{proc.stdout}"
    data = json.loads(proc.stdout)
    assert data["verdict"] == "PASS"
    assert data["summary"]["passed_scenarios"] == 1
