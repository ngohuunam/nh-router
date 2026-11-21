"""[ATOM] Kiểm tra đối soát tổng chi phí breakdown = input + cached + output.
CLI: nhctl logs show --json | Tool: query_route_state | Spec: BACKEND-PLAN.md §8
Tx: none | Inputs: cost breakdown dict -> Outputs: audit dict {ok, anomalies}
"""

from __future__ import annotations

from typing import Any


def verify_cost_breakdown(breakdown: dict[str, Any], tolerance_vnd: float = 0.05) -> dict[str, Any]:
    """Kiểm tra bất biến cộng dồn chi phí và phát hiện bất thường."""
    anomalies: list[str] = []
    total = float(breakdown.get("cost_vnd") or 0.0)
    in_c = float(breakdown.get("cost_calc_input_vnd") or 0.0)
    cached_c = float(breakdown.get("cost_calc_cached_vnd") or 0.0)
    out_c = float(breakdown.get("cost_calc_output_vnd") or 0.0)
    btype = str(breakdown.get("billing_type") or "token_usd")

    if total < 0 or in_c < 0 or cached_c < 0 or out_c < 0:
        anomalies.append("negative_cost_component")

    if btype == "token_usd":
        diff = abs((in_c + cached_c + out_c) - total)
        if diff > tolerance_vnd:
            anomalies.append(f"sum_mismatch:{diff:.4f}")

    return {
        "ok": len(anomalies) == 0,
        "anomalies": anomalies,
        "total_vnd": total,
        "sum_components_vnd": round(in_c + cached_c + out_c, 4),
    }
