"""Unit tests for L1_persistence/logs_filter_spec."""
from __future__ import annotations

import pytest

from app.atoms.L1_persistence.logs_filter_spec import (
    Q_SEARCH_COLS,
    build_order_by,
    build_request_logged_sse_data,
    build_request_where,
    build_turn_having,
    parse_int_csv,
    parse_opt_bool,
    split_csv,
)


def test_q_search_drops_user_prompt_and_searches_expanded_16_columns() -> None:
    assert "user_prompt" not in Q_SEARCH_COLS
    assert len(Q_SEARCH_COLS) == 16
    assert {"provider_id", "model_id", "template_name", "path_summary", "provider_request_id", "route_reason"} <= set(Q_SEARCH_COLS)
    where, args = build_request_where(q="gpt-5_100%")
    assert "user_prompt" not in where
    assert "r.provider_id LIKE ?" in where
    assert "r.model_id LIKE ?" in where
    assert len(args) == 16
    assert args[0] == "%gpt-5\\_100\\%%"


def test_multi_select_exclusions_status_classes_and_time_bounds() -> None:
    assert split_csv("a, b, a, ") == ("a", "b")
    assert parse_int_csv("1, 2, 3") == (1, 2, 3)
    with pytest.raises(ValueError):
        parse_int_csv("1,bad")

    where, args = build_request_where(
        outcome="final_error,recovered,200",
        exclude_outcome="client_disconnected",
        status_code="429,5xx",
        exclude_status_code="2xx",
        provider_id="p1,p2",
        dst_proto="openai_responses",
        config_version="3,4",
        exclude_client_id="cli-assistant",
        since="2026-11-27T00:00:00Z",
        until="2026-11-27T01:00:00Z",
    )
    assert "r.outcome_category = ?" in where
    assert "r.status_code = 200" in where
    assert "NOT (" in where
    assert "r.provider_id IN (?,?)" in where
    assert "r.protocol IN (?)" in where
    assert "r.config_version IN (?,?)" in where
    assert "r.client_id NOT IN (?)" in where
    assert "r.timestamp >= ?" in where and "r.timestamp <= ?" in where
    assert 429 in args and 500 in args and 600 in args and 3 in args and 4 in args

    w_ign, _ = build_request_where(outcome="final_error", ignore_outcome=True)
    assert w_ign == ""


def test_boolean_triage_flags_and_attempt_level_filters() -> None:
    assert parse_opt_bool("yes") is True
    assert parse_opt_bool("0") is False
    assert parse_opt_bool("") is None
    with pytest.raises(ValueError):
        parse_opt_bool("maybe")

    where, args = build_request_where(
        has_failover="true",
        has_drift=True,
        has_warnings="1",
        has_turn_limit=True,
        has_rc11_recovery="yes",
        protocol_bridged=True,
        exclude_disconnected=True,
        attempt_kind="gate_blocked,upstream_call",
        gate_reason="turn_limit_blocked",
        script_action="rc11_retry",
        error_code="turn_limit_reached",
    )
    assert "a.attempt_no > 1" in where
    assert "(r.drift_count > 0)" in where
    assert "(r.warning_count > 0)" in where
    assert "a.error_code = 'turn_limit_reached'" in where
    assert "a.script_action = 'rc11_retry'" in where
    assert "r.src_proto != r.protocol" in where
    assert "a.attempt_kind IN (?,?)" in where
    assert "a.gate_reason IN (?)" in where
    assert "turn_limit_blocked" in args and "rc11_retry" in args

    where_false, _ = build_request_where(has_drift="false")
    assert "NOT (r.drift_count > 0)" in where_false


def test_numeric_thresholds_sort_whitelists_and_turn_having() -> None:
    where, args = build_request_where(
        min_latency_ms=500, max_latency_ms=5000, min_cost_vnd=10.5, max_cost_vnd=99.0, min_tokens=100, max_tokens=8000,
    )
    assert "r.latency_ms >= ?" in where and "r.latency_ms <= ?" in where
    assert "r.cost_vnd >= ?" in where and "r.cost_vnd <= ?" in where
    assert "r.total_tokens >= ?" in where and "r.total_tokens <= ?" in where
    assert args == [500.0, 5000.0, 10.5, 99.0, 100, 8000]

    assert build_order_by("latency_ms", "desc").startswith("r.latency_ms DESC")
    assert build_order_by("request_count", "asc", turn_view=True).startswith("request_count ASC")
    assert "cached_tokens * 100.0" in build_order_by("cache_pct", "desc", turn_view=True)
    with pytest.raises(ValueError):
        build_order_by("user_prompt; DROP TABLE request_logs", "desc")
    with pytest.raises(ValueError):
        build_order_by("timestamp", "sideways")

    having, h_args = build_turn_having(min_turn_requests=3, min_turn_cost_vnd=25.5)
    assert "HAVING COUNT(*) >= ? AND COALESCE(SUM(r.cost_vnd), 0.0) >= ?" == having.strip()
    assert h_args == [3, 25.5]


def test_sse_request_logged_metadata_builder_zero_content() -> None:
    data = build_request_logged_sse_data(
        {
            "request_id": "req-1", "trace_id": "trc-1", "session_id": "s1", "turn_id": "t1",
            "client_id": "cli-1", "provider_id": "prov-1", "leg_id": "L-1", "model_id": "gpt-5",
            "request_type": "TEXT_TOOL", "src_proto": "anthropic", "protocol": "openai_responses",
            "outcome_category": "recovered", "status_code": 200, "final_error_class": "",
            "cost_vnd": 12.5, "latency_ms": 840.2, "warning_count": 2, "drift_count": 1,
            "config_version": 7, "user_prompt": "SECRET_PROMPT_SHOULD_NOT_APPEAR",
        },
        log_pk=42,
    )
    expected_keys = {
        "id", "request_id", "trace_id", "session_id", "turn_id", "client_id", "provider_id",
        "leg_id", "model_id", "request_type", "src_proto", "protocol", "outcome_category",
        "status_code", "final_error_class", "cost_vnd", "latency_ms", "warning_count",
        "drift_count", "config_version",
    }
    assert set(data.keys()) == expected_keys
    assert data["id"] == 42 and data["drift_count"] == 1 and data["config_version"] == 7
    assert "user_prompt" not in data
