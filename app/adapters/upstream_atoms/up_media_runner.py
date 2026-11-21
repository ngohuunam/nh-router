"""[ATOM] Thực thi request media / embeddings (/v1/images/*, /v1/audio/*, /v1/embeddings).
CLI: nhctl serve | Tool: N/A | Spec: BACKEND-PLAN.md §7.1, §8
Tx: none | Inputs: storage, plan, profile, payload -> Outputs: (status_code, response dict)
"""

from __future__ import annotations

import time
from typing import Any
import uuid

from app.adapters.upstream_atoms.up_attempt_logger import flush_request_log_once
from app.adapters.upstream_atoms.up_error_script_failover import evaluate_and_record_upstream_error
from app.adapters.upstream_atoms.up_http_pool_and_headers import build_target_url_and_headers, get_shared_client
from app.core.billing_atoms.calculate_attempt_cost import calculate_attempt_cost
from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.error_atoms.execute_error_script_step import ErrorRunnerState
from app.core.error_atoms.format_path_summary import format_leg_token, format_path_summary
from app.db.storage import StorageManager


async def execute_media_or_embedding(
    storage: StorageManager,
    *,
    plan: dict[str, Any],
    profile: RequestProfile,
    client_id: str,
    original_payload: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    """Chuyển tiếp request media/embeddings với SSRF guard, error script & cost logging."""
    req_id = f"req_{uuid.uuid4().hex[:16]}"
    t_start = time.perf_counter()
    attempts: list[dict[str, Any]] = []
    segments: list[str] = []
    client = get_shared_client()
    runner_state = ErrorRunnerState()

    for item in plan.get("eligible") or []:
        leg, provider, keys = item["leg"], item["provider"], item["keys"]
        target_model = str(leg.get("model_id") or original_payload.get("model") or "")
        up_payload = dict(original_payload)
        if target_model:
            up_payload["model"] = target_model
        avail_ids = [str(k["cred"].get("id") or "") for k in keys]
        runner_state.leg_attempts = 0

        for k_info in keys:
            cred_id = str(k_info["cred"].get("id") or "")
            t_att = time.perf_counter()
            try:
                ep_path = getattr(profile, "endpoint", "/v1/images/generations" if profile.request_type == "IMAGE" else "/v1/embeddings")
                url, headers = build_target_url_and_headers(provider, "openai", k_info["api_key"], endpoint_override=ep_path)
                resp = await client.post(url, headers=headers, json=up_payload)
                if 200 <= resp.status_code < 300:
                    body = resp.json()
                    u = body.get("usage") or {}
                    in_t = int(u.get("prompt_tokens") or u.get("input_tokens") or 0)
                    out_t = int(u.get("completion_tokens") or u.get("output_tokens") or 0)
                    cost = calculate_attempt_cost(provider, leg, target_model, in_t, 0, out_t)
                    attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": resp.status_code, "latency_ms": round((time.perf_counter() - t_att) * 1000, 2), "cost_vnd": cost["cost_vnd"]})
                    segments.append(format_leg_token(leg["id"], "success"))
                    p_sum, p_full = format_path_summary(segments)
                    flush_request_log_once(
                        storage,
                        log_data={
                            "request_id": req_id, "client_id": client_id, "template_id": plan.get("template_id") or "",
                            "request_type": profile.request_type, "provider_id": provider["id"], "leg_id": leg["id"],
                            "model_id": target_model, "protocol": "openai", "outcome_category": "success",
                            "status_code": resp.status_code, "input_tokens": in_t, "output_tokens": out_t,
                            "cost_vnd": cost["cost_vnd"], "latency_ms": round((time.perf_counter() - t_start) * 1000, 2),
                            "path_summary": p_sum, "path_full": p_full,
                        },
                        attempts=attempts,
                    )
                    return 200, body
                err_txt, st_code = resp.text[:300], resp.status_code
            except Exception as exc:
                err_txt, st_code = f"{type(exc).__name__}: {exc}", 0

            failure, decision, clean_msg = evaluate_and_record_upstream_error(
                storage, status_code=st_code or None, error_text=err_txt, leg=leg, provider=provider,
                cred_id=cred_id, available_key_ids=avail_ids, runner_state=runner_state,
            )
            attempts.append({"leg_id": leg["id"], "provider_id": provider["id"], "model_id": target_model, "attempt_kind": "upstream_call", "status_code": st_code, "error_class": failure.error_class, "error_message": clean_msg})
            segments.append(format_leg_token(leg["id"], "error", str(st_code or failure.error_class)))
            if decision.outcome == "next_leg":
                break
            if decision.outcome == "stop":
                return st_code or 502, {"error": {"message": clean_msg, "type": failure.error_class}}

    return 503, {"error": {"message": "All media/embedding legs failed", "type": "no_eligible_leg"}}
