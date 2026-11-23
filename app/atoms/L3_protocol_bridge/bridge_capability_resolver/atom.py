"""[ATOM] L3_protocol_bridge/bridge_capability_resolver — Protocol normalization, N-tier capability validation, and RC05 audit
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: provider/leg protocol_capabilities -> Outputs: ProtocolName, ProtocolCapabilities, ResolvedLegBridge
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from protocol_bridge import (
    CapabilityViolationError,
    DiagnosticWarning,
    ProtocolCapabilities,
    resolve_capabilities,
    validate_capability_layers,
)
from protocol_bridge.types import VALID_PROTOCOLS, ProtocolName

LOGGER = logging.getLogger(__name__)
VALID_BRIDGE_PROTOCOLS: tuple[ProtocolName, ...] = VALID_PROTOCOLS
PROVIDER_PROTOCOL_ALIASES: Mapping[str, ProtocolName] = MappingProxyType(
    {"gemini": "gemini_v1beta", "other": "openai"}
)
UI_GATE_CAPABILITY_KEYS: frozenset[str] = frozenset({"TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"})
_TUPLE_CAP_KEYS = ("supported_protocols", "supported_efforts", "reserved_tool_names")


@dataclass(frozen=True, slots=True)
class ResolvedLegBridge:
    up_proto: ProtocolName
    model_id: str
    capabilities: ProtocolCapabilities
    provider_layer: Mapping[str, Any]
    leg_layer: Mapping[str, Any]


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _cap_err(msg: str, code: str = "invalid_capability_layer") -> CapabilityViolationError:
    return CapabilityViolationError(msg, code=code, http_status=400)


def _validate_tuple_fields(layer: Mapping[str, Any]) -> None:
    for tk in _TUPLE_CAP_KEYS:
        if tk not in layer:
            continue
        val = layer[tk]
        if val is not None and (not isinstance(val, (list, tuple)) or not all(isinstance(x, str) for x in val)):
            raise _cap_err(f"protocol_capabilities.{tk} must be a list of strings.")


def parse_protocol_capabilities_layer(
    raw: Mapping[str, Any] | str | None, *, strict: bool = True
) -> dict[str, Any]:
    if raw is None:
        return {}
    parsed: Any = raw
    if isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            return {}
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            if strict:
                raise _cap_err(f"Invalid protocol_capabilities JSON: {exc.msg}") from exc
            LOGGER.warning("Ignoring invalid protocol_capabilities JSON: %s", exc.msg)
            return {}
    if not isinstance(parsed, Mapping):
        if strict:
            raise _cap_err("protocol_capabilities must be a JSON object.")
        LOGGER.warning("Ignoring non-object protocol_capabilities of type %s", type(parsed).__name__)
        return {}
    return dict(parsed)


def normalize_provider_protocol(
    protocol: str, provider_caps: Mapping[str, Any] | str | None = None
) -> ProtocolName:
    proto = str(protocol or "").strip()
    layer = parse_protocol_capabilities_layer(provider_caps, strict=True) if provider_caps is not None else {}
    if proto == "other":
        override = layer.get("origin_protocol") or layer.get("default_protocol")
        if override is not None and (cand := str(override).strip()):
            if cand not in VALID_BRIDGE_PROTOCOLS:
                raise _cap_err(f"Unsupported protocol {cand!r}", code="unsupported_protocol")
            return cand  # type: ignore[return-value]
        return "openai"
    if proto == "gemini":
        return "gemini_v1beta"
    if proto in VALID_BRIDGE_PROTOCOLS:
        return proto  # type: ignore[return-value]
    raise _cap_err(f"Unsupported protocol {protocol!r}", code="unsupported_protocol")


def validate_protocol_capabilities(
    *layers_or_raw: Mapping[str, Any] | str | None,
    model_id: str = "",
    base_protocol: str | None = None,
    strict_config: bool = True,
) -> list[DiagnosticWarning]:
    parsed_layers = [parse_protocol_capabilities_layer(item, strict=True) for item in layers_or_raw]
    for layer in parsed_layers:
        _validate_tuple_fields(layer)
        raw_models = layer.get("models")
        if raw_models is not None and not isinstance(raw_models, Mapping):
            raise _cap_err("protocol_capabilities 'models' must be a JSON object.")
        if isinstance(raw_models, Mapping):
            for sub_mid, sub_layer in raw_models.items():
                if not isinstance(sub_mid, str) or not sub_mid.strip():
                    raise _cap_err("protocol_capabilities.models keys must be non-empty strings.")
                if not isinstance(sub_layer, Mapping):
                    raise _cap_err(f"protocol_capabilities.models[{sub_mid!r}] must be an object.")
                _validate_tuple_fields(sub_layer)
    eff_base = (
        normalize_provider_protocol(base_protocol, parsed_layers[0] if parsed_layers else None)
        if base_protocol is not None
        else None
    )
    warnings = list(validate_capability_layers(*parsed_layers, model_id=model_id, strict_config=strict_config))
    resolve_capabilities(*parsed_layers, model_id=model_id, dst_proto=eff_base, strict_config=strict_config)
    if not model_id:
        sub_mids = list(
            dict.fromkeys(
                sub_mid
                for layer in parsed_layers
                if isinstance((rm := layer.get("models")), Mapping)
                for sub_mid in rm
            )
        )
        for mid in sub_mids:
            sub_layers = [
                rm[mid] for layer in parsed_layers if isinstance((rm := layer.get("models")), Mapping) and mid in rm
            ]
            warnings.extend(validate_capability_layers(*sub_layers, model_id="", strict_config=strict_config))
            resolve_capabilities(*parsed_layers, model_id=mid, dst_proto=eff_base, strict_config=strict_config)
    return warnings


def make_catalog_caps_validator(
    model_id: str = "", *, base_layers: Sequence[Mapping[str, Any] | str | None] = ()
) -> Callable[[Mapping[str, Any], str], None]:
    def _validate(caps: Mapping[str, Any], proto: str) -> None:
        validate_protocol_capabilities(*base_layers, caps, model_id=model_id, base_protocol=proto, strict_config=True)

    return _validate


def _extract_protocol_caps_raw(obj: Any) -> Mapping[str, Any] | str | None:
    if isinstance(obj, Mapping):
        if obj.get("protocol_capabilities") is not None:
            return obj["protocol_capabilities"]
        return obj.get("protocol_capabilities_json")
    pc = getattr(obj, "protocol_capabilities", None)
    return pc if pc is not None else getattr(obj, "protocol_capabilities_json", None)


def resolve_leg_capabilities(
    provider: Any, leg: Any, *, model_id: str | None = None, strict_config: bool = False
) -> ResolvedLegBridge:
    prov_proto = str(_field(provider, "protocol", "") or "")
    prov_layer = parse_protocol_capabilities_layer(_extract_protocol_caps_raw(provider), strict=strict_config)
    leg_layer = parse_protocol_capabilities_layer(_extract_protocol_caps_raw(leg), strict=strict_config)
    eff_model = str(model_id if model_id is not None else (_field(leg, "model_id", "") or ""))
    base_proto = normalize_provider_protocol(prov_proto, prov_layer)
    caps = resolve_capabilities(
        prov_layer, leg_layer, model_id=eff_model, dst_proto=base_proto, strict_config=strict_config
    )
    return ResolvedLegBridge(
        up_proto=caps.origin_protocol,
        model_id=eff_model,
        capabilities=caps,
        provider_layer=MappingProxyType(prov_layer),
        leg_layer=MappingProxyType(leg_layer),
    )


def audit_snapshot_capabilities(snapshot: Any) -> list[str]:
    issues: list[str] = []
    legs = getattr(snapshot, "legs_by_id", None) or {}
    provs = getattr(snapshot, "providers_by_id", None) or {}
    for leg in legs.values():
        lid, pid, mid = str(_field(leg, "id", "")), str(_field(leg, "provider_id", "")), str(_field(leg, "model_id", ""))
        prov = provs.get(pid)
        if prov is None:
            continue
        try:
            warns = validate_protocol_capabilities(
                _extract_protocol_caps_raw(prov),
                _extract_protocol_caps_raw(leg),
                model_id=mid,
                base_protocol=str(_field(prov, "protocol", "") or ""),
                strict_config=False,
            )
            for w in warns:
                msg = f"leg={lid} ({w.code}): {w.message}"
                issues.append(msg)
                LOGGER.warning("Startup RC05 capability warning %s", msg)
        except CapabilityViolationError as exc:
            msg = f"leg={lid} ({exc.code}): {exc}"
            issues.append(msg)
            LOGGER.warning("Startup RC05 capability violation %s", msg)
    return issues


def resolve_client_capabilities(src_proto: str) -> ProtocolCapabilities:
    return resolve_capabilities(dst_proto=normalize_provider_protocol(src_proto))
