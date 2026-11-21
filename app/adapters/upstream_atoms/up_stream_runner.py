"""[ATOM] Thực thi SSE streaming với B95 capacity guard + outer finally flush + B94 heartbeat.
CLI: nhctl serve | Tool: N/A | Spec: ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: storage, plan, profile, payload -> Outputs: AsyncIterator[str] SSE chunks
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, AsyncIterator
import uuid

from app.adapters.normalizer import translate_request
from app.adapters.norm_atoms.norm_responses_stream import ResponsesToOpenAIStreamTranslator
from app.adapters.norm_atoms.norm_stream_anth_to_oai import AnthropicToOpenAIStreamTranslator
from app.adapters.norm_atoms.norm_stream_oai_to_anth import OpenAIToAnthropicStreamTranslator
from app.adapters.upstream_atoms.up_attempt_logger import flush_request_log_once
from app.adapters.upstream_atoms.up_error_script_failover import evaluate_and_record_upstream_error
from app.adapters.upstream_atoms.up_http_pool_and_headers import build_target_url_and_headers, get_shared_client
from app.adapters.upstream_atoms.up_responses_runner import translate_responses_sse_line
from app.adapters.upstream_atoms.up_stream_capacity import acquire_stream_slot, release_stream_slot
from app.adapters.upstream_atoms.up_stream_graceful_close import (
    format_sse_error_event,
    iter_sse_lines_with_heartbeat,
)
from app.core.billing_atoms.calculate_attempt_cost import calculate_attempt_cost
from app.core.billing_atoms.session_fingerprint_and_prefix import compute_prefix_hash, compute_session_fingerprint
from app.core.billing_atoms.turn_prompt_tracker import build_prompt_preview
from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.error_atoms.execute_error_script_step import ErrorRunnerState
from app.core.error_atoms.format_path_summary import format_leg_token, format_path_summary
from app.db.storage import StorageManager


async def execute_streaming(
    storage: StorageManager,
    *,
    plan: dict[str, Any],
    profile: RequestProfile,
    client_id: str,
    client_protocol: str,
    original_payload: dict[str, Any],
    incoming_headers: dict[str, str] | None = None,
    max_concurrent_streams: int = 32,
    heartbeat_sec: float = 10.0,
) -> AsyncIterator[str]:
    """Outer generator bảo vệ slot stream (B95) và đảm bảo flush_request_log_once chạy trong finally."""
    if not acquire_stream_slot(max_concurrent_streams):
        yield format_sse_error_event("Router concurrent stream limit reached", client_protocol, 429)
        return

    req_id = f"req_{uuid.uuid4().hex[:16]}"
    t_start = time.perf_counter()
    attempts: list[dict[str, Any]] = []
    segments: list[str] = []
    state: dict[str, Any] = {"outcome_category": "error", "status_code": 503, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "cost_vnd": 0.0, "provider_id": "", "leg_id": "", "model_id": "", "protocol": client_protocol, "final_error_class": "", "final_error_message": ""}
    ep_name = getattr(profile, "endpoint", profile.request_type)
    session_id = compute_session_fingerprint(client_id, ep_name, original_payload, incoming_headers)
    prefix_hash = compute_prefix_hash(original_payload)
    prompt_preview = build_prompt_preview(original_payload)
    client = get_shared_client()
    runner_state = ErrorRunnerState()

    try:
        streamed = False
        for item in plan.get("eligible") or []:
            leg, provider, keys = item["leg"], item["provider"], item["keys"]
            up_proto = str(leg.get("protocol") or provider.get("protocol") or "openai")
            target_model = str(leg.get("model_id") or original_payload.get("model") or "gpt-4o-mini")
            up_payload = translate_request(client_protocol, up_proto, original_payload, target_model)
            up_payload["stream"] = True
            avail_ids = [str(k["cred"].get("id") or "") for k in keys]
            runner_state.leg_attempts = 0
            key_idx = 0

            while key_idx < len(keys) and not streamed:
                k_info = keys[key_idx]
                cred_id = str(k_info["cred"].get("id") or "")
                t_att = time.perf_counter()
                try:
                    url, headers = build_target_url_and_headers(provider, up_proto, k_info["api_key"], incoming_headers=incoming_headers)
                    async with client.stream("POST", url, headers=headers, json=up_payload) as resp:
                        if 200 <= resp.status_code < 300:
                            streamed = True
                            state.update({"outcome_category": "success", "status_code": resp.status_code, "provider_id": provider["id"], "leg_id": leg["id"], "model_id": target_model, "protocol": up_proto})
                            t_a2o = AnthropicToOpenAIStreamTranslator(target_model) if up_proto == "anthropic" and client_protocol == "openai" else None
                            t_o2a = OpenAIToAnthropicStreamTranslator(target_model) if client_protocol == "anthropic" and up_proto in ("openai", "openai_responses") else None
                            t_resp = ResponsesToOpenAIStreamTranslator(target_model) if up_proto == "openai_responses" else None

                            async for line in iter_sse_lines_with_heartbeat(resp, heartbeat_sec=heartbeat_sec):
                                if line == ": keep-alive":
                                    yield ": keep-alive\n\n"
                                    continue
                                if up_proto == client_protocol:
                                    if line.strip():
                                        yield f"{line}\n\n" if line.startswith("data:") or line.startswith("event:") else f"{line}\n"
                                elif t_resp is not None:
                                    out_line = translate_responses_sse_line(line, t_resp, client_protocol, t_o2a)
                                    if out_line:
                                        yield out_line
                                elif t_a2o is not None:
                                    out_line = t_a2o.process_sse_line(line)
                                    if out_line:
                                        yield out_line
                                elif t_o2a is not None:
                                    out_line = t_o2a.process_sse_line(line)
                                    if out_line:
                                        yield out_line

                            active_tr = t_resp or t_a2o or t_o2a
                            if active_tr is not None:
                                state["input_tokens"], state["output_tokens"], state["cached_tokens"] = active_tr.input_tokens, active_tr.output_tokens, active_tr.cached_tokens
                            cost = calculate_attempt_cost(provider, leg, target_model, state["input_tokens"], state["cached_tokens"], state["output_tokens"])
                            state["cost_vnd"] = cost["cost_vnd"]
                            segments.append(format_leg_token(leg["id"], "success"))
                            attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": resp.status_code, "latency_ms": round((time.perf_counter() - t_att) * 1000, 2), "cost_vnd": cost["cost_vnd"]})
                            break

                        err_txt = (await resp.aread()).decode("utf-8", errors="replace")[:300]
                        st_code = resp.status_code
                except Exception as exc:
                    err_txt, st_code = f"{type(exc).__name__}: {exc}", 0

                failure, decision, clean_msg = evaluate_and_record_upstream_error(
                    storage, status_code=st_code or None, error_text=err_txt, leg=leg, provider=provider,
                    cred_id=cred_id, available_key_ids=avail_ids, runner_state=runner_state,
                )
                state.update({"final_error_class": failure.error_class, "final_error_message": clean_msg, "status_code": st_code or 502})
                attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": st_code, "error_class": failure.error_class, "error_message": clean_msg, "script_action": decision.script_action_label, "latency_ms": round((time.perf_counter() - t_att) * 1000, 2)})
                segments.append(format_leg_token(leg["id"], "error", str(st_code or failure.error_class)))
                if decision.outcome == "retry_same_key":
                    await asyncio.sleep(0.05)
                    continue
                if decision.outcome == "switch_next_key":
                    key_idx += 1
                    continue
                if decision.outcome == "next_leg":
                    break
                yield format_sse_error_event(clean_msg, client_protocol, st_code or 502)
                return

        if not streamed:
            yield format_sse_error_event(state["final_error_message"] or "All eligible upstream legs failed", client_protocol, state["status_code"])
    finally:
        release_stream_slot()
        p_sum, p_full = format_path_summary(segments)
        log_payload = {
            "request_id": req_id, "client_id": client_id, "template_id": plan.get("template_id") or "",
            "request_type": profile.request_type, "provider_id": state["provider_id"], "leg_id": state["leg_id"],
            "model_id": state["model_id"], "protocol": state["protocol"], "outcome_category": state["outcome_category"],
            "status_code": state["status_code"], "input_tokens": state["input_tokens"], "output_tokens": state["output_tokens"],
            "cached_tokens": state["cached_tokens"], "cost_vnd": state["cost_vnd"],
            "latency_ms": round((time.perf_counter() - t_start) * 1000, 2), "path_summary": p_sum or "no_eligible_leg",
            "path_full": p_full, "final_error_class": state["final_error_class"], "final_error_message": state["final_error_message"],
        }
        turn_payload = {"session_id": session_id, "prefix_hash": prefix_hash, "prompt_preview": prompt_preview} if state["outcome_category"] == "success" else None
        await asyncio.shield(asyncio.to_thread(flush_request_log_once, storage, log_data=log_payload, attempts=attempts, turn_info=turn_payload))
