"""[ATOM] L3_protocol_bridge/upstream_http_probe — Async HTTP probe helpers and SSRF-pinned upstream attempt sender
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: URL, headers, payload, ExecutionOptions -> Outputs: probe dict or httpx.Response tuple
"""
from __future__ import annotations
import json
import time
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from functools import partial
from typing import Any
import anyio
import httpx
from protocol_bridge import DiagnosticWarning, ProtocolBridgeError, RequestTranslation, SidecarStore
from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import bind_log_context, get_log_context
from app.atoms.L0_foundation.ssrf_net_guard import SAFE_HTTP_FOLLOW_REDIRECTS, SsrfBlockedError
from app.atoms.L3_protocol_bridge.bridge_client_pool import get_async_http_client
from app.atoms.L3_protocol_bridge.history_turn_diagnostics import HistoryMeasurement, record_history_turns
from app.atoms.L2_domain.error_script_classifier import allow_rc11
from app.atoms.L3_protocol_bridge.stream_recovery_budget import charge_dispatch
from app.atoms.L3_protocol_bridge.replay_route import check_probe
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import MAX_PROBE_BYTES, validate_probe_timeout
from app.atoms.L3_protocol_bridge.outbound_translator import (
    OutboundCredentialError,
    build_pinned_request_args,
    build_probe_request,
    extract_balance_vnd,
    extract_probe_models,
    prepare_pinned_target,
    rebuild_translation_wire,
    resolve_balance_probe_target,
)
from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions, _safe_hdrs, acquire_stream_slot

async def read_bounded_bytes(resp: httpx.Response, max_bytes: int = 262144, on_chunk: Any = None) -> bytes:
    buf = bytearray()
    async for chunk in resp.aiter_bytes():
        if on_chunk is not None:
            on_chunk(len(chunk))
        if not chunk:
            continue
        if (rem := max_bytes - len(buf)) <= 0:
            break
        buf.extend(chunk[:rem])
        if len(buf) >= max_bytes:
            break
    return bytes(buf)
def split_sse_segments(
    raw: bytes, line_nonempty: bool, prev_cr: bool,
) -> tuple[list[tuple[bytes, bool]], bool, bool]:
    if not raw:
        return [], line_nonempty, prev_cr
    segs: list[tuple[bytes, bool]] = []
    i, n = 0, len(raw)
    if prev_cr:
        prev_cr = False
        if raw[0:1] == b"\n":
            segs.append((b"\n", False))
            line_nonempty, i = False, 1
        else:
            line_nonempty = False
    while i < n:
        nl, cr = raw.find(b"\n", i), raw.find(b"\r", i)
        if nl == -1 and cr == -1:
            tail = raw[i:]
            segs.append((tail, False))
            line_nonempty = line_nonempty or bool(tail.strip(b" \t"))
            break
        pos = cr if nl == -1 else (nl if cr == -1 else min(nl, cr))
        if pos == cr and pos + 1 >= n:
            chunk = raw[i : pos + 1]
            segs.append((chunk, (not line_nonempty) and (not chunk[:-1].strip(b" \t"))))
            prev_cr, line_nonempty = True, False
            break
        end = pos + 2 if (pos == cr and raw[pos + 1 : pos + 2] == b"\n") else pos + 1
        segs.append((raw[i:end], (not line_nonempty) and (not raw[i:pos].strip(b" \t"))))
        line_nonempty, i = False, end
    return segs, line_nonempty, prev_cr
async def probe_http_get_json(url: str, hdrs: Mapping[str, str], timeout_s: float, secret: str) -> tuple[Any, float]:
    eff_t = validate_probe_timeout(timeout_s)
    t0 = time.perf_counter()
    pinned = await anyio.to_thread.run_sync(
        partial(prepare_pinned_target, url, resolve_dns=True), abandon_on_cancel=True
    )
    client = get_async_http_client()
    s_url, s_hdrs, ext = build_pinned_request_args(pinned, hdrs, http_client=client)
    async with client.stream(
        "GET", s_url, headers=s_hdrs, timeout=eff_t, extensions=ext, follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
    ) as resp:
        raw_b = await read_bounded_bytes(resp, max_bytes=MAX_PROBE_BYTES + 1)
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if len(raw_b) > MAX_PROBE_BYTES:
            raise ValueError(f"Probe response exceeds {MAX_PROBE_BYTES} byte limit")
        if resp.status_code >= 300:
            scrubbed = redact_secrets(raw_b.decode("utf-8", errors="replace"), known_secrets=(secret,) if secret else ())
            raise httpx.HTTPStatusError(f"HTTP {resp.status_code}: {scrubbed[:300]}", request=resp.request, response=resp)
        try:
            return (json.loads(raw_b) if raw_b else {}), ms
        except ValueError:
            return {}, ms

async def probe_target_http(
    prov: Mapping[str, Any],
    secret: str,
    cred_type: str,
    timeout_s: float,
    *,
    check_balance: bool = False,
) -> dict[str, Any]:
    secrets = (secret,) if secret else ()
    t_probe = time.perf_counter()
    try:
        url, hdrs = build_probe_request(prov, secret, cred_type, require_secret=True)
        r_body, ms = await probe_http_get_json(url, hdrs, timeout_s, secret)
        models = extract_probe_models(r_body)
        bal_vnd, bal_err = None, None
        if check_balance and (bpath := str(prov.get("balance_api_path") or "").strip()):
            try:
                burl, bhdrs = resolve_balance_probe_target(prov["base_url"], bpath, hdrs)
                b_body, _ = await probe_http_get_json(burl, bhdrs, timeout_s, secret)
                bal_vnd = extract_balance_vnd(b_body)
            except (httpx.HTTPError, SsrfBlockedError, ValueError) as bexc:
                bal_err = redact_secrets(str(bexc), known_secrets=secrets)
        return {
            "ok": True,
            "models": models,
            "models_count": len(models),
            "latency_ms": ms,
            "balance_vnd": bal_vnd,
            "balance_error": bal_err,
        }
    except (httpx.HTTPError, SsrfBlockedError, OutboundCredentialError, ProtocolBridgeError, ValueError) as exc:
        return {
            "ok": False,
            "models": [],
            "error": redact_secrets(str(exc), known_secrets=secrets),
            "latency_ms": round((time.perf_counter() - t_probe) * 1000.0, 2),
        }

async def send_upstream_attempt(
    client: httpx.AsyncClient, url: str, headers: dict[str, str],
    payload: dict[str, Any], upstream_stream: bool, opts: ExecutionOptions,
    *,
    cred_id: str = '',
    tx: RequestTranslation | None = None,
    history_baseline: HistoryMeasurement | None = None,
    base_url: str = "",
    target_model: str = "",
    base_headers: Mapping[str, str] = (),
    session_id: str = "",
    sidecar: SidecarStore | None = None,
    caps: Any = None,
    warnings_out: list[DiagnosticWarning] | None = None,
    on_rc11: Callable[[int, str, dict[str, str], dict[str, Any], float], None] | None = None,
    recovery_fn: Callable[..., Any] | None = None,
    on_upstream_chunk: Any = None,
) -> tuple[
    httpx.Response | None, int, str, dict[str, str], BaseException | None, RequestTranslation | None,
    str, dict[str, str], bool, Callable[[], None] | None, float,
]:
    rel = await acquire_stream_slot(opts.stream_slot_limit, opts.stream_slot_wait_sec) if upstream_stream else None
    eff_tx, cur_url, cur_hdrs, rc11_done, transfer, ms = tx, url, dict(headers), False, False, 0.0
    t0: float | None = None
    resp: httpx.Response | None = None
    try:
        with ExitStack() as stack:
            for r_idx in range(2):
                t0, ms, resp = None, 0.0, None
                if r_idx == 1 and eff_tx is not None:
                    if (cur_ctx := get_log_context()) is not None and cur_ctx.attempt_no is not None:
                        stack.enter_context(bind_log_context(attempt_no=cur_ctx.attempt_no + 1))
                    cur_url, cur_hdrs = rebuild_translation_wire(
                        eff_tx,
                        base_url=base_url, target_model=target_model, base_headers=base_headers,
                        inbound_headers=opts.inbound_headers,
                        passthrough_mock_headers=opts.passthrough_mock_headers,
                    )
                t0 = time.perf_counter()
                pinned = await anyio.to_thread.run_sync(
                    partial(prepare_pinned_target, cur_url, resolve_dns=opts.ssrf_resolve_dns),
                    abandon_on_cancel=True,
                )
                s_url, s_hdrs, ext = build_pinned_request_args(
                    pinned, cur_hdrs, http_client=client, pin_dns_ip=opts.pin_dns_ip
                )
                eff_payload = eff_tx.payload if eff_tx is not None else payload
                req = client.build_request("POST", s_url, headers=s_hdrs, json=eff_payload, extensions=ext)
                check_probe(opts, cred_id)
                if eff_tx is not None and eff_tx.dst_proto == 'openai_responses':
                    record_history_turns(eff_payload, stage='upstream_req', baseline=history_baseline)
                charge_dispatch(opts, cred_id)
                # Keep the status even if the JSON body later times out.
                resp = await client.send(req, stream=True, follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS)
                if (budget := opts.continuity) is not None and budget.upstream_headers_at is None:
                    budget.upstream_headers_at = budget.clock() - budget.started
                if not upstream_stream and 200 <= resp.status_code < 300:
                    try:
                        if await resp.aread() and opts.continuity is not None:
                            opts.continuity.upstream_byte()
                    finally:
                        with anyio.move_on_after(1.0, shield=True):
                            await resp.aclose()
                ms = (time.perf_counter() - t0) * 1000.0
                if 200 <= resp.status_code < 300:
                    transfer = upstream_stream
                    return resp, resp.status_code, "", _safe_hdrs(resp.headers), None, eff_tx, cur_url, cur_hdrs, rc11_done, rel, ms
                try:
                    raw_err = (await read_bounded_bytes(resp, on_chunk=on_upstream_chunk)).decode('utf-8', errors='replace')
                    if opts.continuity is not None and raw_err:
                        opts.continuity.upstream_byte()
                finally:
                    with anyio.move_on_after(1.0, shield=True):
                        await resp.aclose()
                if r_idx == 0 and eff_tx is not None and recovery_fn is not None and allow_rc11(resp.status_code, raw_err):
                    rw: list[DiagnosticWarning] = []
                    rec = recovery_fn(
                        eff_tx, 400, raw_err,
                        session_id=session_id,
                        sidecar=sidecar,
                        capabilities=caps,
                        warnings=rw,
                    )
                    if warnings_out is not None:
                        warnings_out.extend(rw)
                        if rec is not None and rec.warnings:
                            warnings_out.extend(rec.warnings)
                    if rec is not None:
                        if on_rc11 is not None:
                            on_rc11(400, raw_err, cur_hdrs, eff_payload, ms)
                        eff_tx, rc11_done = rec, True
                        continue
                return None, resp.status_code, raw_err, _safe_hdrs(resp.headers), None, eff_tx, cur_url, cur_hdrs, rc11_done, None, ms
    except (SsrfBlockedError, httpx.HTTPError, TimeoutError, OSError) as exc:
        if isinstance(exc, SsrfBlockedError) and exc.code != "dns_resolution_failed":
            ms = 0.0
        elif t0 is not None:
            ms = (time.perf_counter() - t0) * 1000.0
        status = resp.status_code if resp is not None and 400 <= resp.status_code < 500 else 0
        rh = _safe_hdrs(resp.headers) if resp is not None else {}
        return None, status, str(exc), rh, exc, eff_tx, cur_url, cur_hdrs, rc11_done, None, ms
    finally:
        if rel is not None and not transfer:
            rel()
