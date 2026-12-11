"""VISION diagnostics: zero-content metadata, correlation, persistence and actual caller wiring."""
from __future__ import annotations

import base64
import copy
import json
import sqlite3
import struct
from types import SimpleNamespace as NS

import pytest

from app.atoms.L0_foundation.log_correlation import LogCorrelationContext, RequestEventCollector, bind_log_context
from app.atoms.L3_protocol_bridge.vision_request_diagnostics import record_vision_request


def _payload(detail="high"):
    header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1024, 1024) + b"\x08\x02\x00\x00\x00" + b"\x00" * 4
    image = "data:image/png;base64," + base64.b64encode(header).decode()
    return {"model": "alias", "input": [{"role": "user", "content": [
        {"type": "input_text", "text": "private-prompt-canary"},
        {"type": "input_image", "image_url": image, "detail": detail},
    ]}], "max_output_tokens": 4000, "stream": True}


def _profile():
    return NS(request_type="VISION", estimated_context_tokens=123456, requested_max_output=4000)


def _leg():
    return {"id": "leg-test", "model_id": "gpt-6.1-sol", "max_context": 512000,
            "allow_context_up_to": 256000, "allow_output_up_to": 8192}


def _emit(payload=None, **kwargs):
    col = RequestEventCollector()
    ctx = LogCorrelationContext(request_id="req-vision-test", trace_id="trc-vision-test", session_id="sess-test",
                                turn_id="turn-test", attempt_no=2, attempt_uid="req-vision-test:a2", leg_id="leg-test")
    with bind_log_context(ctx, collector=col):
        recorded = record_vision_request(_payload() if payload is None else payload, stage="client_req",
                                        protocol="openai_responses", leg=_leg(), profile=_profile(), **kwargs)
    return recorded, col.snapshot()


def test_vision_event_preserves_numeric_metadata_and_budget_without_content():
    payload = _payload()
    before = copy.deepcopy(payload)
    recorded, events = _emit(payload)
    assert recorded and len(events) == 1
    ev = events[0]
    assert ev["event_code"] == "NH_VISION_REQUEST_METADATA" and ev["severity"] == "INFO"
    assert ev["attempt_uid"] == "req-vision-test:a2" and ev["session_id"] == "sess-test"
    raw = ev["context_json"]
    ctx = json.loads(raw)
    assert ctx["image_count"] == 1 and ctx["dimensions_known"] == 1
    assert ctx["max_width"] == 1024 and ctx["detail_counts"]["high"] == 1
    assert ctx["image_tokens_reference_low"] == 85 and ctx["image_tokens_reference_high"] == 765
    assert ctx["budget"]["routing_estimated_context_tokens"] == 123456
    assert ctx["budget"]["allow_context_up_to"] == 256000
    assert ctx["budget"]["requested_max_output"] == 4000
    assert ctx["budget"]["input_tokens"] is None
    assert "reference_only" in ctx["estimate_method"]
    assert "private-prompt-canary" not in raw and "data:image" not in raw
    assert payload == before and len(raw.encode()) <= 4096 and "_truncated" not in ctx


def test_no_collector_is_fast_noop(monkeypatch):
    from app.atoms.L3_protocol_bridge.vision_request_diagnostics import atom
    def trap(_payload):
        raise AssertionError("scan without collector")
    monkeypatch.setattr(atom, "summarize_vision_payload", trap)
    assert record_vision_request(_payload(), stage="client_req", protocol="openai_responses") is False


def test_text_profile_does_not_scan(monkeypatch):
    from app.atoms.L3_protocol_bridge.vision_request_diagnostics import atom
    def trap(_payload):
        raise AssertionError("text request scanned")
    monkeypatch.setattr(atom, "summarize_vision_payload", trap)
    with bind_log_context(collector=RequestEventCollector()):
        assert not record_vision_request({}, stage="client_req", protocol="openai", profile=NS(request_type="TEXT_TOOL"))


def test_zero_upstream_images_still_emitted_for_vision_and_deduped_per_stage_attempt():
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-zero", attempt_no=1), collector=col):
        for stage in ("client_req", "client_req", "upstream_req", "upstream_req"):
            record_vision_request({}, stage=stage, protocol="openai_responses", profile=_profile())
        with bind_log_context(attempt_no=2):
            record_vision_request({}, stage="upstream_req", protocol="openai_responses", profile=_profile())
    events = col.snapshot()
    assert len(events) == 3
    assert all(json.loads(e["context_json"])["image_count"] == 0 for e in events)
    assert [e["attempt_no"] for e in events] == [1, 1, 2]


def test_metric_failure_does_not_break_request_or_leak_exception(monkeypatch):
    from app.atoms.L3_protocol_bridge.vision_request_diagnostics import atom
    def fail(_payload):
        raise ValueError("secret-image-url-canary")
    monkeypatch.setattr(atom, "summarize_vision_payload", fail)
    recorded, events = _emit()
    assert recorded and events[0]["event_code"] == "NH_VISION_METADATA_UNAVAILABLE"
    assert "secret-image-url-canary" not in json.dumps(events)


def test_unknown_sources_and_labels_do_not_imply_zero_size_or_leak():
    p = {"input": [{"role": "user", "content": [
        {"type": "input_image", "file_id": "file-private-canary", "detail": "secret-detail-canary"},
        {"type": "input_image", "image_url": "https://private-canary.invalid/image?token=private-token"},
    ]}]}
    recorded, events = _emit(p)
    ctx = json.loads(events[0]["context_json"])
    assert recorded and ctx["image_count"] == 2 and ctx["unknown_byte_images"] == 2
    assert ctx["dimensions_known"] == 0 and ctx["image_tokens_reference_unknown"] == 2
    assert "private-canary" not in json.dumps(events) and "secret-detail" not in json.dumps(events)


def test_max_samples_fit_persistent_context_without_preview_truncation():
    payload = _payload()
    content = payload["input"][0]["content"]
    content.extend([copy.deepcopy(content[-1]) for _ in range(5)])
    _, events = _emit(payload)
    ctx = json.loads(events[0]["context_json"])
    assert len(ctx["images_sample"]) == 3 and ctx["image_count"] == 6
    assert "_truncated" not in ctx and len(events[0]["context_json"].encode()) <= 4096


def test_vision_metadata_survives_sqlite_roundtrip(tmp_path):
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events, query_diagnostic_events
    db = tmp_path / "vision.db"
    init_database(db)
    _, events = _emit()
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        assert insert_diagnostic_events(conn, events) == 1
        result = query_diagnostic_events(conn, request_id="req-vision-test")
    ctx = result["items"][0]["context"]
    assert ctx["budget"]["routing_estimated_context_tokens"] == 123456
    assert ctx["image_tokens_reference_high"] == 765


@pytest.mark.parametrize("stream", [False, True])
def test_prepare_attempt_wire_emits_before_and_after_and_preserves_translation(stream):
    from app.atoms.L3_protocol_bridge.bridge_capability_resolver import resolve_leg_capabilities
    from app.atoms.L3_protocol_bridge.inbound_adapter import adapt_inbound_request
    from app.atoms.L3_protocol_bridge.outbound_translator import translate_for_attempt
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import prepare_attempt_wire
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    provider = {"id": "p-test", "protocol": "openai_responses", "base_url": "https://example.invalid/v1",
                "extra": {"auth_optional": True}}
    leg, cred = _leg(), {"id": "no-auth"}
    payload = _payload()
    payload["stream"] = stream
    payload["input"].insert(0, {"type": "function_call_output", "call_id": "call-private", "output": [
        {"type": "input_image", "image_url": payload["input"][0]["content"][1]["image_url"]}
    ]})
    inbound = adapt_inbound_request(endpoint_path="/v1/responses", headers={}, payload=payload,
                                    client_id="c-test", request_id="req-wire-test")
    rb = resolve_leg_capabilities(provider, leg)
    expected = translate_for_attempt(original_payload=inbound.original_payload, src_proto=inbound.src_proto,
                                     up_proto=rb.up_proto, leg=leg, provider=provider, cred=cred,
                                     session_id=inbound.session_id, sidecar=None, capabilities=rb.capabilities,
                                     route_stream_flag=inbound.route_stream_flag)
    before = copy.deepcopy(payload)
    col = RequestEventCollector()
    with bind_log_context(LogCorrelationContext(request_id="req-wire-test", attempt_no=1), collector=col):
        out = prepare_attempt_wire(inbound=inbound, rb=rb, cand=NS(leg=leg, provider=provider), cred=cred,
                                   endpoint_path="/v1/responses", media_payload=None, sc=None,
                                   opts=ExecutionOptions(), secrets=[], warnings=[], eff_iid="leg-test:no-auth")
    stages = [json.loads(e["context_json"]) for e in col.snapshot() if e["event_code"] == "NH_VISION_REQUEST_METADATA"]
    assert [s["stage"] for s in stages] == ["client_req", "upstream_req"]
    assert all(s["image_count"] == 2 and s["location_counts"]["tool_result"] == 1 for s in stages)
    assert out[3] == expected.tx.payload and out[2] == expected.headers and payload == before
    assert "call-private" not in json.dumps(col.snapshot())


def test_inbound_snapshot_survives_unassigned_vision_route(tmp_path):
    import asyncio
    from app.atoms.L1_persistence.schema_ddl import init_database
    from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
    from app.atoms.L1_persistence.repo_logs_diagnostics import get_request_diagnostics_bundle
    from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
    db = tmp_path / "unassigned.db"
    init_database(db)
    client = NS(id="cli-vision", name="Vision", enabled=True)
    snap = RoutingSnapshot(version=1, catalog_rev=1, built_at=0, providers_by_id={}, legs_by_id={},
                           credentials_by_id={}, templates=(), templates_by_id={}, template_legs={},
                           clients_by_id={client.id: client}, token_hash_map={}, assignments={})
    result = asyncio.run(bridge_proxy_request(endpoint_path="/v1/responses", headers={"X-Session-Id": "sess-inbound"},
                                              payload=_payload(), client=client, snapshot=snap,
                                              request_id="req-unassigned-vision", db_path=db))
    assert result.status_code == 422 and not result.attempts
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        bundle = get_request_diagnostics_bundle(conn, "req-unassigned-vision")
    events = [e for e in bundle["diagnostics"] if e["event_code"] == "NH_VISION_REQUEST_METADATA"]
    assert len(events) == 1 and events[0]["context"]["stage"] == "inbound"
    assert events[0]["context"]["image_count"] == 1 and events[0]["session_id"] == "sess-inbound"
    assert events[0]["context"]["budget"]["allow_context_up_to"] is None


def test_only_numeric_estimate_keys_are_added_to_redaction_allowlist():
    from app.atoms.L3_protocol_bridge.log_event_codec import redact_nested_secrets
    result = redact_nested_secrets({"routing_estimated_context_tokens": 100, "image_tokens_reference_high": 765,
                                    "private_token": "secret", "future_image_token": "private-canary"})
    assert result["routing_estimated_context_tokens"] == 100 and result["image_tokens_reference_high"] == 765
    assert result["private_token"] == "[REDACTED]" and result["future_image_token"] == "[REDACTED]"
