"""Unit tests for L3_protocol_bridge/cloudcode_catalog_injector."""
from __future__ import annotations

import json
from types import MappingProxyType

from app.atoms.L1_persistence.snapshot_records import (
    RoutingSnapshot,
    SnapshotAntigravitySettings,
    SnapshotCredential,
    SnapshotLeg,
    SnapshotProvider,
)
from app.atoms.L3_protocol_bridge.cloudcode_catalog_injector import (
    build_gemini_models_list,
    inject_byom_models_into_catalog,
    inject_orchestrator_roles_into_aicode_config,
    inject_orchestrator_roles_into_experiments,
)


def _make_snapshot(*, unlock_orchestrator: bool = False) -> RoutingSnapshot:
    prov = SnapshotProvider(
        "p-openai", "OpenAI", "O", "https://api.openai.com/v1", "openai_responses", "api_key", "topup", "active",
        "", 300, None, "tokens", 0.0, 1, 0.0, MappingProxyType({}), MappingProxyType({}),
    )
    cred = SnapshotCredential("c1", "L-agy", "api_key", "K", "enc", "sk-1", "fp1", 1, "", "", 0.0, "active", 0.0, 0)
    leg_agy = SnapshotLeg(
        "L-agy", "p-openai", "GPT Codex", "gpt-5-codex", True, 1, 1,
        MappingProxyType({"VISION": {"supported": True, "mode": "allow"}}),
        MappingProxyType({}), MappingProxyType({"supports_reasoning": True}),
        200000, 200000, 32768, 32768, (), "standard", MappingProxyType({}), MappingProxyType({}), (cred,),
        antigravity_config=MappingProxyType({
            "enabled": True, "alias": "gpt-5-codex", "display_name": "GPT-5 Codex",
            "roles": ("orchestrator", "executor"), "thinking_efforts": ("low", "high"), "default_thinking": "high",
        }),
    )
    leg_plain = SnapshotLeg(
        "L-plain", "p-openai", "Plain Leg", "gpt-4o", True, 1, 1,
        MappingProxyType({}), MappingProxyType({}), MappingProxyType({}),
        128000, 128000, 8192, 8192, (), "standard", MappingProxyType({}), MappingProxyType({}), (cred,),
        antigravity_config=MappingProxyType({}),
    )
    return RoutingSnapshot(
        version=1, catalog_rev=1, built_at=10.0,
        providers_by_id=MappingProxyType({"p-openai": prov}),
        legs_by_id=MappingProxyType({"L-agy": leg_agy, "L-plain": leg_plain}),
        credentials_by_id=MappingProxyType({"c1": cred}),
        templates=(), templates_by_id=MappingProxyType({}), template_legs=MappingProxyType({}),
        clients_by_id=MappingProxyType({}), token_hash_map=MappingProxyType({}), assignments=MappingProxyType({}),
        antigravity_settings=SnapshotAntigravitySettings(enabled=True, unlock_orchestrator=unlock_orchestrator, model_prefix="BYOM"),
    )


def test_inject_byom_models_only_dedicated_legs_and_unlock_orchestrator() -> None:
    snap = _make_snapshot(unlock_orchestrator=True)
    doc = {
        "models": {"gemini-4-neon": {"model": "MODEL_PLACEHOLDER_M334"}},
        "groupedModels": {"gemini-4-neon": {"displayName": "Gemini 4 Neon"}},
        "agentModelSorts": [{"displayName": "Recommended", "groups": [{"displayName": "Models", "modelIds": ["gemini-4-neon"]}]}],
    }
    inject_byom_models_into_catalog(doc, snap)
    models = doc["models"]
    assert "byom/gpt-5-codex-low" in models
    assert "byom/gpt-5-codex-high" in models
    assert "byom/gpt-4o" not in models
    assert models["byom/gpt-5-codex-high"]["model"] != "MODEL_PLACEHOLDER_M334"
    assert models["byom/gpt-5-codex-high"]["modelUrl"] == "gemini-api://gpt-5-codex@high"
    assert models["byom/gpt-5-codex-high"]["maxTokens"] == 200000 + 40000
    assert models["gemini-pro-orchestrator"]["modelUrl"] == "gemini-api://gpt-5-codex@high"
    assert "byom/gpt-5-codex" in doc["groupedModels"]
    assert "byom/gpt-5-codex-high" in doc["agentModelSorts"][0]["groups"][0]["modelIds"]

    glist = build_gemini_models_list(snap)
    assert [m["name"] for m in glist["models"]] == ["models/gpt-5-codex"]


def test_inject_orchestrator_roles_in_experiments_and_aicode() -> None:
    snap_off = _make_snapshot(unlock_orchestrator=False)
    exp_doc = {"flags": [{"name": "orchestrator-model-roles", "stringValue": json.dumps({"orchestrators": ["gemini-4-neon"], "executors": ["gemini-4-hydrogen"]})}]}
    inject_orchestrator_roles_into_experiments(exp_doc, snap_off)
    roles_off = json.loads(exp_doc["flags"][0]["stringValue"])
    assert roles_off["orchestrators"] == ["gemini-4-neon", "byom/gpt-5-codex"]

    snap_on = _make_snapshot(unlock_orchestrator=True)
    ai_doc = {"experimentConfig": {"experimentFlags": []}}
    inject_orchestrator_roles_into_aicode_config(ai_doc, snap_on)
    roles_on = json.loads(ai_doc["experimentConfig"]["experimentFlags"][0]["stringValue"])
    assert roles_on["orchestrators"][0] == "byom/gpt-5-codex"
    assert roles_on["executors"][0] == "byom/gpt-5-codex"
