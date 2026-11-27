"""Unit tests for L4b_http/http_logs_filter_params."""
from __future__ import annotations

import time

import pytest
from fastapi import HTTPException

from app.atoms.L4b_http.http_logs_filter_params import (
    build_log_filters,
    parse_diagnostic_filters,
    parse_opt_bool_param,
    parse_opt_int_param,
    parse_request_log_filters,
    parse_sev_param,
    parse_system_filters,
    parse_time_param,
    parse_turn_extras,
)


def test_parse_time_and_sev_params() -> None:
    now = time.time()
    rel = parse_time_param("1h", "1000")
    assert rel is not None and abs((now - 3600.0) - rel) < 5.0
    assert parse_time_param(None, "1700000000") == 1700000000.0
    assert parse_time_param("2026-01-01T00:00:00Z", None) == 1767225600.0
    assert parse_time_param("", "") is None

    for bad in ("-1", "nan", "inf", "bogus", True):
        with pytest.raises(HTTPException) as exc:
            parse_time_param(bad, None, "since")
        assert exc.value.status_code == 400

    assert parse_sev_param("warning") == "WARNING"
    assert parse_sev_param("") == ""
    with pytest.raises(HTTPException) as exc_sev:
        parse_sev_param("CRITICAL", "severity")
    assert exc_sev.value.status_code == 400


def test_build_log_filters_and_request_params() -> None:
    flt = build_log_filters("err", "recovered,final_error", "L1", "HIT", "TEXT_TOOL", "c1", "t1")
    assert flt["cache_status"] == "hit" and flt["outcome"] == "recovered,final_error"

    full = parse_request_log_filters(
        q="gpt-4o", outcome="200,recovered", provider_id="p1,p2", dst_proto="openai",
        config_version="1,2", status_code="200,5xx", exclude_outcome="client_disconnected",
        has_failover="true", has_drift="0", exclude_disconnected="yes",
        attempt_kind="upstream_call", min_latency_ms="50", max_tokens="2000", since="24h", until="1s",
    )
    assert full["provider_id"] == "p1,p2"
    assert full["since_ts"] is not None and full["until_ts"] is not None
    assert full["since_ts"] < full["until_ts"]

    for bad_kw in (
        {"cache_status": "maybe"},
        {"status_code": "abc"},
        {"config_version": "v1"},
        {"has_failover": "nope"},
        {"min_latency_ms": "nan"},
    ):
        with pytest.raises(HTTPException) as exc:
            parse_request_log_filters(**bad_kw)
        assert exc.value.status_code == 400


def test_parse_turn_extras_validation() -> None:
    ok = parse_turn_extras(
        sort_by="request_count", sort_dir="asc", include_summary="false",
        turn_scope="turns", min_turn_requests="2", min_turn_cost_vnd="10.5",
    )
    assert ok == {
        "sort_by": "request_count", "sort_dir": "asc", "include_summary": False,
        "turn_scope": "turns", "min_turn_requests": 2, "min_turn_cost_vnd": 10.5,
    }
    for bad_kw in (
        {"turn_scope": "bad"},
        {"sort_by": "drop_table"},
        {"sort_dir": "sideways"},
        {"min_turn_requests": "0"},
        {"min_turn_cost_vnd": "nan"},
    ):
        with pytest.raises(HTTPException) as exc:
            parse_turn_extras(**bad_kw)
        assert exc.value.status_code == 400


def test_parse_diagnostic_and_system_filters() -> None:
    df = parse_diagnostic_filters(
        q="drift", severity="warning", min_severity="info", category="response_drift",
        event_code="EV1", source="pb", request_id="r1", trace_id="t1", leg_id="L1",
        provider_id="P1", client_id="C1", session_id="S1", turn_id="T1",
        since="1h", since_ts="100", until="1s", until_ts="200",
    )
    assert df["severity"] == "WARNING" and df["min_severity"] == "INFO"
    assert df["leg_id"] == "L1" and df["since_ts"] > 1000.0 and df["until_ts"] > df["since_ts"]

    sf = parse_system_filters(q="boot", severity="error", component="main", since="24h", until="1s")
    assert sf["severity"] == "ERROR" and sf["component"] == "main" and sf["since_ts"] < sf["until_ts"]


def test_parse_opt_int_and_bool_helpers() -> None:
    assert parse_opt_int_param(None, "x") is None
    assert parse_opt_int_param("", "x") is None
    assert parse_opt_int_param("5", "x", min_val=1) == 5
    with pytest.raises(HTTPException):
        parse_opt_int_param(True, "x")
    with pytest.raises(HTTPException):
        parse_opt_int_param("0", "x", min_val=1)

    assert parse_opt_bool_param(None, default=True) is True
    assert parse_opt_bool_param("0", default=True) is False
    assert parse_opt_bool_param("yes", default=False) is True
    with pytest.raises(HTTPException):
        parse_opt_bool_param("invalid")
