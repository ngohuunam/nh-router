"""[ATOM] Thực thi non-streaming request qua leg plan, error script failover & ghi log.
CLI: nhctl serve | Tool: N/A | Spec: BACKEND-PLAN.md §7.3, §8
Tx: none | Inputs: storage, plan, payload, client info -> Outputs: response dict + status_code
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
import uuid

from app.adapters.normalizer import translate_request, translate_response
from app.adapters.upstream_atoms.up_attempt_logger import flush_request_log_once
from app.adapters.upstream_atoms.up_error_script_failover import evaluate_and_record_upstream_error
from app.adapters.upstream_atoms.up_http_pool_and_headers import build_target_url_and_headers, get_shared_client
from app.adapters.upstream_atoms.up_responses_runner import collect_responses_as_openai_dict
from app.core.billing_atoms.calculate_attempt_cost import calculate_attempt_cost
from app.core.billing_atoms.session_fingerprint_and_prefix import compute_prefix_hash, compute_session_fingerprint
from app.core.billing_atoms.turn_prompt_tracker import build_prompt_preview
from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.error_atoms.execute_error_script_step import ErrorRunnerState
from app.core.error_atoms.format_path_summary import format_leg_token, format_path_summary
from app.db.storage import StorageManager


def _extract_usage(oai_like: dict[str, Any], up_proto: str) -> tuple[int, int, int]:
    u = oai_like.get("usage") or {}
    if up_proto == "anthropic":
        return int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0), int(u.get("cache_read_input_tokens") or 0)
    det = u.get("prompt_tokens_details") or {}
    return int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), int(det.get("cached_tokens") or 0)


async def execute_non_streaming(
    storage: StorageManager,
    *,
    plan: dict[str, Any],
    profile: RequestProfile,
    client_id: str,
    client_protocol: str,
    original_payload: dict[str, Any],
    incoming_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Thực thi non-streaming qua leg plan & 6-class error script."""
    req_id = f"req_{uuid.uuid4().hex[:16]}"
    t_start = time.perf_counter()
    attempts: list[dict[str, Any]] = []
    segments: list[str] = []
    ep_name = getattr(profile, "endpoint", profile.request_type)
    session_id = compute_session_fingerprint(client_id, ep_name, original_payload, incoming_headers)
    prefix_hash = compute_prefix_hash(original_payload)
    prompt_preview = build_prompt_preview(original_payload)
    client = get_shared_client()
    runner_state = ErrorRunnerState()

    for item in plan.get("eligible") or []:
        leg, provider, keys = item["leg"], item["provider"], item["keys"]
        up_proto = str(leg.get("protocol") or provider.get("protocol") or "openai")
        target_model = str(leg.get("model_id") or original_payload.get("model") or "gpt-4o-mini")
        up_payload = translate_request(client_protocol, up_proto, original_payload, target_model)
        up_payload["stream"] = False
        avail_ids = [str(k["cred"].get("id") or "") for k in keys]
        runner_state.leg_attempts = 0
        key_idx = 0

        while key_idx < len(keys):
            k_info = keys[key_idx]
            cred_id = str(k_info["cred"].get("id") or "")
            t_att = time.perf_counter()
            status_code: int | None = None
            err_txt = ""
            try:
                url, headers = build_target_url_and_headers(provider, up_proto, k_info["api_key"], incoming_headers=incoming_headers)
                resp = await client.post(url, headers=headers, json=up_payload)
                status_code = resp.status_code
                if 200 <= status_code < 300:
                    raw_json = await collect_responses_as_openai_dict(resp, target_model) if up_proto == "openai_responses" else resp.json()
                    src_proto = "openai" if up_proto == "openai_responses" else up_proto
                    in_t, out_t, cached_t = _extract_usage(raw_json, src_proto)
                    out_body = translate_response(client_protocol, src_proto, raw_json, target_model)
                    cost = calculate_attempt_cost(provider, leg, target_model, in_t, cached_t, out_t)
                    lat = round((time.perf_counter() - t_att) * 1000, 2)
                    attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": status_code, "input_tokens": in_t, "output_tokens": out_t, "cached_tokens": cached_t, "latency_ms": lat, "cost_vnd": cost["cost_vnd"]})
                    segments.append(format_leg_token(leg["id"], "success"))
                    p_sum, p_full = format_path_summary(segments)
                    flush_request_log_once(
                        storage,
                        log_data={
                            "request_id": req_id, "client_id": client_id, "template_id": plan.get("template_id") or "",
                            "request_type": profile.request_type, "provider_id": provider["id"], "leg_id": leg["id"],
                            "model_id": target_model, "protocol": up_proto, "outcome_category": "success",
                            "status_code": status_code, "input_tokens": in_t, "output_tokens": out_t, "cached_tokens": cached_t,
                            "cost_vnd": cost["cost_vnd"], "latency_ms": round((time.perf_counter() - t_start) * 1000, 2),
                            "path_summary": p_sum, "path_full": p_full,
                        },
                        attempts=attempts,
                        turn_info={"session_id": session_id, "prefix_hash": prefix_hash, "prompt_preview": prompt_preview},
                    )
                    return 200, out_body
                err_txt = resp.text[:300]
            except Exception as exc:
                err_txt = f"{type(exc).__name__}: {exc}"

            failure, decision, clean_msg = evaluate_and_record_upstream_error(
                storage, status_code=status_code, error_text=err_txt, leg=leg, provider=provider,
                cred_id=cred_id, available_key_ids=avail_ids, runner_state=runner_state,
            )
            attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": status_code or 0, "error_class": failure.error_class, "error_message": clean_msg, "script_action": decision.script_action_label, "latency_ms": round((time.perf_counter() - t_att) * 1000, 2)})
            segments.append(format_leg_token(leg["id"], "error", str(status_code or failure.error_class)))
            if decision.outcome == "retry_same_key":
                await asyncio.sleep(0.05)
                continue
            if decision.outcome == "switch_next_key":
                key_idx += 1
                continue
            if decision.outcome == "next_leg":
                break
            p_sum, p_full = format_path_summary(segments)
            flush_request_log_once(
                storage,
                log_data={
                    "request_id": req_id, "client_id": client_id, "template_id": plan.get("template_id") or "",
                    "request_type": profile.request_type, "outcome_category": "error", "status_code": status_code or 502,
                    "final_error_class": failure.error_class, "final_error_message": clean_msg,
                    "latency_ms": round((time.perf_counter() - t_start) * 1000, 2), "path_summary": p_sum, "path_full": p_full,
                },
                attempts=attempts,
            )
            return status_code or 502, {"error": {"message": clean_msg, "type": failure.error_class}}

    p_sum, p_full = format_path_summary(segments)
    flush_request_log_once(
        storage,
        log_data={
            "request_id": req_id, "client_id": client_id, "template_id": plan.get("template_id") or "",
            "request_type": profile.request_type, "outcome_category": "error", "status_code": 503,
            "final_error_class": "no_eligible_leg", "final_error_message": "All eligible legs exhausted",
            "latency_ms": round((time.perf_counter() - t_start) * 1000, 2), "path_summary": p_sum or "no_eligible_leg", "path_full": p_full,
        },
        attempts=attempts,
    )
    return 503, {"error": {"message": "All eligible upstream legs failed or skipped", "type": "no_eligible_leg"}}
