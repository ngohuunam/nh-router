"""Offline probes of unchanged installed ZCode SSE detector and retry gate.

No network, profile writes or execution of the bundle entry point. The probe
extracts exact function bodies and records hashes; external policy seams are
explicitly supplied to test the hard output boundary independently of classifier.
"""
import asyncio
import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.sdk.stream_recovery_fixture import live_wire


@pytest.fixture(scope="module")
def zcode_result():
    executable = os.environ.get("DSH_NODE_EXECUTABLE")
    assert executable, "Installed ZCode acceptance requires DSH_NODE_EXECUTABLE"
    cases = []
    error = {"code": "upstream_stream_read_error", "message": "Upstream response stream was interrupted"}
    for tap in (False, True):
        wire = asyncio.run(live_wire(tap=tap, error=error, terminal_event="error")).decode()
        cases.append({"name": f"router_{tap}", "wire": wire})
    for name, fields in (
        ("string_code", {"code": "server_error"}),
        ("status_fields", {"code": "server_error", "status": 502, "status_code": 502}),
        ("numeric_code", {"code": "502"}),
    ):
        body = {"type": "error", "message": "Upstream response stream was interrupted", **fields}
        wire = "event: error\ndata: " + json.dumps(body) + "\n\n"
        cases.append({"name": name, "wire": wire})
        cases.append({"name": name + "_before_content", "wire": wire, "content": False})
    result = subprocess.run(
        [executable, str(Path(__file__).with_name("installed_zcode_probe.cjs"))],
        input=json.dumps({"cases": cases}), text=True, encoding="utf-8", capture_output=True,
        env={**os.environ, "ELECTRON_RUN_AS_NODE": "1"}, timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_installed_source_was_not_changed(zcode_result):
    assert zcode_result["sourceHashBefore"] == zcode_result["sourceHashAfter"]
    assert len(zcode_result["sourceHashBefore"]) == 64
    assert zcode_result["functions"]["OOa"]["line"] > 0


@pytest.mark.parametrize("name", ["router_False", "router_True", "string_code", "status_fields"])
def test_zcode_sse_detector_loses_nonnumeric_code_status(zcode_result, name):
    row = next(row for row in zcode_result["results"] if row["name"] == name)
    assert row["detected"] is True
    assert "status" not in row
    assert row["emittedRetryBoundaryEvent"] is True
    assert row["retryForTransient"] is False
    assert row["retryUnbounded"] is False
    assert row["retryBeforeContent"] is True


def test_numeric_code_preserves_status_but_does_not_remove_output_barrier(zcode_result):
    row = next(row for row in zcode_result["results"] if row["name"] == "numeric_code")
    assert row["status"] == 502
    assert row["retryForTransient"] is False
    assert row["retryUnbounded"] is False


@pytest.mark.parametrize("name", ["string_code", "status_fields", "numeric_code"])
def test_tool_argument_prelude_alone_is_retry_safe(zcode_result, name):
    row = next(row for row in zcode_result["results"] if row["name"] == name + "_before_content")
    assert row["emittedRetryBoundaryEvent"] is False
    assert row["retryForTransient"] is True
