"""Unit tests for L1_persistence/snapshot_records."""
from __future__ import annotations

from types import MappingProxyType

import pytest

from app.atoms.L1_persistence.snapshot_records import (
    RoutingSnapshot,
    SnapshotClient,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
    SnapshotTemplate,
    _empty_snapshot,
    _freeze_value,
    _parse_json_frozen,
    freeze_template_item,
)


def test_freeze_value_and_parse_json_frozen_handles_malformed() -> None:
    frozen = _freeze_value({"nested": [{"a": 1}], "tags": {"x", "y"}})
    assert isinstance(frozen, MappingProxyType)
    assert isinstance(frozen["nested"], tuple)
    assert isinstance(frozen["nested"][0], MappingProxyType)
    assert isinstance(frozen["tags"], frozenset)
    with pytest.raises(TypeError):
        frozen["new"] = 1  # type: ignore[index]

    assert _parse_json_frozen("{bad json", dict) == MappingProxyType({})
    assert _parse_json_frozen("[1, 2]", dict) == MappingProxyType({})
    assert _parse_json_frozen('["a"]', list) == ("a",)


def test_empty_snapshot_and_resolution_helpers() -> None:
    empty = _empty_snapshot(123.0)
    assert empty.version == 0
    assert empty.built_at == 123.0

    tpl = SnapshotTemplate("tpl-1", "Primary", 0, ("L-1",))
    cli = SnapshotClient("cli-1", "Claude", "hash1", "enc", "sk-••••••••1111", True, False, MappingProxyType({"TEXT_TOOL": "tpl-1"}))
    snap = RoutingSnapshot(
        version=2,
        catalog_rev=3,
        built_at=200.0,
        providers_by_id=MappingProxyType({}),
        legs_by_id=MappingProxyType({}),
        credentials_by_id=MappingProxyType({}),
        templates=(tpl,),
        templates_by_id=MappingProxyType({"tpl-1": tpl}),
        template_legs=MappingProxyType({"tpl-1": ("L-1",)}),
        clients_by_id=MappingProxyType({"cli-1": cli}),
        token_hash_map=MappingProxyType({"hash1": "cli-1"}),
        assignments=MappingProxyType({("cli-1", "TEXT_TOOL"): "tpl-1"}),
    )
    assert snap.get_client_by_token_hash("hash1") is cli
    assert snap.get_template_for_client("cli-1", "TEXT_TOOL") is tpl
    assert snap.resolve_template("Primary") is tpl
    assert snap.resolve_client("Claude") is cli
    assert tpl.items == ()
    assert snap.template_items == MappingProxyType({})


def test_snapshot_turn_limit_scope_and_freeze_template_item() -> None:
    cred = SnapshotCredential("c1", "L-1", "api_key", "K", "enc", "sk-1", "fp", 1, "", "", 0.0, "active", 0.0, 0)
    prov = SnapshotProvider("p1", "P1", "P", "https://api.example.com", "openai", "api_key", "topup", "active", "", 300, None, "tokens", 0.0, 1, 0.0, MappingProxyType({}), MappingProxyType({}))
    leg = SnapshotLeg("L-1", "p1", "L", "m", True, 1, 1, MappingProxyType({}), MappingProxyType({}), MappingProxyType({}), 1000, 1000, 100, 100, (), "standard", MappingProxyType({}), MappingProxyType({}), (cred,))
    assert (cred.turn_limit_scope, prov.turn_limit_scope, leg.turn_limit_scope) == ("turn", "turn", "turn")

    hk = freeze_template_item("hook", None, None, '{"hook_type":"override_ua","headers":{"X-A":"1"}}')
    assert isinstance(hk, MappingProxyType)
    assert isinstance(hk["headers"], MappingProxyType)
    assert hk["headers"]["X-A"] == "1"
    with pytest.raises(TypeError):
        hk["headers"]["X-A"] = "2"  # type: ignore[index]


def test_freeze_template_item_overrides_corrupt_hook_type_in_config_json() -> None:
    hk = freeze_template_item("hook", None, None, '{"type":"leg","hook_type":"set_headers"}')
    assert hk["type"] == "hook"
    assert hk["hook_type"] == "set_headers"


def test_freeze_template_item_preserves_chain_leg_enabled_false_only() -> None:
    on_item = freeze_template_item("leg", "L-1", None, "{}")
    assert dict(on_item) == {"type": "leg", "leg_id": "L-1"}

    off_item = freeze_template_item("leg", "L-2", None, '{"enabled":false}')
    assert dict(off_item) == {"type": "leg", "leg_id": "L-2", "enabled": False}
