"""Unit tests for L3_protocol_bridge/bridge_capability_resolver."""
from __future__ import annotations

import pytest
from protocol_bridge import CapabilityViolationError

from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    audit_snapshot_capabilities,
    normalize_provider_protocol,
    resolve_client_capabilities,
    resolve_leg_capabilities,
    validate_protocol_capabilities,
)


def test_capability_resolver_normalization_and_validation() -> None:
    assert normalize_provider_protocol("gemini") == "gemini_v1beta"
    assert normalize_provider_protocol("other") == "openai"
    assert normalize_provider_protocol("other", {"origin_protocol": "anthropic"}) == "anthropic"

    with pytest.raises(CapabilityViolationError):
        normalize_provider_protocol("bedrock")

    with pytest.raises(CapabilityViolationError):
        validate_protocol_capabilities({"TEXT": {"supported": True}}, strict_config=True)

    caps = resolve_client_capabilities("openai_responses")
    assert caps.origin_protocol == "openai_responses"


def test_capability_resolver_leg_and_snapshot_audit() -> None:
    prov = {"id": "p1", "protocol": "openai", "protocol_capabilities_json": '{"supports_tools": true}'}
    leg = {"id": "l1", "provider_id": "p1", "model_id": "gpt-5", "protocol_capabilities_json": "{}"}
    resolved = resolve_leg_capabilities(prov, leg)
    assert resolved.up_proto == "openai"
    assert resolved.model_id == "gpt-5"

    bad_leg = {"id": "l2", "provider_id": "p1", "model_id": "gpt-5", "protocol_capabilities_json": "{bad-json"}
    snap = type("Snap", (), {"legs_by_id": {"l2": bad_leg}, "providers_by_id": {"p1": prov}})()
    issues = audit_snapshot_capabilities(snap)
    assert len(issues) == 1
    assert "l2" in issues[0]
