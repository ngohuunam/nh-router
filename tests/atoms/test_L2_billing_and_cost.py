"""Unit tests for L2_domain/billing_and_cost (5-step Atom Workflow)."""
from __future__ import annotations

import ast
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.atoms.L1_persistence.repo_logs_metrics import (
    get_request_detail,
    query_dashboard_metrics,
    record_request_log,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.billing_and_cost import (
    BILLING_CERTAINTIES,
    CNY_TO_USD_RATE,
    VALID_CURRENCIES,
    AttemptCost,
    BillableTokens,
    RequestCostSummary,
    ResolvedPricing,
    aggregate_request_cost,
    compute_attempt_cost,
    extract_billable_tokens,
    resolve_leg_pricing,
)
from app.atoms.L2_domain.capability_and_gate import GateResult


@dataclass(frozen=True)
class _FakeCanonicalUsage:
    input_tokens: int = 0
    cached_tokens: int | None = None
    cache_write_tokens: int = 0
    tool_use_prompt_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    total_tokens: int = 0


def test_rc12_inclusive_tokens_duck_typed_mapping_and_object() -> None:
    assert "USD" in VALID_CURRENCIES and "VND" in VALID_CURRENCIES
    assert set(BILLING_CERTAINTIES) == {"exact", "estimated", "unbilled"}

    # Mapping with explicit cached_tokens=0 vs None, negative/bool rejection, clamp
    t_zero = extract_billable_tokens({"input_tokens": 100, "cached_tokens": 0, "output_tokens": 25})
    assert isinstance(t_zero, BillableTokens)
    assert t_zero.cached_tokens == 0
    assert t_zero.cached_tokens_reported is True
    assert t_zero.uncached_input_tokens == 100
    assert t_zero.total_tokens == 125

    t_none = extract_billable_tokens({"input_tokens": 100, "cached_tokens": None, "output_tokens": 25})
    assert t_none.cached_tokens == 0
    assert t_none.cached_tokens_reported is False
    assert t_none.total_tokens == 125

    # Duck-typed CanonicalUsage (Anthropic additive: 100 raw + 40 cached + 10 write = 150 input, 20 output)
    u = _FakeCanonicalUsage(input_tokens=150, cached_tokens=40, cache_write_tokens=10, output_tokens=20, reasoning_tokens=5, total_tokens=999)
    bt = extract_billable_tokens(u)
    assert bt.input_tokens == 150
    assert bt.uncached_input_tokens == 100
    assert bt.cached_tokens == 40
    assert bt.cache_write_tokens == 10
    assert bt.output_tokens == 20
    assert bt.text_output_tokens == 15
    assert bt.reasoning_tokens == 5
    assert bt.total_tokens == 170  # RC12: always input_tokens + output_tokens

    # Malformed bool/negative/over-cache clamping
    t_bad = extract_billable_tokens({"input_tokens": 20, "cached_tokens": 50, "cache_write_tokens": True, "output_tokens": -5})
    assert t_bad.uncached_input_tokens == 0
    assert t_bad.cache_write_tokens == 0
    assert t_bad.output_tokens == 0
    assert t_bad.total_tokens == 20


def test_resolve_pricing_usd_vnd_cny_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    p_def = resolve_leg_pricing({"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0})
    assert isinstance(p_def, ResolvedPricing)
    assert p_def.vnd_per_usd == 25400.0
    assert p_def.input_per_1m_vnd == pytest.approx(254000.0)
    assert p_def.cached_per_1m_vnd == pytest.approx(25400.0)
    assert p_def.output_per_1m_vnd == pytest.approx(508000.0)
    assert p_def.has_explicit_cached_rate is True

    monkeypatch.setenv("NH_ROUTER_USD_TO_VND", "26000")
    p_env = resolve_leg_pricing({"currency": "USD", "input_per_1m": 1.0})
    assert p_env.vnd_per_usd == 26000.0
    assert p_env.input_per_1m_vnd == pytest.approx(26000.0)
    assert p_env.cached_per_1m_vnd == pytest.approx(26000.0)
    assert p_env.has_explicit_cached_rate is False

    p_vnd = resolve_leg_pricing({"input_per_1m_vnd": 1000.0, "output_per_1m_vnd": 2000.0, "per_request_vnd": 50.0})
    assert p_vnd.input_per_1m_vnd == pytest.approx(1000.0)
    assert p_vnd.per_request_vnd == pytest.approx(50.0)
    assert p_vnd.has_per_request is True

    p_cny = resolve_leg_pricing({"currency": "CNY", "input_per_1m": 10.0}, usd_to_vnd=25400.0)
    assert p_cny.fx_to_vnd == pytest.approx(CNY_TO_USD_RATE * 25400.0)
    assert p_cny.input_per_1m_vnd == pytest.approx(10.0 * CNY_TO_USD_RATE * 25400.0)


def test_compute_attempt_cost_cache_savings_peak_and_off_peak() -> None:
    pricing = {"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0, "flat_per_request_vnd": 0.0}

    # Case A: E2E test_tier2:1904 (Anthropic inclusive 150 input, 40 cached, 10 write, 20 output)
    res_a = compute_attempt_cost(
        _FakeCanonicalUsage(input_tokens=150, cached_tokens=40, cache_write_tokens=10, output_tokens=20),
        pricing=pricing,
    )
    assert isinstance(res_a, AttemptCost)
    assert res_a.official_cost_vnd == pytest.approx(48.26, rel=1e-3)
    assert res_a.cost_vnd < res_a.official_cost_vnd
    assert res_a.saved_vnd == pytest.approx(res_a.official_cost_vnd - res_a.cost_vnd, rel=1e-6)
    assert res_a.billing_certainty == "exact"

    # Case B: cached_tokens=0 -> saved_vnd == 0.0
    res_b = compute_attempt_cost({"input_tokens": 100, "cached_tokens": 0, "output_tokens": 25}, pricing=pricing)
    assert res_b.saved_vnd == 0.0

    # Peak 2.0x (E2E test_tier2:1358) -> cost_vnd = 1016.0, official_cost_vnd = 508.0 (1.0x), saved_vnd = 0.0
    res_peak = compute_attempt_cost(
        {"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 500},
        pricing=pricing,
        gate_result=GateResult(allowed=True, price_modifier=2.0),
    )
    assert res_peak.peak_multiplier == pytest.approx(2.0)
    assert res_peak.is_off_peak is False
    assert res_peak.cost_vnd == pytest.approx(1016.0, rel=1e-3)
    assert res_peak.official_cost_vnd == pytest.approx(508.0, rel=1e-3)
    assert res_peak.saved_vnd == 0.0

    # Off-peak 0.5x via leg.time_windows fallback: official=1.0x, cost=0.5x, saved = official - cost
    leg = {
        "pricing": pricing,
        "time_windows": [{"id": "off", "label": "OffPeak", "start_hour": 0, "end_hour": 6, "tz_offset": 0, "modifier": 0.5, "mode": "allow"}],
    }
    res_off = compute_attempt_cost(
        {"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 500},
        leg=leg,
        at_utc=dt.datetime(2026, 11, 22, 2, 0, tzinfo=dt.timezone.utc),
    )
    assert res_off.peak_multiplier == pytest.approx(0.5)
    assert res_off.is_off_peak is True
    assert res_off.cost_vnd == pytest.approx(254.0, rel=1e-3)
    assert res_off.official_cost_vnd == pytest.approx(508.0, rel=1e-3)
    assert res_off.saved_vnd == pytest.approx(254.0, rel=1e-3)


def test_billing_certainty_edge_cases() -> None:
    pricing = {"currency": "USD", "input_per_1m": 10.0, "output_per_1m": 20.0}

    # gate_blocked -> unbilled 0.0
    gb = compute_attempt_cost({"input_tokens": 500, "output_tokens": 100}, pricing=pricing, attempt_kind="gate_blocked")
    assert gb.billing_certainty == "unbilled" and gb.cost_vnd == 0.0

    # Failed 502 with usage=None -> unbilled 0.0
    f502 = compute_attempt_cost(None, pricing=pricing, status_code=502)
    assert f502.billing_certainty == "unbilled" and f502.cost_vnd == 0.0

    # Empty {} pricing -> unbilled 0.0 (Reconciliation 2)
    empty_p = compute_attempt_cost({"input_tokens": 500, "output_tokens": 100}, pricing={})
    assert empty_p.billing_certainty == "unbilled" and empty_p.cost_vnd == 0.0

    # Explicit 0.0 free model -> exact 0.0
    free_p = compute_attempt_cost({"input_tokens": 500, "output_tokens": 100}, pricing={"input_per_1m": 0.0, "output_per_1m": 0.0})
    assert free_p.billing_certainty == "exact" and free_p.cost_vnd == 0.0

    # Estimated usage -> estimated
    est = compute_attempt_cost({"input_tokens": 500, "output_tokens": 100}, pricing=pricing, usage_estimated=True)
    assert est.billing_certainty == "estimated" and est.cost_vnd > 0.0

    # Partial pricing (only input_per_1m while output_tokens > 0) -> estimated
    part = compute_attempt_cost({"input_tokens": 500, "output_tokens": 100}, pricing={"currency": "USD", "input_per_1m": 10.0})
    assert part.billing_certainty == "estimated" and part.cost_vnd > 0.0

    # Flat per-request fee with usage=None on 200 -> exact
    flat = compute_attempt_cost(None, pricing={"flat_per_request_vnd": 125.0}, status_code=200)
    assert flat.billing_certainty == "exact" and flat.cost_vnd == pytest.approx(125.0)


def test_aggregate_request_cost_and_sqlite_repo_logs_roundtrip(tmp_path: Path) -> None:
    pricing = {"currency": "USD", "input_per_1m": 1.0, "cached_per_1m": 0.1, "output_per_1m": 5.0}
    a1 = compute_attempt_cost(None, pricing=pricing, attempt_kind="gate_blocked", status_code=0)
    a2 = compute_attempt_cost(None, pricing=pricing, status_code=500)
    a3 = compute_attempt_cost({"input_tokens": 1000, "cached_tokens": 400, "output_tokens": 600}, pricing=pricing, price_modifier=2.0, status_code=200)
    # 1x = (600*1 + 400*0.1 + 600*5)/1e6 * 25400 = 92.456 -> 2x = 184.912
    assert a3.cost_vnd == pytest.approx(184.912, rel=1e-4)

    summary = aggregate_request_cost([a1, a2, a3])
    assert isinstance(summary, RequestCostSummary)
    assert summary.total_tokens == 1600
    assert summary.cost_vnd == pytest.approx(184.912, rel=1e-4)
    assert summary.peak_multiplier == pytest.approx(2.0)
    assert summary.is_off_peak is False
    assert summary.billing_certainty == "exact"

    db_file = tmp_path / "billing.db"
    init_database(db_file)
    with transaction(db_file) as conn:
        record_request_log(
            conn,
            {
                "request_id": "req-bill-1",
                "session_id": "sess-bill-1",
                "turn_id": "turn-1",
                "client_id": "cli-1",
                "leg_id": "L-2",
                "outcome_category": "recovered",
                "status_code": 200,
                **summary.to_log_fields(),
            },
            attempts=[
                {"leg_id": "L-1", "gate_reason": "TEXT Block", **a1.to_attempt_fields()},
                {"leg_id": "L-2", "status_code": 500, "error_class": "5xx", **a2.to_attempt_fields()},
                {"leg_id": "L-2", "status_code": 200, **a3.to_attempt_fields()},
            ],
        )
        detail = get_request_detail(conn, "req-bill-1")
        assert detail is not None
        assert detail["total_tokens"] == 1600
        assert detail["cost_vnd"] == pytest.approx(184.912, rel=1e-4)
        assert len(detail["attempts"]) == 3
        assert detail["attempts"][0]["billing_certainty"] == "unbilled"
        assert detail["attempts"][2]["billing_certainty"] == "exact"

        metrics = query_dashboard_metrics(conn)
        assert metrics["kpis"]["cost_today"]["actual_cost_vnd"] == pytest.approx(184.912, rel=1e-3)


def test_b4_no_protocol_bridge_import() -> None:
    atom_path = Path(__file__).resolve().parents[2] / "app" / "atoms" / "L2_domain" / "billing_and_cost" / "atom.py"
    tree = ast.parse(atom_path.read_text(encoding="utf-8"), filename=str(atom_path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert not any(m == "protocol_bridge" or m.startswith("protocol_bridge.") for m in imported)


def test_r2_regression_inf_nan_none_fallback_and_zero_modifier() -> None:
    import math

    # Minor #1: float("inf") / float("-inf") in _nn_int must not raise OverflowError
    bt_inf = extract_billable_tokens({"input_tokens": float("inf"), "cached_tokens": float("-inf"), "output_tokens": 10})
    assert bt_inf.input_tokens == 0
    assert bt_inf.cached_tokens == 0
    assert bt_inf.output_tokens == 10
    assert bt_inf.total_tokens == 10

    # Minor #2: per_request_vnd=None falls back to flat_per_request_vnd; explicit 0.0 is preserved
    rp_fb = resolve_leg_pricing({"per_request_vnd": None, "flat_per_request_vnd": 99.0})
    assert rp_fb.per_request_vnd == pytest.approx(99.0)
    assert rp_fb.has_per_request is True
    rp_zero = resolve_leg_pricing({"per_request_vnd": 0.0, "flat_per_request_vnd": 99.0})
    assert rp_zero.per_request_vnd == 0.0
    assert rp_zero.has_per_request is False

    # Minor #3: price_modifier=0.0 honored across direct arg, GateResult, and time_windows
    pricing = {"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0}
    usage = {"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 500}
    c_direct = compute_attempt_cost(usage, pricing=pricing, price_modifier=0.0)
    c_gate = compute_attempt_cost(usage, pricing=pricing, gate_result=GateResult(allowed=True, price_modifier=0.0))
    leg_free = {"pricing": pricing, "time_windows": [{"start_hour": 0, "end_hour": 24, "tz_offset": 0, "modifier": 0.0, "mode": "allow"}]}
    c_win = compute_attempt_cost(usage, leg=leg_free, at_utc=dt.datetime(2026, 11, 22, 12, 0, tzinfo=dt.timezone.utc))
    for c_res in (c_direct, c_gate, c_win):
        assert c_res.peak_multiplier == 0.0
        assert c_res.is_off_peak is True
        assert c_res.cost_vnd == 0.0
        assert c_res.official_cost_vnd == pytest.approx(508.0, rel=1e-3)
        assert c_res.saved_vnd == pytest.approx(508.0, rel=1e-3)

    # Minor #4: NaN / inf sanitization + peak_multiplier=0.0 preservation in aggregate_request_cost
    sum_nan = aggregate_request_cost([
        {"input_tokens": 10, "output_tokens": 5, "cost_vnd": float("nan"), "official_cost_vnd": float("inf"), "saved_vnd": float("-inf"), "peak_multiplier": float("nan"), "billing_certainty": "exact"}
    ])
    assert math.isfinite(sum_nan.cost_vnd) and sum_nan.cost_vnd == 0.0
    assert math.isfinite(sum_nan.official_cost_vnd) and sum_nan.official_cost_vnd == 0.0
    assert math.isfinite(sum_nan.saved_vnd) and sum_nan.saved_vnd == 0.0
    assert sum_nan.peak_multiplier == 1.0

    sum_zero = aggregate_request_cost([
        {"input_tokens": 1000, "output_tokens": 500, "cost_vnd": 0.0, "official_cost_vnd": 508.0, "saved_vnd": 508.0, "peak_multiplier": 0.0, "is_off_peak": None, "billing_certainty": "exact"}
    ])
    assert sum_zero.peak_multiplier == 0.0
    assert sum_zero.is_off_peak is True


def test_m7_r1_attempt_cost_to_attempt_fields_includes_peak_fields() -> None:
    pricing = {"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0}
    c = compute_attempt_cost({"input_tokens": 1000, "cached_tokens": 0, "output_tokens": 500}, pricing=pricing, price_modifier=0.5)
    fields = c.to_attempt_fields()
    assert fields["is_off_peak"] is True
    assert fields["peak_multiplier"] == pytest.approx(0.5)
