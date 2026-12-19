"""[ATOM] L1_persistence/snapshot_records — Deeply immutable RAM snapshot dataclasses and JSON freezer
Layer: L1_persistence
CLI: none | Tool: none
Tx: none | Inputs: raw snapshot values / JSON -> Outputs: frozen RoutingSnapshot records
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

_LOG = logging.getLogger(__name__)
_EMPTY_MAP: Mapping[str, Any] = MappingProxyType({})


def _freeze_value(val: Any) -> Any:
    if isinstance(val, Mapping):
        return MappingProxyType({k: _freeze_value(v) for k, v in val.items()})
    if isinstance(val, (list, tuple)):
        return tuple(_freeze_value(v) for v in val)
    if isinstance(val, (set, frozenset)):
        return frozenset(_freeze_value(v) for v in val)
    return val


def _parse_json_frozen(raw: Any, expected: type) -> Any:
    empty = _EMPTY_MAP if expected is dict else ()
    if raw is None or raw == "":
        return empty
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        _LOG.warning("Invalid snapshot JSON (%s): %s", expected.__name__, exc)
        return empty
    if not isinstance(parsed, expected):
        _LOG.warning(
            "Unexpected snapshot JSON root type: expected %s, got %s",
            expected.__name__,
            type(parsed).__name__,
        )
        return empty
    return _freeze_value(parsed)


def freeze_template_item(
    item_type: str, leg_id: str | None, sub_tpl_id: str | None, config_json: str,
) -> Mapping[str, Any]:
    if item_type == "leg":
        cfg = _parse_json_frozen(config_json, dict)
        data: dict[str, Any] = {"type": "leg", "leg_id": str(leg_id or "")}
        if cfg.get("enabled") is False:
            data["enabled"] = False
        return _freeze_value(data)
    if item_type == "template":
        return _freeze_value({"type": "template", "template_id": str(sub_tpl_id or "")})
    cfg = _parse_json_frozen(config_json, dict)
    return MappingProxyType({**cfg, "type": "hook"})


@dataclass(frozen=True, slots=True)
class SnapshotCredential:
    cred_id: str
    leg_id: str
    cred_type: str
    label: str
    secret_ciphertext: str = field(repr=False)
    masked_value: str
    key_fingerprint: str
    key_generation: int
    oauth_email: str
    oauth_refresh_ciphertext: str = field(repr=False)
    oauth_expires_at: float
    status: str
    cooldown_until: float
    sort_order: int
    max_requests_per_turn: int | None = None
    allow_requests_per_turn: int | None = None
    turn_limit_scope: str = "turn"
    antigravity_config: Mapping[str, Any] = _EMPTY_MAP
    oauth_meta: Mapping[str, Any] = _EMPTY_MAP


@dataclass(frozen=True, slots=True)
class SnapshotAntigravitySettings:
    enabled: bool = False
    client_id: str = ""
    unlock_orchestrator: bool = False
    model_prefix: str = ""
    cli_settings_path: str = ""
    ide_settings_path: str = ""
    preferred_cloudcode_url: str = "https://daily-cloudcode-pa.googleapis.com"


_DEFAULT_AGY_SETTINGS = SnapshotAntigravitySettings()


@dataclass(frozen=True, slots=True)
class SnapshotProvider:
    id: str
    name: str
    prefix: str
    base_url: str
    protocol: str
    auth_mode: str
    billing_mode: str
    status: str
    balance_api_path: str
    poll_interval_sec: int
    last_balance_vnd: float | None
    quota_unit: str
    quota_limit: float
    reset_day: int
    quota_exhausted_until: float
    protocol_capabilities: Mapping[str, Any]
    extra: Mapping[str, Any]
    max_requests_per_turn: int | None = None
    allow_requests_per_turn: int | None = None
    turn_limit_error_patterns: tuple[str, ...] = ()
    turn_limit_scope: str = "turn"


@dataclass(frozen=True, slots=True)
class SnapshotLeg:
    id: str
    provider_id: str
    name: str
    model_id: str
    enabled: bool
    entity_revision: int
    key_generation: int
    capabilities: Mapping[str, Any]
    catalog_capabilities: Mapping[str, Any]
    protocol_capabilities: Mapping[str, Any]
    max_context: int
    allow_context_up_to: int
    max_output: int
    allow_output_up_to: int
    time_windows: tuple[Mapping[str, Any], ...]
    error_script_preset: str
    error_script: Mapping[str, Any]
    pricing: Mapping[str, Any]
    credentials: tuple[SnapshotCredential, ...]
    max_requests_per_turn: int | None = None
    allow_requests_per_turn: int | None = None
    turn_limit_scope: str = "turn"
    antigravity_config: Mapping[str, Any] = _EMPTY_MAP


@dataclass(frozen=True, slots=True)
class SnapshotTemplate:
    id: str
    name: str
    sort_order: int
    leg_ids: tuple[str, ...]
    stop_on_turn_limit: bool = False
    items: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class SnapshotClient:
    id: str
    name: str
    token_hash: str
    token_ciphertext: str = field(repr=False)
    token_masked: str
    enabled: bool
    is_internal: bool
    assignments: Mapping[str, str | None]
    continuity_override: Mapping[str, Any] | None = None
    continuity_revision: str = ""


@dataclass(frozen=True, slots=True)
class RoutingSnapshot:
    version: int
    catalog_rev: int
    built_at: float
    providers_by_id: Mapping[str, SnapshotProvider]
    legs_by_id: Mapping[str, SnapshotLeg]
    credentials_by_id: Mapping[str, SnapshotCredential]
    templates: tuple[SnapshotTemplate, ...]
    templates_by_id: Mapping[str, SnapshotTemplate]
    template_legs: Mapping[str, tuple[str, ...]]
    clients_by_id: Mapping[str, SnapshotClient]
    token_hash_map: Mapping[str, str]
    assignments: Mapping[tuple[str, str], str]
    template_items: Mapping[str, tuple[Mapping[str, Any], ...]] = _EMPTY_MAP
    antigravity_settings: SnapshotAntigravitySettings = _DEFAULT_AGY_SETTINGS
    route_policies: Mapping[str, Mapping[str, tuple[Mapping[str, Any], ...]]] = _EMPTY_MAP

    def __post_init__(self) -> None:
        if self.route_policies is not _EMPTY_MAP:
            object.__setattr__(self, "route_policies", _freeze_value(self.route_policies))

    def get_client_by_token_hash(self, token_hash: str) -> SnapshotClient | None:
        cid = self.token_hash_map.get(token_hash)
        return self.clients_by_id.get(cid) if cid is not None else None

    def get_template_for_client(self, client_id: str, request_type: str) -> SnapshotTemplate | None:
        tid = self.assignments.get((client_id, request_type))
        return self.templates_by_id.get(tid) if tid is not None else None

    def resolve_template(self, id_or_name: str) -> SnapshotTemplate | None:
        tpl = self.templates_by_id.get(id_or_name)
        if tpl is not None:
            return tpl
        return next((t for t in self.templates if t.name == id_or_name), None)

    def resolve_client(self, id_or_name: str) -> SnapshotClient | None:
        cli = self.clients_by_id.get(id_or_name)
        if cli is not None:
            return cli
        return next((c for c in self.clients_by_id.values() if c.name == id_or_name), None)

    def resolve_antigravity_legs(self) -> tuple[tuple[SnapshotProvider, SnapshotLeg], ...]:
        out: list[tuple[SnapshotProvider, SnapshotLeg]] = []
        for lg in sorted(self.legs_by_id.values(), key=lambda item: (item.provider_id, item.id)):
            if not lg.enabled or not bool(lg.antigravity_config.get("enabled")):
                continue
            prov = self.providers_by_id.get(lg.provider_id)
            if prov is None or prov.status != "active":
                continue
            auth_opt = bool(prov.extra.get("auth_optional"))
            has_cred = any(c.status in ("active", "cooldown") for c in lg.credentials)
            if has_cred or auth_opt:
                out.append((prov, lg))
        return tuple(out)


def _empty_snapshot(built_at: float | None = None) -> RoutingSnapshot:
    ts = float(built_at if built_at is not None else time.time())
    return RoutingSnapshot(
        version=0,
        catalog_rev=0,
        built_at=ts,
        providers_by_id=_EMPTY_MAP,
        legs_by_id=_EMPTY_MAP,
        credentials_by_id=_EMPTY_MAP,
        templates=(),
        templates_by_id=_EMPTY_MAP,
        template_legs=_EMPTY_MAP,
        clients_by_id=_EMPTY_MAP,
        token_hash_map=_EMPTY_MAP,
        assignments=_EMPTY_MAP,
        template_items=_EMPTY_MAP,
    )
