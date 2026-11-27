"""Unit tests for L4a_cli/cli_logs_filters."""
from __future__ import annotations

import argparse
import time

import pytest

from app.atoms.L4a_cli.cli_logs_filters import (
    add_diagnostic_filter_flags,
    add_request_filter_flags,
    add_system_filter_flags,
    extract_diagnostic_filters,
    extract_request_filters,
    extract_sort_and_turn_opts,
    extract_system_filters,
    non_neg_int,
    parse_time_flag,
    pos_int,
    validate_severity,
)
from app.atoms.L4a_cli.cli_runtime_core import EXIT_VALIDATION, CliCommandError


def test_parse_time_flag_and_scalar_validators() -> None:
    now = time.time()
    ts = parse_time_flag("15m", "--since")
    assert ts is not None and abs((now - 900.0) - ts) < 5.0
    assert parse_time_flag("0", "--since") == 0.0
    assert parse_time_flag("", "--until") is None
    with pytest.raises(CliCommandError) as exc:
        parse_time_flag("-5", "--since")
    assert exc.value.exit_code == EXIT_VALIDATION

    assert pos_int(3, "--limit") == 3
    assert non_neg_int(0, "--offset") == 0
    with pytest.raises(CliCommandError):
        pos_int(0, "--limit")
    with pytest.raises(CliCommandError):
        non_neg_int(-1, "--offset")

    assert validate_severity("error", "--severity") == "ERROR"
    with pytest.raises(CliCommandError):
        validate_severity("FATAL", "--severity")


def test_request_filter_flags_extraction_and_validation() -> None:
    p = argparse.ArgumentParser()
    add_request_filter_flags(p, include_sort=True, include_turn_opts=True)
    ns = p.parse_args([
        "--q", "gpt-5", "--outcome", "recovered,final_error", "--leg", "L1", "--provider", "P1",
        "--model", "gpt-5", "--template", "tpl-1", "--session-id", "s1", "--turn-id", "t1",
        "--protocol", "openai", "--src-proto", "anthropic", "--config-version", "2,3",
        "--status-code", "429,5xx", "--exclude-outcome", "client_disconnected",
        "--has-failover", "--has-drift", "false", "--exclude-disconnected",
        "--attempt-kind", "upstream_call", "--min-latency-ms", "100", "--max-tokens", "5000",
        "--since", "24h", "--until", "1s",
        "--sort-by", "cost_vnd", "--sort-dir", "asc", "--no-summary",
        "--turn-scope", "turns", "--min-turn-requests", "2", "--min-turn-cost-vnd", "50",
    ])
    flt = extract_request_filters(ns)
    assert flt["q"] == "gpt-5" and flt["dst_proto"] == "openai" and flt["has_failover"] == "true"
    assert flt["has_drift"] == "false" and flt["since_ts"] < flt["until_ts"]

    opts = extract_sort_and_turn_opts(ns, turn_view=True)
    assert opts["sort_by"] == "cost_vnd" and opts["include_summary"] is False
    assert opts["turn_scope"] == "turns" and opts["min_turn_requests"] == 2 and opts["min_turn_cost_vnd"] == 50.0

    bad_ns = p.parse_args(["--status-code", "not_int"])
    with pytest.raises(CliCommandError) as exc_bad:
        extract_request_filters(bad_ns)
    assert exc_bad.value.exit_code == EXIT_VALIDATION


def test_sort_and_turn_opts_validation() -> None:
    p = argparse.ArgumentParser()
    add_request_filter_flags(p, include_sort=True, include_turn_opts=True)
    with pytest.raises(CliCommandError):
        extract_sort_and_turn_opts(p.parse_args(["--sort-by", "bogus"]), turn_view=False)
    with pytest.raises(CliCommandError):
        extract_sort_and_turn_opts(p.parse_args(["--min-turn-requests", "0"]), turn_view=True)
    with pytest.raises(CliCommandError):
        extract_sort_and_turn_opts(p.parse_args(["--min-turn-cost-vnd", "nan"]), turn_view=True)


def test_diagnostic_and_system_filter_flags_and_extraction() -> None:
    pd = argparse.ArgumentParser()
    add_diagnostic_filter_flags(pd)
    ns_d = pd.parse_args([
        "--q", "drift", "--severity", "warning", "--event-code", "EV1", "--source", "pb",
        "--leg", "L1", "--provider", "P1", "--client", "C1", "--session-id", "S1", "--turn-id", "T1",
        "--since", "1h", "--until", "1s", "--offset", "5", "--limit", "10",
    ])
    df = extract_diagnostic_filters(ns_d)
    assert df["event_code"] == "EV1" and df["severity"] == "WARNING" and df["leg_id"] == "L1"
    assert df["since_ts"] < df["until_ts"]
    # Backward-compatible --code alias
    assert extract_diagnostic_filters(pd.parse_args(["--code", "LEGACY_CODE"]))["event_code"] == "LEGACY_CODE"

    ps = argparse.ArgumentParser()
    add_system_filter_flags(ps)
    ns_s = ps.parse_args(["--q", "startup", "--severity", "info", "--component", "main", "--since", "24h", "--until", "1s"])
    sf = extract_system_filters(ns_s)
    assert sf["q"] == "startup" and sf["severity"] == "INFO" and sf["component"] == "main"
    assert sf["since_ts"] < sf["until_ts"]
