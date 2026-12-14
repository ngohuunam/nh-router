"""Run the original installed pi-ai parser and Harness mapper with mock fetch only.

The probe reads the installed bundle and adds exports in memory, preserving all
function bodies. It reports before/after SHA256 equality; no installed files,
configuration, provider calls or live runtime state are changed.
"""
import asyncio
import json

import pytest

from app.atoms.L3_protocol_bridge.stream_terminal_error import format_terminal_sse_error, rate_limit_error
from tests.sdk.stream_recovery_fixture import installed_sdk_probe, live_wire, response_frames


READ_ERROR_CASES = (
    ("exact", "Upstream response stream was interrupted", "SERVER"),
    ("alternate", "Read failed while receiving response bytes", "SERVER"),
    ("auth", "Invalid API key; gateway quoted 502", "AUTH"),
    ("quota", "Quota exceeded; gateway quoted 502", "QUOTA"),
    ("policy", "Content policy blocked; gateway quoted 502", "INVALID_REQUEST"),
    ("invalid", "Invalid request; gateway quoted 502", "INVALID_REQUEST"),
)


def read_error_cases():
    """INV-20261207-001: upstream native error through both real router paths."""
    cases = []
    for category, message, _ in READ_ERROR_CASES:
        error = {"code": "upstream_stream_read_error", "message": message}
        if category in ("exact", "alternate"):
            cases.append({"name": f"read_raw_{category}",
                "wire": b"".join(response_frames(error=error, terminal_event="error")).decode()})
        for tap in (False, True):
            wire = asyncio.run(live_wire(tap=tap, error=error, terminal_event="error"))
            assert wire.count(b"event: error\n") == 1
            assert format_terminal_sse_error("openai_responses", error) in wire
            assert b"event: response.completed" not in wire
            assert b"[DONE]" not in wire
            cases.append({"name": f"read_{category}_{tap}", "wire": wire.decode()})
    return cases


@pytest.fixture(scope="module")
def read_error_sdk_result():
    result = installed_sdk_probe(read_error_cases())
    assert result["hashes_before"] == result["hashes_after"]
    return result


@pytest.fixture(scope="module")
def sdk_result():
    cases = [{"name": "baseline_raw_failed", "wire": b"".join(response_frames()).decode()}]
    for tap in (False, True):
        for category, error in (
            ("server", {"code": "upstream_error", "message": "Upstream request failed"}),
            ("auth", {"code": "invalid_api_key", "message": "Invalid API key; gateway quoted 502"}),
            ("quota", {"code": "insufficient_quota", "message": "Quota exceeded; relay quoted 502"}),
            ("policy", {"code": "content_policy_violation", "message": "Content policy blocked; relay quoted 502"}),
            ("invalid", {"code": "invalid_request_error", "message": "Invalid request; gateway quoted 502"}),
        ):
            cases.append({"name": f"{category}_{tap}",
                "wire": asyncio.run(live_wire(tap=tap, error=error)).decode()})
    cases.append({"name": "truncated", "wire": b"".join(response_frames()[:-1]).decode()})
    cases.append({"name": "completed", "wire": b"".join(response_frames(marker="SUCCESS_ONLY", success=True)).decode()})
    code = 'openai_low_cache_paused'
    cases.append({'name': 'pause_http', 'httpStatus': 429, 'wire': json.dumps(rate_limit_error('openai_responses', code, 37))})
    cases.append({'name': 'pause_sse', 'wire': format_terminal_sse_error('openai_responses',
                  {'code': code, 'type': 'permission_error'}, headers={'retry-after': '37'}).decode()})
    return installed_sdk_probe(cases)


def test_sdk_is_installed_original_and_baseline_proves_failure(sdk_result):
    versions = sdk_result['versions']
    assert (versions['sdk'], versions['adapter']) in {('1.3.0', '0.2.2-rc.5'), ('1.9.0', '0.3.0-rc.1')}
    assert sdk_result['hashes_before'] == sdk_result['hashes_after']
    assert sdk_result["versions"]["electron"]
    assert all(len(value) == 64 for value in sdk_result["hashes"].values())
    baseline = sdk_result["results"][0]
    finish = baseline["chunks"][-1]
    assert baseline["calls"] == 1
    assert finish["reason"]["kind"] == "error"
    assert finish["reason"]["failure"]["code"] == "PI_AI_ERROR"


@pytest.mark.parametrize('name', ['pause_http', 'pause_sse'])
def test_installed_sdk_maps_policy_pause_to_rate_limit(sdk_result, name):
    case = next(row for row in sdk_result['results'] if row['name'] == name)
    assert case['calls'] == 1
    finish, = [chunk for chunk in case['chunks'] if chunk['type'] == 'finish']
    assert finish['reason']['kind'] == 'error'
    assert finish['reason']['failure']['code'] == 'RATE_LIMIT'
    assert '37 seconds' in finish['reason']['failure']['message']


@pytest.mark.parametrize("tap", [False, True])
@pytest.mark.parametrize("category,expected", [("server", "SERVER"), ("auth", "AUTH"),
    ("quota", "QUOTA"), ("policy", "INVALID_REQUEST"), ("invalid", "INVALID_REQUEST")])
def test_actual_sdk_classifies_router_terminal_without_false_success(sdk_result, tap, category, expected):
    result = next(row for row in sdk_result["results"] if row["name"] == f"{category}_{tap}")
    chunks = result["chunks"]
    assert result["calls"] == 1
    assert sum(chunk["type"] == "finish" for chunk in chunks) == 1
    assert sum(chunk["type"] == "text-delta" for chunk in chunks) == 120
    assert any(chunk["type"] == "reasoning-delta" for chunk in chunks)
    assert chunks[-1]["reason"]["kind"] == "error"
    assert chunks[-1]["reason"]["failure"]["code"] == expected


@pytest.mark.parametrize("tap", [False, True], ids=["replay", "tap"])
@pytest.mark.parametrize("category,message,expected", READ_ERROR_CASES,
    ids=[case[0] for case in READ_ERROR_CASES])
def test_actual_sdk_classifies_upstream_stream_read_error(read_error_sdk_result, tap, category, message, expected):
    result = next(row for row in read_error_sdk_result["results"] if row["name"] == f"read_{category}_{tap}")
    chunks = result["chunks"]
    assert result["calls"] == 1
    assert sum(chunk["type"] == "finish" for chunk in chunks) == 1
    assert sum(chunk["type"] == "text-delta" for chunk in chunks) == 120
    assert any(chunk["type"] == "reasoning-delta" for chunk in chunks)
    assert chunks[-1]["reason"]["kind"] == "error"
    failure = chunks[-1]["reason"]["failure"]
    assert message in failure["message"]
    assert failure["code"] == expected


@pytest.mark.parametrize("category", ["exact", "alternate"])
def test_actual_sdk_raw_read_error_baseline_is_not_server(read_error_sdk_result, category):
    result = next(row for row in read_error_sdk_result["results"] if row["name"] == f"read_raw_{category}")
    assert result["calls"] == 1
    assert sum(chunk["type"] == "finish" for chunk in result["chunks"]) == 1
    assert result["chunks"][-1]["reason"]["kind"] == "error"
    assert result["chunks"][-1]["reason"]["failure"]["code"] == "PI_AI_ERROR"


def test_actual_sdk_detects_truncation_and_real_completion(sdk_result):
    rows = {row["name"]: row for row in sdk_result["results"]}
    assert rows["truncated"]["chunks"][-1]["reason"]["failure"]["code"] == "TRANSPORT"
    success = rows["completed"]["chunks"]
    assert success[-1]["reason"]["kind"] == "stop"
    assert sum(chunk["type"] == "finish" for chunk in success) == 1
    assert sum(chunk["type"] == "text-delta" for chunk in success) == 120
