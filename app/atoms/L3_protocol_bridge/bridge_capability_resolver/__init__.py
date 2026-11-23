"""Public exports for L3_protocol_bridge/bridge_capability_resolver."""
from __future__ import annotations

from .atom import (
    PROVIDER_PROTOCOL_ALIASES,
    UI_GATE_CAPABILITY_KEYS,
    VALID_BRIDGE_PROTOCOLS,
    ResolvedLegBridge,
    audit_snapshot_capabilities,
    make_catalog_caps_validator,
    normalize_provider_protocol,
    parse_protocol_capabilities_layer,
    resolve_client_capabilities,
    resolve_leg_capabilities,
    validate_protocol_capabilities,
)

__all__ = [
    "PROVIDER_PROTOCOL_ALIASES",
    "UI_GATE_CAPABILITY_KEYS",
    "VALID_BRIDGE_PROTOCOLS",
    "ResolvedLegBridge",
    "audit_snapshot_capabilities",
    "make_catalog_caps_validator",
    "normalize_provider_protocol",
    "parse_protocol_capabilities_layer",
    "resolve_client_capabilities",
    "resolve_leg_capabilities",
    "validate_protocol_capabilities",
]
