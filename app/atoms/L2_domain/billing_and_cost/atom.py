"""[ATOM] L2_domain/billing_and_cost — Attempt cost calculation and request-level cost rollup
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: CanonicalUsage | Mapping, AttemptCost sequence -> Outputs: AttemptCost, RequestCostSummary
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from types import MappingProxyType
from typing import Any

from app.atoms.L2_domain.billing_pricing_resolver import (
    AttemptCost,
    BillingCertainty,
    RequestCostSummary,
    _fin_float,
    _nn_int,
    _resolve_multiplier,
    extract_billable_tokens,
    resolve_leg_pricing,
)
from app.atoms.L2_domain.capability_and_gate import GateResult


def compute_attempt_cost(
    usage: Any = None,
    *,
    pricing: Mapping[str, Any] | str | None = None,
    leg: Any = None,
    provider: Any = None,
    billing_mode: str | None = None,
    price_modifier: float | None = None,
    gate_result: GateResult | None = None,
    at_utc: datetime | float | int | None = None,
    attempt_kind: str = "upstream_call",
    status_code: int = 200,
    usage_estimated: bool = False,
    usd_to_vnd: float | None = None,
) -> AttemptCost:
    tokens = extract_billable_tokens(usage)
    rp = resolve_leg_pricing(pricing, leg=leg, provider=provider, billing_mode=billing_mode, usd_to_vnd=usd_to_vnd)
    mult = _resolve_multiplier(price_modifier, gate_result, leg, at_utc)
    is_off = mult < 1.0
    snap_dict = {
        "currency": rp.currency,
        "fx_to_vnd": rp.fx_to_vnd,
        "billing_mode": rp.billing_mode,
        "input_per_1m_vnd": rp.input_per_1m_vnd,
        "cached_per_1m_vnd": rp.cached_per_1m_vnd,
        "cache_write_per_1m_vnd": rp.cache_write_per_1m_vnd,
        "output_per_1m_vnd": rp.output_per_1m_vnd,
        "per_request_vnd": rp.per_request_vnd,
        "peak_multiplier": mult,
    }
    snap_json = json.dumps(snap_dict, sort_keys=True, ensure_ascii=False)
    no_pricing = rp.input_per_1m_vnd is None and rp.output_per_1m_vnd is None and not rp.has_per_request
    failed_empty = int(status_code) >= 400 and (usage is None or tokens.total_tokens == 0)
    token_priced_no_usage = usage is None and not rp.has_per_request and any(
        r is not None and r > 0.0
        for r in (rp.input_per_1m_vnd, rp.output_per_1m_vnd, rp.cached_per_1m_vnd, rp.cache_write_per_1m_vnd)
    )
    if attempt_kind == "gate_blocked" or failed_empty or no_pricing or token_priced_no_usage:
        return AttemptCost(
            tokens, 0.0, 0.0, 0.0, MappingProxyType(snap_dict), snap_json, "unbilled", is_off, mult, attempt_kind,
        )

    in_r = rp.input_per_1m_vnd or 0.0
    cac_r = rp.cached_per_1m_vnd or 0.0
    cw_r = rp.cache_write_per_1m_vnd or 0.0
    out_r = rp.output_per_1m_vnd or 0.0
    off_in = rp.official_input_per_1m_vnd or 0.0
    off_out = rp.official_output_per_1m_vnd or 0.0
    tok_vnd = (
        tokens.uncached_input_tokens * in_r
        + tokens.cached_tokens * cac_r
        + tokens.cache_write_tokens * cw_r
        + tokens.output_tokens * out_r
    ) / 1_000_000.0
    base_vnd = tok_vnd + rp.per_request_vnd
    cost_vnd = round(base_vnd * mult, 6)
    official_vnd = round((tokens.input_tokens * off_in + tokens.output_tokens * off_out) / 1_000_000.0 + rp.per_request_vnd, 6)
    saved_vnd = round(max(0.0, official_vnd - cost_vnd), 6)
    partial = (tokens.input_tokens > 0 and rp.input_per_1m_vnd is None) or (
        tokens.output_tokens > 0 and rp.output_per_1m_vnd is None
    )
    certainty: BillingCertainty = "estimated" if (usage_estimated or partial) else "exact"
    return AttemptCost(
        tokens, cost_vnd, official_vnd, saved_vnd, MappingProxyType(snap_dict), snap_json, certainty, is_off, mult, attempt_kind,
    )


def aggregate_request_cost(attempts: Sequence[AttemptCost | Mapping[str, Any]]) -> RequestCostSummary:
    inp = cac = cw = reas = out = 0
    cost = off = saved = 0.0
    mult = 1.0
    is_off = False
    cert_set: set[str] = set()
    for att in attempts:
        if isinstance(att, AttemptCost):
            t = att.tokens
            inp += t.input_tokens
            cac += t.cached_tokens
            cw += t.cache_write_tokens
            reas += t.reasoning_tokens
            out += t.output_tokens
            cost += att.cost_vnd
            off += att.official_cost_vnd
            saved += att.saved_vnd
            if att.attempt_kind == "upstream_call":
                mult, is_off = att.peak_multiplier, att.is_off_peak
            cert_set.add(att.billing_certainty)
        elif isinstance(att, Mapping):
            inp += _nn_int(att.get("input_tokens"))
            cac += _nn_int(att.get("cached_tokens"))
            cw += _nn_int(att.get("cache_write_tokens"))
            reas += _nn_int(att.get("reasoning_tokens"))
            out += _nn_int(att.get("output_tokens"))
            cost += _fin_float(att.get("cost_vnd"))
            off += _fin_float(att.get("official_cost_vnd"))
            saved += _fin_float(att.get("saved_vnd"))
            if str(att.get("attempt_kind", "upstream_call")) == "upstream_call":
                mult = _fin_float(att.get("peak_multiplier"), 1.0)
                is_off = (mult < 1.0) if att.get("is_off_peak") is None else bool(att["is_off_peak"])
            cert_set.add(str(att.get("billing_certainty") or "unbilled"))
    billed = cert_set - {"unbilled"}
    certainty: BillingCertainty = "unbilled" if not billed else ("estimated" if "estimated" in billed else "exact")
    return RequestCostSummary(
        inp, cac, cw, reas, out, inp + out, round(cost, 6), round(off, 6), round(saved, 6), is_off, mult, certainty,
    )
