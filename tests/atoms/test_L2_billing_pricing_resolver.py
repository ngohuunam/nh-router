"""Unit tests for L2_domain/billing_pricing_resolver."""
from __future__ import annotations

import pytest

from app.atoms.L2_domain.billing_pricing_resolver import (
    CNY_TO_USD_RATE,
    _resolve_multiplier,
    extract_billable_tokens,
    resolve_leg_pricing,
)
from app.atoms.L2_domain.capability_and_gate import GateResult


def test_extract_billable_tokens_rc12_inclusive_math() -> None:
    bt = extract_billable_tokens(
        {"input_tokens": 1000, "cached_tokens": 400, "cache_write_tokens": 100, "output_tokens": 200, "reasoning_tokens": 50}
    )
    assert bt.uncached_input_tokens == 500
    assert bt.text_output_tokens == 150
    assert bt.total_tokens == 1200


def test_resolve_leg_pricing_cny_and_multiplier_precedence() -> None:
    rp = resolve_leg_pricing(
        {"currency": "CNY", "input_per_1m": 10.0, "output_per_1m": 20.0},
        usd_to_vnd=25000.0,
    )
    assert rp.fx_to_vnd == pytest.approx(CNY_TO_USD_RATE * 25000.0)
    assert rp.cached_per_1m_vnd == pytest.approx(rp.input_per_1m_vnd)
    assert _resolve_multiplier(0.25, GateResult(True, price_modifier=0.5), None, None) == 0.25
    assert _resolve_multiplier(None, GateResult(True, price_modifier=0.5), None, None) == 0.5
