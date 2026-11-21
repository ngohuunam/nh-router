"""[ATOM] Tính chi phí VND/USD cho một attempt upstream theo 3 chế độ thanh toán (token_usd, flat_vnd, subscription).
CLI: nhctl logs show --json | Tool: query_route_state | Spec: BACKEND-PLAN.md §8
Tx: none | Inputs: provider, leg, model_id, token counts -> Outputs: dict cost_vnd + breakdown
"""

from __future__ import annotations

from typing import Any


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val) if val is not None else default
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return max(0, int(val)) if val is not None else default
    except (TypeError, ValueError):
        return default


def calculate_attempt_cost(
    provider: dict[str, Any],
    leg: dict[str, Any] | None,
    model_id: str,
    input_tokens: int = 0,
    cached_tokens: int = 0,
    output_tokens: int = 0,
    is_off_peak: bool = False,
) -> dict[str, Any]:
    """Tính chi phí một attempt và tách 3 thành phần input / cached / output."""
    billing_mode = str(provider.get("billing_mode") or "topup").lower()
    in_tok = _safe_int(input_tokens)
    cached_tok = min(in_tok, _safe_int(cached_tokens))
    non_cached_in = max(0, in_tok - cached_tok)
    out_tok = _safe_int(output_tokens)
    usd_to_vnd = _safe_float(provider.get("usd_to_vnd"), 25500.0)
    pricing = (leg or {}).get("pricing") or provider.get("pricing") or {}

    if billing_mode == "subscription":
        return {
            "cost_vnd": 0.0,
            "cost_usd": 0.0,
            "cost_calc_input_vnd": 0.0,
            "cost_calc_cached_vnd": 0.0,
            "cost_calc_output_vnd": 0.0,
            "billing_type": "subscription",
            "peak_multiplier": 1.0,
            "quota_used_delta": 1,
            "model_id": model_id,
        }

    flat_vnd = _safe_float(pricing.get("flat_per_request_vnd"), 0.0)
    if flat_vnd > 0.0 or str(pricing.get("billing_type") or "") == "flat_vnd":
        total_vnd = round(flat_vnd, 4)
        return {
            "cost_vnd": total_vnd,
            "cost_usd": round(total_vnd / usd_to_vnd, 6) if usd_to_vnd > 0 else 0.0,
            "cost_calc_input_vnd": total_vnd,
            "cost_calc_cached_vnd": 0.0,
            "cost_calc_output_vnd": 0.0,
            "billing_type": "flat_vnd",
            "peak_multiplier": 1.0,
            "quota_used_delta": 0,
            "model_id": model_id,
        }

    in_rate = _safe_float(pricing.get("input_per_1m_usd"), 0.15)
    out_rate = _safe_float(pricing.get("output_per_1m_usd"), 0.60)
    cache_rate = _safe_float(pricing.get("cache_read_per_1m_usd"), in_rate * 0.1)
    peak_mult = 1.0 if is_off_peak else _safe_float(pricing.get("peak_multiplier"), 1.0)

    in_usd = (non_cached_in / 1_000_000.0) * in_rate * peak_mult
    cached_usd = (cached_tok / 1_000_000.0) * cache_rate * peak_mult
    out_usd = (out_tok / 1_000_000.0) * out_rate * peak_mult

    in_vnd = round(in_usd * usd_to_vnd, 4)
    cached_vnd = round(cached_usd * usd_to_vnd, 4)
    out_vnd = round(out_usd * usd_to_vnd, 4)
    total_vnd = round(in_vnd + cached_vnd + out_vnd, 4)
    total_usd = round(in_usd + cached_usd + out_usd, 6)

    return {
        "cost_vnd": total_vnd,
        "cost_usd": total_usd,
        "cost_calc_input_vnd": in_vnd,
        "cost_calc_cached_vnd": cached_vnd,
        "cost_calc_output_vnd": out_vnd,
        "billing_type": "token_usd",
        "peak_multiplier": peak_mult,
        "quota_used_delta": 0,
        "model_id": model_id,
    }
