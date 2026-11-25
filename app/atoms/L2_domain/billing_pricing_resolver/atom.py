"""[ATOM] L2_domain/billing_pricing_resolver — Billing types, token extraction, FX/pricing & window multiplier resolver
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: CanonicalUsage | Mapping, leg/provider/pricing -> Outputs: BillableTokens, ResolvedPricing, float
"""
from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from app.atoms.L2_domain.capability_and_gate import GateResult, match_time_window
from app.config import get_settings

CNY_TO_USD_RATE: float = 0.149925
VALID_CURRENCIES: tuple[str, ...] = ("USD", "VND", "CNY", "CREDIT")
BILLING_CERTAINTIES: tuple[str, ...] = ("exact", "estimated", "unbilled")
BillingCertainty = Literal["exact", "estimated", "unbilled"]


@dataclass(frozen=True, slots=True)
class BillableTokens:
    input_tokens: int
    uncached_input_tokens: int
    cached_tokens: int
    cached_tokens_reported: bool
    cache_write_tokens: int
    tool_use_prompt_tokens: int
    output_tokens: int
    text_output_tokens: int
    reasoning_tokens: int
    total_tokens: int


@dataclass(frozen=True, slots=True)
class ResolvedPricing:
    currency: str
    vnd_per_usd: float
    fx_to_vnd: float
    billing_mode: str
    input_per_1m_vnd: float | None
    cached_per_1m_vnd: float | None
    cache_write_per_1m_vnd: float | None
    output_per_1m_vnd: float | None
    official_input_per_1m_vnd: float | None
    official_output_per_1m_vnd: float | None
    per_request_vnd: float
    has_per_request: bool
    has_explicit_cached_rate: bool


@dataclass(frozen=True, slots=True)
class AttemptCost:
    tokens: BillableTokens
    cost_vnd: float
    official_cost_vnd: float
    saved_vnd: float
    applied_pricing: Mapping[str, Any]
    applied_pricing_json: str
    billing_certainty: BillingCertainty
    is_off_peak: bool
    peak_multiplier: float
    attempt_kind: str = "upstream_call"

    def to_attempt_fields(self) -> dict[str, Any]:
        return {
            "attempt_kind": self.attempt_kind, "input_tokens": self.tokens.input_tokens,
            "cached_tokens": self.tokens.cached_tokens, "cache_write_tokens": self.tokens.cache_write_tokens,
            "reasoning_tokens": self.tokens.reasoning_tokens, "output_tokens": self.tokens.output_tokens,
            "cost_vnd": self.cost_vnd, "official_cost_vnd": self.official_cost_vnd, "saved_vnd": self.saved_vnd,
            "applied_pricing_json": self.applied_pricing_json, "billing_certainty": self.billing_certainty,
            "is_off_peak": self.is_off_peak, "peak_multiplier": self.peak_multiplier,
        }


@dataclass(frozen=True, slots=True)
class RequestCostSummary:
    input_tokens: int
    cached_tokens: int
    cache_write_tokens: int
    reasoning_tokens: int
    output_tokens: int
    total_tokens: int
    cost_vnd: float
    official_cost_vnd: float
    saved_vnd: float
    is_off_peak: bool
    peak_multiplier: float
    billing_certainty: BillingCertainty

    def to_log_fields(self) -> dict[str, Any]:
        return {
            "input_tokens": self.input_tokens, "cached_tokens": self.cached_tokens,
            "cache_write_tokens": self.cache_write_tokens, "reasoning_tokens": self.reasoning_tokens,
            "output_tokens": self.output_tokens, "total_tokens": self.total_tokens,
            "cost_vnd": self.cost_vnd, "official_cost_vnd": self.official_cost_vnd, "saved_vnd": self.saved_vnd,
            "billing_certainty": self.billing_certainty,
            "is_off_peak": 1 if self.is_off_peak else 0, "peak_multiplier": self.peak_multiplier,
        }


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def _nn_int(val: Any) -> int:
    if val is None or isinstance(val, bool):
        return 0
    if isinstance(val, int):
        return max(0, val)
    if isinstance(val, float):
        return max(0, int(val)) if math.isfinite(val) else 0
    try:
        return max(0, int(val))
    except (TypeError, ValueError, OverflowError):
        return 0


def _opt_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) and f >= 0.0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _fin_float(val: Any, default: float = 0.0) -> float:
    f = _opt_float(val)
    return default if f is None else f


def _parse_json_obj(raw: Any) -> dict[str, Any]:
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return dict(parsed) if isinstance(parsed, Mapping) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def extract_billable_tokens(usage: Any) -> BillableTokens:
    if usage is None:
        return BillableTokens(0, 0, 0, False, 0, 0, 0, 0, 0, 0)
    inp = _nn_int(_field(usage, "input_tokens"))
    raw_cached = _field(usage, "cached_tokens")
    cached_reported = raw_cached is not None and not isinstance(raw_cached, bool)
    cached = _nn_int(raw_cached) if cached_reported else 0
    cache_write = _nn_int(_field(usage, "cache_write_tokens"))
    tool_prompt = _nn_int(_field(usage, "tool_use_prompt_tokens"))
    out = _nn_int(_field(usage, "output_tokens"))
    reasoning = _nn_int(_field(usage, "reasoning_tokens"))
    uncached = max(0, inp - cached - cache_write)
    text_out = max(0, out - reasoning)
    return BillableTokens(inp, uncached, cached, cached_reported, cache_write, tool_prompt, out, text_out, reasoning, inp + out)


def resolve_leg_pricing(
    pricing: Mapping[str, Any] | str | None = None, *, leg: Any = None, provider: Any = None,
    billing_mode: str | None = None, usd_to_vnd: float | None = None,
) -> ResolvedPricing:
    raw_src = pricing if pricing is not None else (_field(leg, "pricing") or _field(leg, "pricing_json"))
    raw = _parse_json_obj(raw_src)
    cur = str(raw.get("currency") or "USD").strip().upper() or "USD"
    vpu = _opt_float(usd_to_vnd) or _opt_float(raw.get("vnd_per_usd")) or float(get_settings().default_usd_to_vnd)
    if cur == "VND":
        fx = 1.0
    elif cur in ("CNY", "CREDIT"):
        fx = _opt_float(raw.get("vnd_per_cny")) or (CNY_TO_USD_RATE * vpu)
    else:
        fx = vpu
    bmode = str(billing_mode or _field(provider, "billing_mode") or raw.get("billing_mode") or "topup").lower()

    def _rate(vnd_key: str, base_key: str) -> float | None:
        if (v := _opt_float(raw.get(vnd_key))) is not None:
            return v
        if (b := _opt_float(raw.get(base_key))) is not None:
            return b * fx
        return None

    in_r = _rate("input_per_1m_vnd", "input_per_1m")
    out_r = _rate("output_per_1m_vnd", "output_per_1m")
    exp_cached = _rate("cached_per_1m_vnd", "cached_per_1m")
    exp_cw = _rate("cache_write_per_1m_vnd", "cache_write_per_1m")
    off_in = _rate("official_input_per_1m_vnd", "official_input_per_1m")
    off_out = _rate("official_output_per_1m_vnd", "official_output_per_1m")
    pr_val = _opt_float(raw.get("per_request_vnd"))
    if pr_val is None:
        pr_val = _opt_float(raw.get("flat_per_request_vnd"))
    has_pr = pr_val is not None and pr_val > 0.0
    return ResolvedPricing(
        cur, vpu, fx, bmode, in_r,
        exp_cached if exp_cached is not None else in_r,
        exp_cw if exp_cw is not None else in_r,
        out_r,
        off_in if off_in is not None else in_r,
        off_out if off_out is not None else out_r,
        pr_val or 0.0, has_pr, exp_cached is not None,
    )


def _resolve_multiplier(
    price_modifier: float | None, gate_result: GateResult | None, leg: Any, at_utc: datetime | float | int | None,
) -> float:
    if (pm := _opt_float(price_modifier)) is not None:
        return pm
    if gate_result is not None and (gm := _opt_float(gate_result.price_modifier)) is not None:
        return gm
    if leg is not None:
        tws = _field(leg, "time_windows") or _field(leg, "time_windows_json")
        if isinstance(tws, str):
            try:
                tws = json.loads(tws)
            except json.JSONDecodeError:
                tws = ()
        if isinstance(tws, Sequence) and not isinstance(tws, (str, bytes)):
            win = match_time_window(tws, at_utc=at_utc)
            if win is not None and (wm := _opt_float(win.get("modifier"))) is not None:
                return wm
    return 1.0
